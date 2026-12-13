"""贝果助手增强版配置。"""

from __future__ import annotations

from one_dragon.base.operation.application.application_config import ApplicationConfig

from .const import APP_ID
from .defs import (
    CONTAINER_DEFAULT,
    CONTAINER_TYPES,
    DEFAULT_PICK_QUALITIES,
    DEFAULT_WHITELIST,
    ITEM_TYPES,
    QUALITY_ORDER,
)


class BagelHelperConfig(ApplicationConfig):
    """容器开关、拾取规则与白名单设置，按账号、应用组隔离。"""

    def __init__(self, instance_idx: int, group_id: str) -> None:
        super().__init__(APP_ID, instance_idx, group_id)

    # ---- 容器开关 ----

    def container_enabled(self, key: str) -> bool:
        """某种容器是否自动开；没配置过按默认值。"""
        return bool(self.get(f'container_{key}', CONTAINER_DEFAULT.get(key, False)))

    def set_container_enabled(self, key: str, enabled: bool) -> None:
        self.update(f'container_{key}', bool(enabled))

    def container_values(self) -> dict[str, bool]:
        """当前全部容器开关，key -> bool。"""
        return {key: self.container_enabled(key) for key, _, _ in CONTAINER_TYPES}

    # ---- 拾取规则 ----

    def pick_qualities(self, type_key: str) -> tuple[str, ...]:
        """某类物品要拾取的品质；没配置过按默认规则。"""
        stored = self.get(f'pick_{type_key}', None)
        if stored is None:
            return DEFAULT_PICK_QUALITIES.get(type_key, ())
        if not isinstance(stored, (list, tuple)):
            return ()
        return tuple(q for q in QUALITY_ORDER if q in stored)

    def set_pick_qualities(self, type_key: str, qualities: tuple[str, ...]) -> None:
        self.update(f'pick_{type_key}', list(qualities))

    def all_pick_rules(self) -> dict[str, tuple[str, ...]]:
        """全部类型的拾取品质，key -> 中文类型名。"""
        return {key: self.pick_qualities(key) for key, _ in ITEM_TYPES}

    # ---- 白名单 ----

    @property
    def whitelist_text(self) -> str:
        """白名单原始文本，逗号分隔。"""
        value = self.get('whitelist_text', None)
        if isinstance(value, str):
            return value
        return ','.join(DEFAULT_WHITELIST)

    @whitelist_text.setter
    def whitelist_text(self, text: str) -> None:
        self.update('whitelist_text', text or '')

    def whitelist_items(self) -> tuple[str, ...]:
        """白名单拆成名字列表。"""
        raw = self.whitelist_text.replace('，', ',').replace('、', ',')
        return tuple(item.strip() for item in raw.split(',') if item.strip())

    # ---- 通用开关 ----

    @property
    def auto_open_enabled(self) -> bool:
        """总开关：靠近容器自动开。"""
        return bool(self.get('auto_open_enabled', True))

    @auto_open_enabled.setter
    def auto_open_enabled(self, value: bool) -> None:
        self.update('auto_open_enabled', bool(value))

    @property
    def auto_loot_enabled(self) -> bool:
        """自动拾取：按规则挑东西拿。与自动丢弃互斥。"""
        return bool(self.get('auto_loot_enabled', True))

    @auto_loot_enabled.setter
    def auto_loot_enabled(self, value: bool) -> None:
        self.update('auto_loot_enabled', bool(value))
        if value:
            self.update('auto_discard_enabled', False)

    @property
    def auto_discard_enabled(self) -> bool:
        """自动丢弃：全部拾取后，把低价值的和黑名单里的拖到中间丢掉。与自动拾取互斥。"""
        return bool(self.get('auto_discard_enabled', False))

    @auto_discard_enabled.setter
    def auto_discard_enabled(self, value: bool) -> None:
        self.update('auto_discard_enabled', bool(value))
        if value:
            self.update('auto_loot_enabled', False)

    def discard_qualities(self, type_key: str) -> tuple[str, ...]:
        """某类物品要丢弃的品质。默认丢 C、B，值钱的不动。"""
        stored = self.get(f'discard_{type_key}', None)
        if not isinstance(stored, (list, tuple)):
            return ('C', 'B')
        return tuple(q for q in QUALITY_ORDER if q in stored)

    def set_discard_qualities(self, type_key: str, qualities: tuple[str, ...]) -> None:
        self.update(f'discard_{type_key}', list(qualities))

    @property
    def discard_whitelist_text(self) -> str:
        """丢弃白名单：名字里带这些的不丢（保护名单）。"""
        value = self.get('discard_whitelist_text', None)
        return value if isinstance(value, str) else ''

    @discard_whitelist_text.setter
    def discard_whitelist_text(self, text: str) -> None:
        self.update('discard_whitelist_text', text or '')

    def discard_whitelist(self) -> tuple[str, ...]:
        raw = self.discard_whitelist_text.replace('，', ',').replace('、', ',')
        return tuple(item.strip() for item in raw.split(',') if item.strip())

    @property
    def skip_manual_closed(self) -> bool:
        """手动关掉的箱子不再自动打开（默认开）。"""
        return bool(self.get('skip_manual_closed', True))

    @skip_manual_closed.setter
    def skip_manual_closed(self, value: bool) -> None:
        self.update('skip_manual_closed', bool(value))

    @property
    def auto_close_box(self) -> bool:
        """自动关箱：箱子搜空了就自动按 ESC 关掉。"""
        return bool(self.get('auto_close_box', False))

    @auto_close_box.setter
    def auto_close_box(self, value: bool) -> None:
        self.update('auto_close_box', bool(value))

    @property
    def skip_low_yield(self) -> bool:
        """低出货跳过：出货格数太少直接关面板。"""
        return bool(self.get('skip_low_yield', True))

    @skip_low_yield.setter
    def skip_low_yield(self, value: bool) -> None:
        self.update('skip_low_yield', bool(value))
