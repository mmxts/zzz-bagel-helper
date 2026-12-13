"""贝果助手增强版：容器类型与识别常量。"""

from __future__ import annotations

# 容器类型：(内部标识, 显示名, 默认是否开启)
# 默认开启的六种是高价值容器；其余留给用户自己勾。
CONTAINER_TYPES: tuple[tuple[str, str, bool], ...] = (
    ('electronic_safe', '电子保险箱', True),
    ('mechanical_safe', '机械保险箱', True),
    ('data_chassis', '数据机箱', True),
    ('weapon_box', '武备箱', True),
    ('save_cabinet', '存盘机柜', True),
    ('echo_container', '残响容器', True),
    ('engineering_computer', '工程电脑', False),
    ('cardboard_box', '纸箱', False),
    ('crate', '板条箱', False),
    ('trash_can', '垃圾桶', False),
    ('medical_station', '医疗站', False),
    ('suitcase', '行李箱', False),
    ('handbag', '提包', False),
    ('cabinet', '单斗柜', False),
    ('briefcase', '公文包', False),
    ('toolbox', '工具箱', False),
    ('file_cabinet', '文件柜', False),
    ('locker', '储物柜', False),
)

CONTAINER_LABEL: dict[str, str] = {key: label for key, label, _ in CONTAINER_TYPES}
CONTAINER_DEFAULT: dict[str, bool] = {key: default for key, _, default in CONTAINER_TYPES}


def enabled_containers(config_values: dict[str, bool] | None = None) -> dict[str, str]:
    """当前要自动开的容器：内部标识 -> 显示名。没配置时用默认值。"""
    values = config_values or CONTAINER_DEFAULT
    return {
        key: label
        for key, label, default in CONTAINER_TYPES
        if values.get(key, default)
    }


# 交互提示区域（1920x1080 整屏坐标）：屏幕右侧那条胶囊列表
PROMPT_AREA = (1285, 440, 1660, 740)

# 提示列表的行距（原插件实测值）
PROMPT_ROW_STEP: float = 78.5

# 提示文字 OCR 的横向范围（相对整屏）
PROMPT_TEXT_X1: int = 1400
PROMPT_TEXT_X2: int = 1575

# 提示行心的允许范围
PROMPT_Y_MIN: int = 460
PROMPT_Y_MAX: int = 730

# 点按 F 的时长（秒），原插件实测 0.05 秒能被识别
INTERACT_TAP_SECONDS: float = 0.05

# 监控循环间隔（秒）
WATCH_INTERVAL: float = 0.35

# 开箱后等面板出现的超时（秒）
PANEL_WAIT_SECONDS: float = 4.0

# 开箱后的冷却，避免对着同一个箱子反复按 F
INTERACT_COOLDOWN: float = 2.5

# 物品七大类别：(内部标识, 显示名)
ITEM_TYPES: tuple[tuple[str, str], ...] = (
    ('valuable', '贵重物品'),
    ('prism', '战术棱镜'),
    ('equip', '装备'),
    ('tactic', '战术道具'),
    ('keycard', '门禁卡'),
    ('material', '材料'),
    ('blueprint', '蓝图'),
)

QUALITY_ORDER: tuple[str, ...] = ('C', 'B', 'A', 'S', 'Z')

# 默认的拾取品质（慢哥 2026-12-13 定的规则）
# 贵重物品全拿、门禁卡全拿、蓝图全拿；棱镜和装备不捡；
# 战术道具只捡 S/Z（A 级只捡骸影·黄金邦布，靠白名单）；
# 材料只捡 S/Z（A 级只捡猎犬獠牙、赭石碎片，靠白名单）。
DEFAULT_PICK_QUALITIES: dict[str, tuple[str, ...]] = {
    'valuable': ('C', 'B', 'A', 'S', 'Z'),
    'prism': (),
    'equip': (),
    'tactic': ('S', 'Z'),
    'keycard': ('C', 'B', 'A', 'S', 'Z'),
    'material': ('S', 'Z'),
    'blueprint': ('C', 'B', 'A', 'S', 'Z'),
}

# 白名单默认值：慢哥说的三种特定物品
DEFAULT_WHITELIST: tuple[str, ...] = ('骸影·黄金邦布', '猎犬獠牙', '赭石碎片')
''
