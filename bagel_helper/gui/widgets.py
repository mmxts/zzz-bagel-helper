"""贝果助手增强的界面组件：品质阶梯、标签、流式布局。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentStyleSheet,
    setCustomStyleSheet,
    setFont,
)

QUALITY_ORDER: tuple[str, ...] = ('C', 'B', 'A', 'S', 'Z')

QUALITY_COLORS: dict[str, tuple[tuple[str, str, str], tuple[str, str, str]]] = {
    'C': (('#404650', '#edf0f4', '#bcc3cd'), ('#e0e4eb', '#353b44', '#656e7b')),
    'B': (('#145b87', '#e8f3fc', '#8db9d9'), ('#a6d9ff', '#203a4d', '#4b85ab')),
    'A': (('#6939a0', '#f1eafb', '#b99bd9'), ('#dbc0ff', '#3a2c4e', '#8e6bb7')),
    'S': (('#795200', '#fff3d6', '#d8b366'), ('#ffda82', '#473a20', '#a88b49')),
    'Z': (('#a32849', '#ffe9ef', '#dd97aa'), ('#ffb3c6', '#4b2935', '#b56d84')),
}
"""品质配色：亮色、暗色主题各一组，依次为文字、底色和边框。"""


class QualityLadder(QWidget):
    """一种物品类型的品质阶梯：类型名、C B A S Z 五个按钮和一句当前值。"""

    quality_clicked = Signal(str)
    """点了某个品质按钮，参数为品质字母。"""

    WIDTH: int = 330

    _EMPTY_COLORS: tuple[tuple[str, str, str], tuple[str, str, str]] = (
        ('#a0a4aa', '#ffffff', '#dcdfe4'),
        ('#7a7e85', '#2b2b2b', '#45474d'),
    )

    def __init__(self, name: str, parent: QWidget, note: str = '') -> None:
        super().__init__(parent)
        self.setFixedWidth(self.WIDTH)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(10)

        names = QVBoxLayout()
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(0)
        label = BodyLabel(name, self)
        label.setFixedWidth(72)
        names.addWidget(label)
        if note:
            caption = CaptionLabel(note, self)
            caption.setFixedWidth(72)
            caption.setToolTip(f'{name}：{note}')
            names.addWidget(caption)
        row.addLayout(names)

        buttons = QHBoxLayout()
        buttons.setSpacing(3)
        self._buttons: dict[str, QPushButton] = {}
        for quality in QUALITY_ORDER:
            button = QPushButton(quality, self)
            button.setObjectName('ladderButton')
            button.setFixedSize(30, 26)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(f'{name}-{quality}')
            FluentStyleSheet.LABEL.apply(button)
            setFont(button, 13, QFont.Weight.Bold)
            button.clicked.connect(
                lambda _checked=False, value=quality: self.quality_clicked.emit(value),
            )
            buttons.addWidget(button)
            self._buttons[quality] = button
        row.addLayout(buttons)

        self._value: CaptionLabel = CaptionLabel(self)
        row.addWidget(self._value, 1)
        self.set_state((), '')

    def set_state(self, filled: tuple[str, ...], text: str, warn: bool = False) -> None:
        """设置已选中的品质和右侧说明。"""
        for quality, button in self._buttons.items():
            light, dark = QUALITY_COLORS[quality] if quality in filled else self._EMPTY_COLORS
            setCustomStyleSheet(
                button,
                *(
                    f'QPushButton#ladderButton {{ color: {color}; background: {background}; '
                    f'border: 1px solid {border}; border-radius: 4px; padding: 0px; font-weight: bold; }}'
                    for color, background, border in (light, dark)
                ),
            )
        self._value.setText(text)
        if warn:
            self._value.setTextColor('#a4262c', '#f0b6bb')


class ContainerToggle(QWidget):
    """一种容器类型：名字 + 开/关状态块。

    用 QLabel 而不是 QPushButton：按钮的文字会被 qfluentwidgets 的全局样式吃掉
    （之前渲染成一片空白），QLabel 的文字和底色一定画出来。点击整行切换。
    """

    toggled = Signal(str, bool)

    WIDTH: int = 330

    def __init__(self, key: str, label: str, checked: bool, parent: QWidget) -> None:
        super().__init__(parent)
        self.key = key
        self.setFixedWidth(self.WIDTH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(10)

        name = BodyLabel(label, self)
        name.setFixedWidth(110)
        row.addWidget(name)

        self.state_label = QLabel(self)
        self.state_label.setObjectName('containerState')
        self.state_label.setFixedSize(52, 26)
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.state_label)
        row.addStretch(1)

        self._checked = bool(checked)
        self._apply_style()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._on_clicked()
        super().mousePressEvent(event)

    def _on_clicked(self) -> None:
        self._checked = not self._checked
        self._apply_style()
        self.toggled.emit(self.key, self._checked)

    def set_checked(self, checked: bool) -> None:
        self._checked = bool(checked)
        self._apply_style()

    @property
    def is_checked(self) -> bool:
        return self._checked

    def _apply_style(self) -> None:
        self.state_label.setText('开' if self._checked else '关')
        if self._checked:
            color, background = '#ffffff', '#0f6cbd'
        else:
            color, background = '#4a4f57', '#eef0f3'
        self.state_label.setStyleSheet(
            f'QLabel#containerState {{'
            f' color: {color}; background-color: {background};'
            f' border-radius: 4px; font-weight: bold; font-size: 13px;'
            f' }}'
        )


class TextSwitch(QWidget):
    """带中文「开/关」文字的开关。

    qfluentwidgets 的 SwitchButton 默认显示英文 On/Off，通过 _onText/_offText
    改成中文；这里只包一层，保证初始值和变化时都同步文字。
    """

    def __init__(self, checked: bool, parent: QWidget) -> None:
        super().__init__(parent)
        from qfluentwidgets import IndicatorPosition, SwitchButton

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.button = SwitchButton(self, IndicatorPosition.RIGHT)
        self.button._onText = '开'
        self.button._offText = '关'
        self.button.label.setText('开' if checked else '关')
        self.button.setChecked(bool(checked))
        self.button.checkedChanged.connect(self._on_changed)
        row.addWidget(self.button)

    def _on_changed(self, checked: bool) -> None:
        self.button.label.setText('开' if checked else '关')

    def isChecked(self) -> bool:
        return bool(self.button.isChecked())

    def setChecked(self, checked: bool) -> None:
        self.button.setChecked(bool(checked))
        self.button.label.setText('开' if checked else '关')


def ladder_flow(widgets: list[QWidget], parent: QWidget) -> QWidget:
    """把一堆固定宽度的组件排成两列（窄了自动换行）。"""
    host = QWidget(parent)
    grid = QHBoxLayout(host)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(12)
    left = QVBoxLayout()
    left.setSpacing(6)
    right = QVBoxLayout()
    right.setSpacing(6)
    for index, widget in enumerate(widgets):
        (left if index % 2 == 0 else right).addWidget(widget)
    left.addStretch(1)
    right.addStretch(1)
    grid.addLayout(left)
    grid.addLayout(right)
    return host


def tag_row(values: tuple[str, ...], parent: QWidget) -> QWidget:
    """一排小胶囊标签。"""
    host = QWidget(parent)
    row = QHBoxLayout(host)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    for value in values:
        label = QLabel(value, host)
        label.setStyleSheet(
            'QLabel { background: #eef0f3; color: #3a3f46; border-radius: 4px; '
            'padding: 2px 8px; font-size: 12px; }',
        )
        row.addWidget(label)
    row.addStretch(1)
    return host
