"""物品识别：品质颜色、类型角标、格子占用。

从原贝果插件的 vision/item_vision.py 移植。品质读格子左右两侧的底色色带
（红=Z、金=S、紫=A、蓝=B、绿=C），类型读左上角图标，两者都不用点开物品。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np

if TYPE_CHECKING:
    from cv2.typing import MatLike

    from one_dragon.base.geometry.point import Point


# ---------- 物品类型（与原版一致） ----------

ITEM_TYPE_OTHER: str = '其他'
ITEM_TYPE_CURRENCY: str = '金币'
ITEM_TYPE_BLUEPRINT: str = '蓝图'
ITEM_TYPE_MATERIAL: str = '材料'
ITEM_TYPE_TACTIC: str = '战术道具'
ITEM_TYPE_SPECIAL_REWARD: str = '特殊奖励'
ITEM_TYPE_VALUABLE: str = '贵重物品'
ITEM_TYPE_EQUIP: str = '装备'
ITEM_TYPE_KEYCARD: str = '门禁卡'
ITEM_TYPE_PRISM: str = '战术棱镜'

# 品质排序：未对上的为未知，最低
QUALITY_RANK: dict[str, int] = {'Z': 5, 'S': 4, 'A': 3, 'B': 2, 'C': 1, '?': 0}
QUALITY_UNKNOWN: str = '?'

# ---------- 品质：读左右底色 ----------

_QUALITY_S_MIN: float = 40.0
_QUALITY_V_MIN: float = 40.0
# 两条色带：相对格心，6 像素宽、48 高，避开中央图案和左上角标
_QUALITY_REGIONS: tuple[tuple[int, int, int, int], ...] = (
    (-36, -28, -30, 20),
    (30, -28, 36, 20),
)


def identify_quality(screen: MatLike, center: Point) -> str:
    """用左右底色色带的 HSV 中位数判断 Z/S/A/B/C；对不上为未知。"""
    regions: list[MatLike] = []
    for left, top, right, bottom in _QUALITY_REGIONS:
        x1, y1 = int(center.x) + left, int(center.y) + top
        x2, y2 = int(center.x) + right, int(center.y) + bottom
        if x1 < 0 or y1 < 0 or x2 > screen.shape[1] or y2 > screen.shape[0]:
            return QUALITY_UNKNOWN
        regions.append(screen[y1:y2, x1:x2])
    hsv = cv2.cvtColor(np.concatenate(regions, axis=1), cv2.COLOR_RGB2HSV)
    hue, sat, value = (float(v) for v in np.median(hsv.reshape(-1, 3), axis=0))
    if sat < _QUALITY_S_MIN or value < _QUALITY_V_MIN:
        return QUALITY_UNKNOWN
    if hue <= 12 or hue >= 165:
        return 'Z'
    if 16 <= hue <= 42:
        return 'S'
    if 120 <= hue <= 160:
        return 'A'
    if 90 <= hue <= 119:
        return 'B'
    if 50 <= hue <= 85:
        return 'C'
    return QUALITY_UNKNOWN


# ---------- 类型：左上角标模板 ----------

# 原版实测：40x36 搜索窗完整覆盖 24x24 / 24x26 模板并保留边缘余量。
# 宽度比高度多 4：第 1 列格心 x=1353，金币圆形角标右缘在 x≈1335。
_BADGE_LEFT: int = 56
_BADGE_TOP: int = 64
_BADGE_SEARCH_W: int = 40
_BADGE_SEARCH_H: int = 36
_BADGE_MATCH_MIN: float = 0.75

_BADGE_FILES: tuple[tuple[str, str], ...] = (
    (ITEM_TYPE_BLUEPRINT, 'blueprint'),
    (ITEM_TYPE_CURRENCY, 'currency'),
    (ITEM_TYPE_TACTIC, 'tactic'),
    (ITEM_TYPE_PRISM, 'prism_bell'),
    (ITEM_TYPE_PRISM, 'prism_char'),
    (ITEM_TYPE_EQUIP, 'equip'),
    (ITEM_TYPE_EQUIP, 'backpack'),
    (ITEM_TYPE_VALUABLE, 'valuable'),
    (ITEM_TYPE_SPECIAL_REWARD, 'valuable_reward'),
    (ITEM_TYPE_KEYCARD, 'keycard'),
    (ITEM_TYPE_MATERIAL, 'other'),
    (ITEM_TYPE_MATERIAL, 'material'),
)


def _badge_dir() -> Path:
    """角标模板目录（插件内自带）。"""
    return Path(__file__).resolve().parent.parent / 'assets' / 'badges'


@lru_cache(maxsize=1)
def _badge_templates() -> tuple[tuple[str, MatLike], ...]:
    """加载角标模板；缺文件的类型跳过。

    用框架的 cv2_utils.read_image：保留 Alpha 通道、兼容中文路径、返回 RGB，
    和截图同一个颜色空间。用 cv2.imread 会丢 Alpha 且得到 BGR，匹配分数会掉一半。
    """
    from one_dragon.utils import cv2_utils

    loaded: list[tuple[str, MatLike]] = []
    directory = _badge_dir()
    for item_type, stem in _BADGE_FILES:
        path = directory / f'{stem}.png'
        if not path.exists():
            continue
        image = cv2_utils.read_image(str(path))
        if image is None:
            continue
        loaded.append((item_type, image))
    return tuple(loaded)


def _badge_search_crop(screen: MatLike, center: Point) -> MatLike | None:
    """裁出格心左上的角标搜索窗。"""
    x1 = int(center.x) - _BADGE_LEFT
    y1 = int(center.y) - _BADGE_TOP
    x2 = x1 + _BADGE_SEARCH_W
    y2 = y1 + _BADGE_SEARCH_H
    if x1 < 0 or y1 < 0 or x2 > screen.shape[1] or y2 > screen.shape[0]:
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(screen.shape[1], x2)
        y2 = min(screen.shape[0], y2)
    if x2 <= x1 or y2 <= y1:
        return None
    return screen[y1:y2, x1:x2]


def identify_type(screen: MatLike, center: Point) -> str:
    """在格心左上搜索角标模板；低于阈值视为其他。"""
    crop = _badge_search_crop(screen, center)
    if crop is None:
        return ITEM_TYPE_OTHER
    best_type = ITEM_TYPE_OTHER
    best_score = -1.0
    for item_type, template in _badge_templates():
        if crop.shape[0] < template.shape[0] or crop.shape[1] < template.shape[1]:
            continue
        score = float(cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED).max())
        if score > best_score:
            best_score = score
            best_type = item_type
    if best_score < _BADGE_MATCH_MIN:
        return ITEM_TYPE_OTHER
    return best_type


# ---------- 格子占用 ----------

_SLOT_HALF: int = 30
_OCCUPIED_STD_MIN: float = 12.0


def slot_crop(screen: MatLike, center: Point, half: int = _SLOT_HALF) -> MatLike | None:
    """裁出格心附近的方形区域；越界返回 None。"""
    x1 = int(center.x) - half
    y1 = int(center.y) - half
    x2 = int(center.x) + half
    y2 = int(center.y) + half
    if x1 < 0 or y1 < 0 or x2 > screen.shape[1] or y2 > screen.shape[0]:
        return None
    return screen[y1:y2, x1:x2]


def slot_occupied(screen: MatLike, center: Point, half: int = _SLOT_HALF) -> bool:
    """用局部灰度方差判断格子是否有图标；空格接近纯色低方差。"""
    crop = slot_crop(screen, center, half)
    if crop is None:
        return False
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY) if crop.ndim == 3 else crop
    return float(np.std(gray)) >= _OCCUPIED_STD_MIN
