"""交互提示识别。

从原贝果插件的 vision/prompt_list.py 移植：
- highlight_center 找当前选中的那一行（左右边缘同时点亮的高亮圆弧）
- 读选中行上下各两行，凑成最多三行的可见列表
- 在列表里找目标容器；目标不在选中行时返回滚动方向，让调用方用滚轮切过去
- 容器类别按原版规则判断：机械保险箱、数据机箱要长按 F

之前图省事只读选中行、不做切换，靠近时如果选中行是地上的物品或不开的容器，
就愣着不动。现在按原版走。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from one_dragon.base.geometry.rectangle import Rect
from one_dragon.utils import str_utils

from ..defs import PROMPT_AREA

if TYPE_CHECKING:
    from cv2.typing import MatLike
    from zzz_od.context.zzz_context import ZContext


# 提示列表的行距（原版实测值）
ROW_STEP: float = 78.5
# 提示行的允许范围
ROW_Y_MIN: int = 460
ROW_Y_MAX: int = 730


@dataclass(frozen=True)
class PromptRow:
    """一行交互提示。"""

    y: int
    kind: str
    text: str


@dataclass(frozen=True)
class PromptTarget:
    """找到的目标容器，以及要不要滚轮切过去。"""

    key: str
    label: str
    hold: bool
    """是否长按（机械保险箱、数据机箱）。"""
    step: int
    """0 表示已经选中；-1 向上滚，1 向下滚。"""


# ---------- 高亮行定位（原版逻辑） ----------

def highlight_center(screen: MatLike) -> int | None:
    """找同时点亮的左右圆弧。背景零星同色或多个候选时不认选中行。"""
    crop = screen[430:760, 1320:1631]
    if crop.shape[:2] != (330, 311):
        return None
    edges = np.concatenate((crop[:, :17], crop[:, -17:]), axis=1)
    return _highlight_from_edges(edges)


def _highlight_from_edges(edges: MatLike) -> int | None:
    """只看提示框左右边缘，各占 17 列。"""
    hsv = cv2.cvtColor(edges, cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (24, 100, 120), (43, 255, 255))
    # 至少 30 行同时在两侧各有 2 个像素，才可能组成高亮行。
    if cv2.countNonZero(mask) < 30 * 2 * 2:
        return None
    left = np.count_nonzero(mask[:, :17], axis=1) >= 2
    right = np.count_nonzero(mask[:, -17:], axis=1) >= 2
    ys = np.flatnonzero(left & right)
    bands = np.split(ys, np.flatnonzero(np.diff(ys) > 2) + 1)
    centers = [430 + int((b[0] + b[-1]) // 2) for b in bands if 30 <= len(b) <= 68]
    return centers[0] if len(centers) == 1 else None


# ---------- 行文字 ----------

def text_at(ctx: ZContext, screen: MatLike, y: int) -> str:
    """读某一行提示的文字。

    右边界 1575 切在条目右侧自带的小圆圈之前，避免 OCR 时有时无地读出「O」。
    """
    hits = ctx.ocr_service.get_ocr_result_list(
        image=screen, rect=Rect(1400, y - 31, 1575, y + 31),
    )
    return ''.join(str_utils.remove_whitespace(hit.data or '') for hit in hits)


# ---------- 容器类别（原版逻辑） ----------

def _container_kind(text: str) -> str:
    """容器图标相同，长按容器和电子保险箱允许名称缺一个字。"""
    if not text or any(word in text for word in ('药粉', '拾取')):
        return 'unknown'
    for kind, title in (
        ('electronic_safe', '电子保险箱'),
        ('mechanical_safe', '机械保险箱'),
        ('mechanical_safe', '数据机箱'),
    ):
        if title in text or str_utils.find_by_lcs(title, text, 0.7):
            return kind
    return 'door' if '门' in text else 'box'


# 长按型的类别
HOLD_KINDS: frozenset[str] = frozenset({'mechanical_safe'})


def _read_row(ctx: ZContext, screen: MatLike, y: int) -> PromptRow | None:
    """读一行提示；行内汉字少于两个就不算一条。"""
    if not ROW_Y_MIN <= y <= ROW_Y_MAX:
        return None
    text = text_at(ctx, screen, y)
    if len(re.findall(r'[一-鿿]', text)) < 2:
        return None
    return PromptRow(y=y, kind=_container_kind(text), text=text)


def read_rows(ctx: ZContext, screen: MatLike) -> list[PromptRow]:
    """读选中行和上下各两行，按 y 从上到下排。"""
    center = highlight_center(screen)
    if center is None:
        return []
    rows: list[PromptRow] = []
    selected = _read_row(ctx, screen, center)
    if selected is not None:
        rows.append(selected)
    for direction in (-1, 1):
        for step in (1, 2):
            row = _read_row(ctx, screen, round(center + direction * step * ROW_STEP))
            if row is None:
                break
            rows.append(row)
    return sorted(rows, key=lambda row: row.y)


# ---------- 对外接口 ----------

def find_target(ctx: ZContext, screen: MatLike, targets: dict[str, str]) -> PromptTarget | None:
    """在可见提示列表里找目标容器。

    Args:
        ctx: 运行上下文，用它的 OCR 服务。
        screen: 整屏 RGB。
        targets: 目标容器，内部标识 -> 显示名。

    Returns:
        找到的目标（含是否需要滚轮、点按还是长按）；列表里没有返回 None。
    """
    if not targets:
        return None
    center = highlight_center(screen)
    if center is None:
        return None
    rows = read_rows(ctx, screen)
    if not rows:
        return None

    for row in rows:
        for key, label in targets.items():
            if label not in row.text:
                continue
            hold = row.kind in HOLD_KINDS
            if row.y == center:
                return PromptTarget(key=key, label=label, hold=hold, step=0)
            return PromptTarget(
                key=key, label=label, hold=hold,
                step=1 if row.y > center else -1,
            )
    return None


def prompt_texts(ctx: ZContext, screen: MatLike) -> list[str]:
    """把提示区域的文字全读出来，调试用。"""
    x1, y1, x2, y2 = PROMPT_AREA
    hits = ctx.ocr_service.get_ocr_result_list(
        image=screen,
        rect=Rect(x1, y1, x2, y2),
    )
    return [str_utils.remove_whitespace(hit.data or '') for hit in hits if hit.data]


# 已开启的对钩：交互提示胶囊左侧的图标位，绿色圆形对勾
CHECK_ICON_AREA = (1280, 430, 1370, 750)


def has_opened_check(screen: MatLike) -> bool:
    """提示区域里有没有绿色的「已开启」对勾。

    游戏里已经开过的容器，交互提示胶囊左边的图标会从黑色 F 变成绿色对勾。
    """
    x1, y1, x2, y2 = CHECK_ICON_AREA
    crop = screen[y1:y2, x1:x2]
    if crop is None or crop.size == 0:
        return False
    hsv = cv2.cvtColor(crop, cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (45, 110, 110), (85, 255, 255))
    return int(cv2.countNonZero(mask)) > 260


def scroll_prompt(ctx: ZContext, down: bool) -> None:
    """在当前位置发一格垂直滚轮，切换选中的提示行。"""
    import ctypes

    ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120 if down else 120, 0)
