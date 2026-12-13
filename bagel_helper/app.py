"""贝果助手增强：常驻监控，靠近目标容器自动开箱。

流程：
- 常驻在「监控」节点，每 0.35 秒截一次图
- 在屏幕右侧的交互提示区域找目标容器名（具体开哪几种由设置页的复选框决定）
- 找到就按 F，然后冷却几秒
- 电子保险箱开箱后进专用解锁循环：只跑光圈图像判断，不跑 OCR

用户自己控制跑图方向，脚本只负责开箱和解密。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from one_dragon.base.geometry.rectangle import Rect
from one_dragon.base.operation.operation_edge import node_from
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils import str_utils
from one_dragon.utils.log_utils import log
from zzz_od.application.zzz_application import ZApplication

from . import const
from .config import BagelHelperConfig
from .defs import (
    INTERACT_COOLDOWN,
    INTERACT_TAP_SECONDS,
    WATCH_INTERVAL,
    enabled_containers,
)
from .vision.item import (
    ITEM_TYPE_CURRENCY,
    ITEM_TYPE_OTHER,
    identify_quality,
    identify_type,
    slot_occupied,
)
from .vision.panel import panel_open, pickup_all_disabled
from .vision.panel_layout import (
    backpack_centers,
    locate_backpack_centers,
    rows_from_pickup_button,
    smart_result_centers,
)
from .vision.prompt import find_target, has_opened_check, prompt_texts, scroll_prompt
from .vision.unlock import (
    HIT_RADIUS_MAX,
    HIT_RADIUS_MIN,
    REARM_RADIUS,
    unlock_ring,
)

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


# 解锁提示文字的区域（1920x1080），只在图像判断不到时兜底
UNLOCK_HINT_AREA = (800, 135, 1110, 195)
# 开箱后等解锁界面出现的超时（秒）
UNLOCK_WAIT_TIMEOUT: float = 2.0
# 电子保险箱的内部标识
SAFE_KEY = 'electronic_safe'
# 长按型容器按住 F 的时长（秒）；机械保险箱原版上限 5 秒，这里按住到面板出现前够用
LONG_PRESS_SECONDS: float = 3.0
# 开箱后等多久还看不到物品，就当真是空箱子（秒）
PANEL_EMPTY_WAIT_SECONDS: float = 5.0
# 开箱后这段时间内完全不判关箱：物品一件件加载，格子还是空槽
PANEL_LOAD_GRACE_SECONDS: float = 1.5
# 判定「物品真的出现了」的灰度方差下限（加载中的空槽约 7，真物品 44+）
ITEM_VISIBLE_STD: float = 30.0
# 开箱后最多等这么久还看不到物品，就当真空箱（秒）
PANEL_NO_ITEM_TIMEOUT: float = 8.0
# 丢弃时拖到的屏幕中央
DISCARD_POINT: tuple[int, int] = (960, 540)
# 手动关掉的箱子在这段时间内不再自动开（秒）
MANUAL_CLOSED_COOLDOWN: float = 120.0

# 物品类型（识别模块的中文名）→ 设置里的规则键；不在表里的不捡
TYPE_RULE_KEY: dict[str, str] = {
    '贵重物品': 'valuable',
    '特殊奖励': 'valuable',
    '战术棱镜': 'prism',
    '装备': 'equip',
    '战术道具': 'tactic',
    '门禁卡': 'keycard',
    '材料': 'material',
    '蓝图': 'blueprint',
}


class BagelHelperApp(ZApplication):
    """常驻辅助应用。"""

    def __init__(self, ctx: ZContext, config: BagelHelperConfig) -> None:
        ZApplication.__init__(
            self,
            ctx=ctx,
            app_id=const.APP_ID,
            op_name=const.APP_NAME,
        )
        self.config: BagelHelperConfig = config
        self._last_interact_at: float = 0.0
        self._last_target: str = ''
        self._debug_texts: list[str] = []
        self._ring_armed: bool = True
        self._unlocking: bool = False
        self._unlock_pending: bool = False
        self._unlock_started: float = 0.0
        self._panel_watch: bool = False
        self._panel_armed: bool = False
        self._panel_opened_at: float = 0.0
        self._last_pickup_all_at: float = 0.0
        self._bag_scroll_count: int = 0
        self._empty_streak: int = 0
        self._bag_sorted: bool = False
        self._last_mode: str = ''
        self._manual_closed_name: str = ''
        self._manual_closed_at: float = 0.0

    # ---------- 工具 ----------

    def _texts_in(self, screen, area: tuple[int, int, int, int]) -> list[str]:
        """读指定区域的文字。"""
        x1, y1, x2, y2 = area
        hits = self.ctx.ocr_service.get_ocr_result_list(
            image=screen, rect=Rect(x1, y1, x2, y2))
        return [str_utils.remove_whitespace(hit.data or '') for hit in (hits or []) if hit.data]

    # ---------- 解锁 ----------

    def _unlock_visible(self, screen) -> bool:
        """当前画面是不是电子保险箱的解锁界面。

        先看圆盘上有没有光圈（一次 remap，几毫秒），没有再 OCR 兜底。
        """
        if unlock_ring(screen) is not None:
            return True
        texts = self._texts_in(screen, UNLOCK_HINT_AREA)
        return any('精确点按' in text for text in texts)

    def _unlock_step(self, screen) -> None:
        """解锁界面里的一步：光圈进命中窗口就点一下。"""
        ring = unlock_ring(screen)
        if ring is None:
            self._ring_armed = True
            return
        _color, radius = ring
        if radius < REARM_RADIUS:
            self._ring_armed = True
        if self._ring_armed and HIT_RADIUS_MIN <= radius <= HIT_RADIUS_MAX:
            self.ctx.controller.interact(
                press=True,
                press_time=INTERACT_TAP_SECONDS,
                release=True,
            )
            self._ring_armed = False

    def _handle_unlock(self, screen) -> OperationRoundResult:
        """开箱后的专属解锁循环：只跑图像判断，不跑 OCR，避免错过光圈。"""
        if self._unlock_visible(screen):
            if not self._unlocking:
                log.info('正在解锁电子保险箱')
                self._unlocking = True
            self._unlock_step(screen)
            return self.round_wait(None, wait=0.02)

        if self._unlocking:
            log.info('电子保险箱开启完成')
            self._unlocking = False
            self._unlock_pending = False
            self._ring_armed = True
            self._last_interact_at = time.monotonic()
            self._panel_watch = True
            self._panel_armed = False
            self._bag_sorted = False
            self._bag_scroll_count = 0
            self._empty_streak = 0
            self._panel_opened_at = time.monotonic()
            return self.round_wait(None, wait=0.3)

        if time.monotonic() - self._unlock_started > UNLOCK_WAIT_TIMEOUT:
            log.info('未能进入解锁界面，继续巡查')
            self._unlock_pending = False
            return self.round_wait(None, wait=0.2)

        # 光圈还没出现，继续快速探测
        return self.round_wait(None, wait=0.02)

    def _handle_panel(self, screen) -> OperationRoundResult:
        """开箱后的面板处理。

        丢弃模式：每轮都先扫背包（捡进来的东西该丢就丢），再看结果格要不要按 F 拾取。
        拾取模式：按规则挑一件拖进背包。
        两个模式都处理完、箱子确实空了，才按设置关箱。
        """
        now = time.monotonic()
        if not panel_open(self.ctx, screen):
            # 面板没了：脚本自己关的会把 _panel_watch 清掉，还留着说明是玩家手动关的
            # 只有真开过面板（物品出现过）才可能是玩家手动关的；
            # 只是路过被别的箱子挡住、根本没开过的不算
            if self._panel_watch and self._panel_armed and self._last_target:
                self._manual_closed_name = self._last_target
                self._manual_closed_at = now
            self._panel_watch = False
            self._panel_armed = False
            self._last_interact_at = now
            return self.round_wait(None, wait=0.3)

        # 模式切换（拾取/丢弃）时重置面板状态，避免拿旧模式的数据做判断
        mode = 'discard' if self.config.auto_discard_enabled else 'loot'
        if mode != self._last_mode:
            self._last_mode = mode
            self._panel_armed = False
            self._bag_scroll_count = 0
            self._empty_streak = 0

        # 开箱后静默期：物品还在一个个加载
        if now - self._panel_opened_at < PANEL_LOAD_GRACE_SECONDS:
            return self.round_wait(None, wait=0.3)

        disabled = pickup_all_disabled(screen)
        if not self._panel_armed:
            if self._has_visible_item(screen):
                self._panel_armed = True
            elif now - self._panel_opened_at >= PANEL_NO_ITEM_TIMEOUT:
                self._panel_armed = True
            else:
                return self.round_wait(None, wait=0.3)

        # ---- 丢弃模式：每轮先扫背包 ----
        if self.config.auto_discard_enabled:
            handled = self._discard_one(screen)
            if handled:
                return self.round_wait(None, wait=0.55)
            # 背包没东西可丢：结果格还有物品就按 F 拾取
            if not self._all_result_slots_empty(screen):
                if now - self._last_pickup_all_at >= 0.55:
                    log.info('全部拾取')
                    self.ctx.controller.btn_press('f', press_time=0.05)
                    self._last_pickup_all_at = now
                return self.round_wait(None, wait=0.4)
            # 结果格也空了：按设置关箱
            if self.config.auto_close_box:
                log.info('箱子已搜空，关闭面板')
                self.ctx.controller.btn_press('esc', press_time=0.1)
                self._panel_watch = False
                self._panel_armed = False
                self._last_interact_at = now
                return self.round_wait(None, wait=0.5)
            return self.round_wait(None, wait=0.5)

        # ---- 拾取模式 ----
        empty = disabled and self._all_result_slots_empty(screen)
        if not empty:
            self._empty_streak = 0
            if self.config.auto_loot_enabled:
                return self._auto_loot(screen)
            return self.round_wait(None, wait=0.4)

        # 连续两次确认空才关，避免加载/动画瞬间误判
        self._empty_streak += 1
        if self._empty_streak < 2:
            return self.round_wait(None, wait=0.3)

        if not self.config.auto_close_box:
            return self.round_wait(None, wait=0.5)

        # 先按 R 整理背包（同种物品堆叠），下一轮再关箱
        if not self._bag_sorted:
            log.info('整理背包')
            self.ctx.controller.btn_press('r', press_time=0.1)
            self._bag_sorted = True
            return self.round_wait(None, wait=0.9)

        log.info('关闭面板')
        self._click_search_back()
        self._panel_watch = False
        self._panel_armed = False
        self._bag_sorted = False
        self._last_interact_at = now
        return self.round_wait(None, wait=0.5)

    def _click_search_back(self) -> None:
        """点左上角的「搜查返回」按钮关面板。

        原版 close_search.py 就是这么关的：点按钮比按 ESC 稳，
        ESC 在有些界面会被当成别的操作（比如关掉暂停菜单）。
        """
        from one_dragon.base.geometry.point import Point

        self.ctx.controller.click(Point(157, 73), press_time=0.05)

    def _scroll_bag(self) -> None:
        """把鼠标放到背包格子上滚一格，翻到下一批格子。

        滚轮要先把鼠标移进背包区域并点一下，游戏才认这个区域的滚动。
        """
        from one_dragon.base.geometry.point import Point

        log.info('背包翻页')
        center = Point(460, 600)
        self.ctx.controller.click(center, press_time=0.05)
        # scroll 必须显式传 1920x1080 逻辑坐标：不传会拿物理鼠标位置当逻辑坐标，
        # 转换失败报「滚动位置不在游戏窗口区域」。正数是向下滚。
        self.ctx.controller.scroll(2, pos=center)

    def _has_visible_item(self, screen) -> bool:
        """结果格里有没有真的物品（不含加载中的空槽）。"""
        import cv2
        import numpy as np

        rows = rows_from_pickup_button(screen)
        for center in smart_result_centers(screen, rows):
            half = 30
            x1, y1 = int(center.x) - half, int(center.y) - half
            x2, y2 = int(center.x) + half, int(center.y) + half
            if x1 < 0 or y1 < 0 or x2 > screen.shape[1] or y2 > screen.shape[0]:
                continue
            crop = screen[y1:y2, x1:x2]
            gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
            if float(np.std(gray)) >= ITEM_VISIBLE_STD:
                return True
        return False

    def _drag(self, start, end) -> None:
        """拖拽物品。时序抄原版 store.py：按下等 0.3 秒、移动 0.3 秒、松手前等 0.2 秒。"""
        from one_dragon.base.controller.drag_timing import DragTiming

        self.ctx.controller.drag_to(
            end=end,
            start=start,
            timing=DragTiming(press_wait=0.18, move_duration=0.22, release_wait=0.12),
        )

    def _all_result_slots_empty(self, screen) -> bool:
        """结果格里是不是一件东西都没有了。"""
        rows = rows_from_pickup_button(screen)
        for center in smart_result_centers(screen, rows):
            if slot_occupied(screen, center):
                return False
        return True

    def _should_take(self, quality: str, item_type: str) -> bool:
        """按设置里的品类规则判断这件物品要不要拿。"""
        key = TYPE_RULE_KEY.get(item_type)
        if key is None:
            # 类型没认出来（角标对不上时常见）：按品质兜底，S/Z 拿
            return quality in ('S', 'Z')
        return quality in self.config.pick_qualities(key)

    def _discard_one(self, screen) -> bool:
        """扫背包，找到该丢的就拖到中间丢掉，返回是否丢了东西。"""
        from one_dragon.base.geometry.point import Point

        bag_centers = self._backpack_centers(screen)
        if bag_centers is None:
            return False

        # 可见格子全满时先滚动，找下面还有没有空位/物品
        if all(slot_occupied(screen, slot) for slot in bag_centers):
            if self._bag_scroll_count < 3:
                self._scroll_bag()
                self._bag_scroll_count += 1
                return False
            self._bag_scroll_count = 0

        whitelist = self.config.discard_whitelist()
        for slot in bag_centers:
            if not slot_occupied(screen, slot):
                continue
            quality = identify_quality(screen, slot)
            item_type = identify_type(screen, slot)
            if item_type == ITEM_TYPE_OTHER and quality == '?':
                continue
            # 金币不占格子，任何情况都不丢
            if item_type == ITEM_TYPE_CURRENCY or '金币' in item_type:
                continue
            key = TYPE_RULE_KEY.get(item_type)
            should_discard = key is not None and quality in self.config.discard_qualities(key)
            if should_discard and whitelist:
                for name in whitelist:
                    if name and name in item_type:
                        should_discard = False
                        break
            if should_discard:
                log.info(f'丢弃 {item_type}{quality}')
                self._drag(slot, Point(*DISCARD_POINT))
                return True
        return False

    def _backpack_centers(self, screen) -> tuple | None:
        """找背包格子：OCR 定位「背包 (n/m)」标题，再按行距算格心。

        两个界面都要认：
        - 搜刮面板：标题在左侧中部，区域 (150,440)-(620,570)
        - 独立背包界面：标题在顶部
        都读不到就用搜刮面板的固定标题位置兜底（实测 y≈514）。
        """
        from one_dragon.base.geometry.rectangle import Rect

        # 优先动态找格子：背包滚动过也能定位
        located = locate_backpack_centers(screen)
        if located:
            return located
        # 动态失败：按背包标题定位，再按行距算
        for area in ((150, 440, 620, 570), (150, 40, 700, 130)):
            hits = self.ctx.ocr_service.get_ocr_result_list(
                image=screen, rect=Rect(*area))
            for hit in (hits or []):
                text = hit.data or ''
                if '背包' in text:
                    return backpack_centers(int(hit.center.y))
        # 兜底：搜刮面板的标题固定位置
        return backpack_centers(514)

    def _auto_loot(self, screen) -> OperationRoundResult:
        """从结果格里挑一件该拿的，拖进背包空格。"""
        log.info('开始识别结果格')
        rows = rows_from_pickup_button(screen)
        centers = smart_result_centers(screen, rows)
        bag_centers = self._backpack_centers(screen)
        if bag_centers is None:
            return self.round_wait(None, wait=0.4)

        # 找该拿的物品（从左到右、从上到下）
        chosen = None
        discard = None
        for center in centers:
            if not slot_occupied(screen, center):
                continue
            quality = identify_quality(screen, center)
            item_type = identify_type(screen, center)
            if quality == '?':
                # 物料还在加载（Z 级搜得慢），这一轮先不判
                log.info('物品还在加载，稍后再识别')
                return self.round_wait(None, wait=0.5)
            # 金币不占格子但也要捡，直接纳入拾取
            if item_type == ITEM_TYPE_CURRENCY or '金币' in item_type:
                chosen = (center, quality, item_type)
                break
            take = self._should_take(quality, item_type)
            log.info(f'读到物品：{item_type} {quality} → {"拿" if take else "丢"}')
            if take:
                chosen = (center, quality, item_type)
                break
            if discard is None:
                discard = (center, quality, item_type)

        # 先拿该拿的
        if chosen is None:
            # 没有要拿的：把不要的丢掉
            if discard is not None:
                center, quality, item_type = discard
                log.info(f'丢弃 {item_type}{quality}')
                from one_dragon.base.geometry.point import Point
                self._drag(center, Point(*DISCARD_POINT))
                return self.round_wait(None, wait=0.7)
            self._last_interact_at = time.monotonic()
            return self.round_wait(None, wait=0.45)

        # 找背包的空格
        target = None
        for slot in bag_centers:
            if not slot_occupied(screen, slot):
                target = slot
                break
        if target is None:
            # 可见的几排都满了：滚一轮再看，别直接判定背包满
            if self._bag_scroll_count < 3:
                self._scroll_bag()
                self._bag_scroll_count += 1
                return self.round_wait(None, wait=0.5)
            self._last_interact_at = time.monotonic()
            return self.round_wait(None, wait=0.8)

        center, quality, item_type = chosen
        log.info(f'拾取 {item_type}{quality} 放进背包')
        # 第一格直接拖容易抓不起来，先单击选中再拖
        if center == centers[0]:
            self.ctx.controller.click(center, press_time=0.05)
        self._drag(center, target)
        return self.round_wait(None, wait=0.7)

    # ---------- 节点 ----------

    @operation_node(name='开始', is_start_node=True)
    def start(self) -> OperationRoundResult:
        """打印启动信息，进入监控。"""
        containers = enabled_containers(self.config.container_values())
        if not containers:
            log.warning('没有勾选任何容器，自动开箱不会生效')
        else:
            log.info(f'贝果助手增强启动，监视 {len(containers)} 种容器：{"、".join(containers.values())}')
        return self.round_success('巡查中')

    @node_from(from_name='开始')
    @operation_node(name='监控', node_max_retry_times=999999, screenshot_before_round=False, mute=True)
    def watch(self) -> OperationRoundResult:
        """循环盯着交互提示，发现目标容器就开。"""
        if not self.config.auto_open_enabled:
            return self.round_wait(None, wait=1.0)

        self.screenshot()
        screen = self.last_screenshot
        if screen is None:
            return self.round_wait(None, wait=0.6)

        # 解锁优先：开箱后只跑图像判断
        if self._unlock_pending:
            return self._handle_unlock(screen)

        # 面板监视：刚开过箱，或者玩家自己开的箱子，都接管
        if not self._panel_watch and panel_open(self.ctx, screen):
            log.info('检测到面板，接管')
            self._panel_watch = True
            self._panel_armed = False
            self._bag_sorted = False
            self._bag_scroll_count = 0
            self._empty_streak = 0
            self._panel_opened_at = time.monotonic()
        if self._panel_watch:
            return self._handle_panel(screen)

        now = time.monotonic()
        if now - self._last_interact_at < INTERACT_COOLDOWN:
            return self.round_wait(None, wait=0.3)

        targets = enabled_containers(self.config.container_values())
        found = find_target(self.ctx, screen, targets)
        if found is None:
            if len(self._debug_texts) < 3 and int(now) % 30 == 0:
                self._debug_texts = prompt_texts(self.ctx, screen)
                if self._debug_texts:
                    log.debug(f'提示区当前文字：{self._debug_texts}')
            return self.round_wait(None, wait=WATCH_INTERVAL)

        # 目标不在选中行：用滚轮切过去，下一轮再看
        if found.step != 0:
            scroll_prompt(self.ctx, down=found.step > 0)
            return self.round_wait(None, wait=0.25)

        key, label = found.key, found.label

        # 刚被玩家手动关掉的箱子，不再自动打开；滚轮切下一个目标
        if (self.config.skip_manual_closed and label == self._manual_closed_name
                and now - self._manual_closed_at < MANUAL_CLOSED_COOLDOWN):
            log.info(f'{label} 刚被手动关过，换下一个')
            scroll_prompt(self.ctx, down=True)
            self._last_interact_at = now
            return self.round_wait(None, wait=0.25)

        if has_opened_check(screen):
            log.info(f'{label} 此前已经开过，跳过')
            self._last_interact_at = time.monotonic()
            return self.round_wait(None, wait=WATCH_INTERVAL)

        # 长按型（机械保险箱、数据机箱）按住不放，点按型点一下
        hold_seconds = LONG_PRESS_SECONDS if found.hold else INTERACT_TAP_SECONDS
        way = "长按" if found.hold else "点按"
        log.info(f'发现目标容器：{label}，{way} F 开启')
        self.ctx.controller.interact(
            press=True,
            press_time=hold_seconds,
            release=True,
        )
        self._last_target = label
        if key == SAFE_KEY:
            # 电子保险箱：马上进解锁循环
            self._unlock_pending = True
            self._unlock_started = time.monotonic()
            self._ring_armed = True
            return self.round_wait(None, wait=0.02)

        self._last_interact_at = time.monotonic()
        self._panel_watch = True
        self._panel_armed = False
        self._bag_sorted = False
        self._bag_scroll_count = 0
        self._empty_streak = 0
        self._panel_opened_at = time.monotonic()
        return self.round_wait(None, wait=0.3)
