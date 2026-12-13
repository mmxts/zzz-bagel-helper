"""贝果助手增强的设置页。

三个大功能各占一个可折叠分组，分组标题右侧是总开关，子项收在下面：
- 自动开箱：自动开启的容器（17 种）
- 自动拾取：拾取规则、白名单、低出货跳过
- 自动时停：（开发中）
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon,
    LineEdit,
    SimpleCardWidget,
    StrongBodyLabel,
    SwitchButton,
    IndicatorPosition,
)

from one_dragon_qt.services.app_setting.app_setting_provider import GroupIdMixin
from one_dragon_qt.widgets.setting_card.expand_setting_card_group import ExpandSettingCardGroup
from one_dragon_qt.widgets.vertical_scroll_interface import VerticalScrollInterface

from .. import const
from ..config import BagelHelperConfig
from ..defs import CONTAINER_TYPES, ITEM_TYPES
from .widgets import ContainerToggle, QualityLadder, TextSwitch, ladder_flow

if TYPE_CHECKING:
    from zzz_od.context.zzz_context import ZContext


class BagelHelperSettingInterface(VerticalScrollInterface, GroupIdMixin):
    """贝果助手增强的设置页。"""

    def __init__(self, ctx: ZContext, parent: QWidget | None = None) -> None:
        super().__init__(
            content_widget=None,
            object_name='bagel_helper_setting',
            nav_text_cn='贝果助手增强设置',
            parent=parent,
        )
        self.ctx: ZContext = ctx
        self.config: BagelHelperConfig | None = None
        self._container_toggles: dict[str, ContainerToggle] = {}
        self._ladders: dict[str, QualityLadder] = {}
        self._auto_open_switch: TextSwitch | None = None
        self._auto_loot_switch: TextSwitch | None = None
        self._skip_low_yield_switch: TextSwitch | None = None
        self._whitelist_edit: LineEdit | None = None
        self._auto_close_switch: TextSwitch | None = None
        self._skip_manual_switch: TextSwitch | None = None
        self._auto_discard_switch: TextSwitch | None = None
        self._loot_switch_in_group: TextSwitch | None = None
        self._discard_ladders: dict[str, QualityLadder] = {}
        self._blacklist_edit: LineEdit | None = None

    # ---------- 配置 ----------

    def _load_config(self) -> BagelHelperConfig:
        if self.config is None:
            self.config = self.ctx.run_context.get_config(
                app_id=const.APP_ID,
                instance_idx=self.ctx.current_instance_idx,
                group_id=self.group_id,
            )
        return self.config

    # ---------- 小工具 ----------

    @staticmethod
    def _switch(checked: bool, parent: QWidget) -> TextSwitch:
        return TextSwitch(checked, parent)

    @staticmethod
    def _body(parent: QWidget) -> tuple[QWidget, QVBoxLayout]:
        widget = QWidget(parent)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(24, 6, 16, 10)
        layout.setSpacing(6)
        return widget, layout

    # ---------- 页面 ----------

    def get_content_widget(self) -> QWidget:
        config = self._load_config()
        widget = QWidget(self)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        layout.addWidget(self._make_auto_open_group(widget, config))
        layout.addWidget(self._make_auto_loot_group(widget, config))
        layout.addWidget(self._make_auto_stop_group(widget, config))
        layout.addStretch(1)
        self._refresh_ladders(config)
        return widget

    # ---- 自动开箱 ----

    def _make_auto_open_group(self, parent: QWidget, config: BagelHelperConfig) -> QWidget:
        group = ExpandSettingCardGroup(
            FluentIcon.SYNC, '自动开箱',
            content='靠近勾选的容器时自动按 F 开箱；关掉完全不动作',
            parent=parent,
        )
        self._auto_open_switch = self._switch(config.auto_open_enabled, group)
        self._auto_open_switch.button.checkedChanged.connect(self._on_auto_open_changed)
        group.addHeaderWidget(self._auto_open_switch)

        body, body_layout = self._body(group)
        body_layout.addWidget(CaptionLabel('自动开启的容器（默认开启六种高价值容器，其余想开就点成「开」）', body))

        toggles: list[QWidget] = []
        for key, label, _default in CONTAINER_TYPES:
            toggle = ContainerToggle(key, label, config.container_enabled(key), body)
            toggle.toggled.connect(self._on_container_toggled)
            self._container_toggles[key] = toggle
            toggles.append(toggle)
        body_layout.addWidget(ladder_flow(toggles, body))
        body_layout.addSpacing(8)
        close_row = QHBoxLayout()
        close_text = QVBoxLayout()
        close_text.setSpacing(2)
        close_text.addWidget(BodyLabel('自动关箱', body))
        close_text.addWidget(CaptionLabel('暂不启用：偶尔在未搜完容器时误判关箱', body))
        close_row.addLayout(close_text, 1)
        self._auto_close_switch = TextSwitch(config.auto_close_box, body)
        self._auto_close_switch.button.checkedChanged.connect(self._on_auto_close_changed)
        close_row.addWidget(self._auto_close_switch)
        body_layout.addLayout(close_row)

        # 手动关过的箱子不再自动开
        manual_row = QHBoxLayout()
        manual_text = QVBoxLayout()
        manual_text.setSpacing(2)
        manual_text.addWidget(BodyLabel('跳过手动关过的箱子', body))
        manual_text.addWidget(CaptionLabel('你手动关掉的箱子，两分钟内不再自动打开', body))
        manual_row.addLayout(manual_text, 1)
        self._skip_manual_switch = TextSwitch(config.skip_manual_closed, body)
        self._skip_manual_switch.button.checkedChanged.connect(
            self._on_skip_manual_changed)
        manual_row.addWidget(self._skip_manual_switch)
        body_layout.addLayout(manual_row)

        group.addSettingCards([body])
        self._bold_group_title(group)
        return group

    def _bold_group_title(self, group: QWidget) -> None:
        """把折叠组的标题加粗放大，三大功能一眼分清。"""
        try:
            label = group.card.titleLabel
            label.setStyleSheet('font-weight: 600; font-size: 15px;')
        except Exception:
            pass

    # ---- 自动拾取 ----

    def _make_auto_loot_group(self, parent: QWidget, config: BagelHelperConfig) -> QWidget:
        group = ExpandSettingCardGroup(
            FluentIcon.TILES, '自动拾取或丢弃',
            content='开箱后按规则挑东西拿，或者把不值钱的丢掉；两种方式互斥',
            parent=parent,
        )
        self._auto_loot_switch = self._switch(config.auto_loot_enabled, group)
        self._auto_loot_switch.button.checkedChanged.connect(self._on_auto_loot_changed)
        group.addHeaderWidget(self._auto_loot_switch)

        # 互斥提示
        hint_body, hint_layout = self._body(group)
        hint = CaptionLabel(
            '自动拾取和自动丢弃互斥：开启其中一个，另一个会自动关闭。', hint_body)
        hint.setWordWrap(True)
        hint_layout.addWidget(hint)

        # ---- 自动拾取 ----
        loot_body, loot_layout = self._body(group)
        loot_row = QHBoxLayout()
        loot_text = QVBoxLayout()
        loot_text.setSpacing(2)
        loot_title = BodyLabel('● 自动拾取', loot_body)
        loot_title.setStyleSheet('font-weight: 600; font-size: 15px; color: #0f6cbd;')
        loot_text.addWidget(loot_title)
        loot_text.addWidget(CaptionLabel('按规则把值钱的挑出来，拖进背包', loot_body))
        loot_row.addLayout(loot_text, 1)
        shelf = TextSwitch(config.auto_loot_enabled, loot_body)
        shelf.button.checkedChanged.connect(self._on_auto_loot_changed)
        self._loot_switch_in_group = shelf
        loot_row.addWidget(shelf)
        loot_layout.addLayout(loot_row)

        loot_layout.addWidget(CaptionLabel('拾取规则：点字母切换该品质是否拾取', loot_body))
        ladders: list[QWidget] = []
        for type_key, type_label in ITEM_TYPES:
            ladder = QualityLadder(type_label, loot_body)
            ladder.quality_clicked.connect(
                lambda quality, key=type_key: self._on_quality_clicked(key, quality))
            self._ladders[type_key] = ladder
            ladders.append(ladder)
        loot_layout.addWidget(ladder_flow(ladders, loot_body))

        loot_layout.addWidget(CaptionLabel('白名单：名字里带这些就必捡', loot_body))
        self._whitelist_edit = LineEdit(loot_body)
        self._whitelist_edit.setPlaceholderText('例如：骸影·黄金邦布,猎犬獠牙,赭石碎片')
        self._whitelist_edit.setText(config.whitelist_text)
        self._whitelist_edit.editingFinished.connect(self._on_whitelist_changed)
        loot_layout.addWidget(self._whitelist_edit)


        # ---- 自动丢弃 ----
        discard_body, discard_layout = self._body(group)
        discard_row = QHBoxLayout()
        discard_text = QVBoxLayout()
        discard_text.setSpacing(2)
        discard_title = BodyLabel('● 自动丢弃', discard_body)
        discard_title.setStyleSheet('font-weight: 600; font-size: 15px; color: #b45309;')
        discard_text.addWidget(discard_title)
        discard_text.addWidget(CaptionLabel(
            '先把箱子里的东西全部捡进背包，再把不值钱的拖到中间丢掉', discard_body))
        discard_row.addLayout(discard_text, 1)
        self._auto_discard_switch = TextSwitch(config.auto_discard_enabled, discard_body)
        self._auto_discard_switch.button.checkedChanged.connect(
            self._on_auto_discard_changed)
        discard_row.addWidget(self._auto_discard_switch)
        discard_layout.addLayout(discard_row)

        discard_layout.addWidget(CaptionLabel('丢弃规则：点字母切换该品质是否丢弃', discard_body))
        discard_ladders: list[QWidget] = []
        for type_key, type_label in ITEM_TYPES:
            ladder = QualityLadder(type_label, discard_body)
            ladder.quality_clicked.connect(
                lambda quality, key=type_key: self._on_discard_quality_clicked(key, quality))
            self._discard_ladders[type_key] = ladder
            discard_ladders.append(ladder)
        discard_layout.addWidget(ladder_flow(discard_ladders, discard_body))

        discard_layout.addWidget(CaptionLabel('丢弃白名单：名单里的东西不丢（暂时按类型名匹配）', discard_body))
        self._blacklist_edit = LineEdit(discard_body)
        self._blacklist_edit.setPlaceholderText('多个用逗号分隔')
        self._blacklist_edit.setText(config.discard_whitelist_text)
        self._blacklist_edit.editingFinished.connect(self._on_blacklist_changed)
        discard_layout.addWidget(self._blacklist_edit)

        # ---- 低出货跳过（两个模式共用，放最下面）----
        skip_body, skip_layout = self._body(group)
        skip_row = QHBoxLayout()
        skip_text = QVBoxLayout()
        skip_text.setSpacing(2)
        skip_text.addWidget(BodyLabel('低出货跳过', skip_body))
        skip_text.addWidget(CaptionLabel(
            '出货格数太少就不搜：机械保险箱和数据机箱 3 格以内、公文包 1 格', skip_body))
        skip_row.addLayout(skip_text, 1)
        self._skip_low_yield_switch = self._switch(config.skip_low_yield, skip_body)
        self._skip_low_yield_switch.button.checkedChanged.connect(
            self._on_skip_low_yield_changed)
        skip_row.addWidget(self._skip_low_yield_switch)
        skip_layout.addLayout(skip_row)

        group.addSettingCards([hint_body, loot_body, discard_body, skip_body])
        self._bold_group_title(group)
        return group

    def _make_auto_stop_group(self, parent: QWidget, config: BagelHelperConfig) -> QWidget:
        group = ExpandSettingCardGroup(
            FluentIcon.HISTORY, '自动时停舔包',
            content='开发中：开箱后靠暂停页面让物资加载完，再回来一次拿完',
            parent=parent,
        )
        switch = self._switch(False, group)
        switch.setEnabled(False)
        group.addHeaderWidget(switch)

        body, body_layout = self._body(group)
        body_layout.addWidget(CaptionLabel('这个功能还没做，先把前面两个跑顺。', body))
        group.addSettingCards([body])
        self._bold_group_title(group)
        return group

    # ---------- 刷新 ----------

    def _refresh_ladders(self, config: BagelHelperConfig) -> None:
        for type_key, ladder in self._ladders.items():
            qualities = config.pick_qualities(type_key)
            if not qualities:
                ladder.set_state((), '不捡')
            else:
                ladder.set_state(qualities, '捡 ' + '、'.join(qualities))
        for type_key, ladder in self._discard_ladders.items():
            qualities = config.discard_qualities(type_key)
            if not qualities:
                ladder.set_state((), '不丢')
            else:
                ladder.set_state(qualities, '丢 ' + '、'.join(qualities))

    # ---------- 事件 ----------

    def _on_auto_open_changed(self, checked: bool) -> None:
        self._load_config().auto_open_enabled = bool(checked)

    def _on_auto_loot_changed(self, checked: bool) -> None:
        """自动拾取：开了就把自动丢弃关掉（互斥）。"""
        config = self._load_config()
        config.auto_loot_enabled = bool(checked)
        if checked:
            self._sync_discard_switch(False)

    def _on_auto_discard_changed(self, checked: bool) -> None:
        """自动丢弃：开了就把自动拾取关掉（互斥）。"""
        config = self._load_config()
        config.auto_discard_enabled = bool(checked)
        if checked:
            self._sync_loot_switch(False)

    def _sync_loot_switch(self, value: bool) -> None:
        if self._loot_switch_in_group is not None:
            self._loot_switch_in_group.button.blockSignals(True)
            self._loot_switch_in_group.setChecked(value)
            self._loot_switch_in_group.button.blockSignals(False)

    def _sync_discard_switch(self, value: bool) -> None:
        if self._auto_discard_switch is not None:
            self._auto_discard_switch.button.blockSignals(True)
            self._auto_discard_switch.setChecked(value)
            self._auto_discard_switch.button.blockSignals(False)

    def _on_discard_quality_clicked(self, type_key: str, quality: str) -> None:
        config = self._load_config()
        current = set(config.discard_qualities(type_key))
        if quality in current:
            current.discard(quality)
        else:
            current.add(quality)
        order = 'CBASZ'
        config.set_discard_qualities(
            type_key, tuple(sorted(current, key=lambda q: order.index(q))))
        self._refresh_ladders(config)

    def _on_blacklist_changed(self) -> None:
        if self._blacklist_edit is None:
            return
        self._load_config().discard_whitelist_text = self._blacklist_edit.text()

    def _on_skip_manual_changed(self, checked: bool) -> None:
        self._load_config().skip_manual_closed = bool(checked)

    def _on_auto_close_changed(self, checked: bool) -> None:
        self._load_config().auto_close_box = bool(checked)

    def _on_skip_low_yield_changed(self, checked: bool) -> None:
        self._load_config().skip_low_yield = bool(checked)

    def _on_container_toggled(self, key: str, checked: bool) -> None:
        self._load_config().set_container_enabled(key, checked)

    def _on_quality_clicked(self, type_key: str, quality: str) -> None:
        config = self._load_config()
        current = set(config.pick_qualities(type_key))
        if quality in current:
            current.discard(quality)
        else:
            current.add(quality)
        order = 'CBASZ'
        config.set_pick_qualities(
            type_key, tuple(sorted(current, key=lambda q: order.index(q))))
        self._refresh_ladders(config)

    def _on_whitelist_changed(self) -> None:
        if self._whitelist_edit is None:
            return
        self._load_config().whitelist_text = self._whitelist_edit.text()
