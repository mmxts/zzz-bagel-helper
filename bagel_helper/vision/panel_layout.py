"""搜查面板的格子坐标布局。

从原贝果插件移植：
- 结果格（右边搜索箱子里的物品）：5 列，1 或 2 排
- 安全箱：左下 5 格，y=898
- 背包：左侧 5 列 × 4 排，第一排相对背包标题下移 77，行距 120

坐标系是 1920x1080 的整屏。原版结果格是从画面里找 92x109 的外框再校准，
这里先用固定坐标，实测偏差超过几个像素再加定位。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from one_dragon.base.geometry.point import Point

if TYPE_CHECKING:
    from cv2.typing import MatLike


# ---------- 结果格 ----------

RESULT_XS: tuple[int, ...] = (1353, 1453, 1554, 1655, 1756)
RESULT_YS_ONE_ROW: tuple[int, ...] = (256,)
RESULT_YS_TWO_ROWS: tuple[int, ...] = (256, 377)


def result_centers(rows: int) -> tuple[Point, ...]:
    """结果格的格子中心；rows 为 1 或 2。"""
    ys = RESULT_YS_TWO_ROWS if rows == 2 else RESULT_YS_ONE_ROW
    return tuple(Point(x, y) for y in ys for x in RESULT_XS)


# ---------- 安全箱 ----------

SAFE_XS: tuple[int, ...] = (259, 360, 461, 562, 663)
SAFE_Y: int = 898
SAFE_SLOT_CENTERS: tuple[Point, ...] = tuple(Point(x, SAFE_Y) for x in SAFE_XS)


# ---------- 背包 ----------

BACKPACK_XS: tuple[int, ...] = (259, 360, 461, 562, 662)
BACKPACK_ROW_STEP: int = 120
BACKPACK_FIRST_OFFSET: int = 77


def backpack_centers(header_y: int, rows: int = 4) -> tuple[Point, ...]:
    """背包格心；header_y 是「背包 (n/20)」标题那一行的 y。"""
    return tuple(
        Point(x, header_y + BACKPACK_FIRST_OFFSET + BACKPACK_ROW_STEP * row)
        for row in range(rows)
        for x in BACKPACK_XS
    )


# ---------- 排数判断 ----------

def rows_from_pickup_button(screen: MatLike) -> int:
    """按「全部拾取」按钮位置判断结果格有几排。

    单排容器（公文包这类）按钮在 y≈343，双排（电子保险箱这类）在 y≈501。
    """
    import cv2
    import numpy as np

    # 在按钮所在的整条竖带上找亮像素，按纵向位置判断排数：
    # 单排容器按钮偏上（y≈330~420），双排偏下（y≈480~560）。
    crop = screen[300:580, 1600:1820]
    if crop is None or crop.size == 0:
        return 2
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    mask = gray > 150
    ys = np.flatnonzero(mask.sum(axis=1) > 10)
    if len(ys) == 0:
        return 2
    center_y = 300 + int((ys[0] + ys[-1]) // 2)
    return 1 if center_y < 450 else 2

# ---------- 动态定位（原版逻辑） ----------

def locate_result_centers(screen: MatLike, rows: int = 2) -> tuple[Point, ...] | None:
    """在面板范围内按格子外框确认格心。

    原版做法：找 92x109 左右的外框，按 5 列 1~2 排聚类，取同一纵向偏移。
    固定坐标在实机上会差十几像素，角标窗口盖不住，识别就会全掉成「其他」。
    """
    import cv2
    import numpy as np

    from one_dragon.base.geometry.point import Point

    ys = RESULT_YS_TWO_ROWS if rows == 2 else RESULT_YS_ONE_ROW
    if screen is None or screen.shape != (1080, 1920, 3):
        return None
    gray = cv2.cvtColor(screen[170:445, 1290:1820], cv2.COLOR_RGB2GRAY)
    contours, _ = cv2.findContours(
        cv2.Canny(gray, 40, 100), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    candidates: list[tuple[int, int, float, int]] = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if not (88 <= width <= 98 and 105 <= height <= 115):
            continue
        cx = 1290 + x + (width - 1) / 2
        cy = 170 + y + (height - 1) / 2
        column = min(range(5), key=lambda index: abs(cx - RESULT_XS[index]))
        row = min(range(len(ys)), key=lambda index: abs(cy - ys[index]))
        offset = cy - ys[row]
        if abs(cx - RESULT_XS[column]) <= 4 and -16 <= offset <= 4:
            candidates.append((row, column, offset, abs(width - 92) + abs(height - 109)))
    best: dict[tuple[int, int], tuple[float, int]] = {}
    best_rank: tuple[int, int] = (0, 0)
    for offset in range(-16, 5):
        group: dict[tuple[int, int], tuple[float, int]] = {}
        for row, column, observed, error in candidates:
            if abs(observed - offset) > 1.5:
                continue
            key = (row, column)
            if key not in group or error < group[key][1]:
                group[key] = (observed, error)
        if any(sum(key[0] == row for key in group) < 3 for row in range(len(ys))):
            continue
        rank = (len(group), -sum(value[1] for value in group.values()))
        if rank > best_rank:
            best, best_rank = group, rank
    if not best:
        return None
    observed = float(np.median([value[0] for value in best.values()]))
    # 压缩、抗锯齿或高亮会使轮廓跳动一像素；只接受已量测的两种排布。
    shift = min((-11, 0), key=lambda value: abs(value - observed))
    if abs(shift - observed) > 2:
        return None
    return tuple(Point(x, y + shift) for y in ys for x in RESULT_XS)


def smart_result_centers(screen: MatLike, rows: int) -> tuple[Point, ...]:
    """优先用动态定位；定位不到时回退固定坐标。"""
    located = locate_result_centers(screen, rows)
    if located is not None:
        return located
    return result_centers(rows)

# ---------- 背包动态定位 ----------

def locate_backpack_centers(screen: MatLike) -> tuple[Point, ...] | None:
    """从背包面板里找格子外框，返回格心。

    背包可以滚动，格子位置会变。这里跟结果格一样按 92x109 的外框找，
    不依赖固定坐标。找不到返回 None，由调用方回退。
    """
    import cv2

    from one_dragon.base.geometry.point import Point

    if screen is None or screen.shape != (1080, 1920, 3):
        return None
    # 背包面板大致范围：左侧大面板
    x0, y0 = 180, 40
    gray = cv2.cvtColor(screen[y0:760, x0:760], cv2.COLOR_RGB2GRAY)
    contours, _ = cv2.findContours(
        cv2.Canny(gray, 40, 100), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cells: list[tuple[float, float]] = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if not (86 <= width <= 100 and 103 <= height <= 117):
            continue
        cx = x0 + x + (width - 1) / 2
        cy = y0 + y + (height - 1) / 2
        cells.append((cx, cy))
    if len(cells) < 5:
        return None
    # 去重：内外两层轮廓会在同一格检出两次，5 像素内算同一个
    dedup: list[tuple[float, float]] = []
    for cx, cy in cells:
        if all(abs(cx - dx) > 5 or abs(cy - dy) > 5 for dx, dy in dedup):
            dedup.append((cx, cy))
    if len(dedup) < 5:
        return None
    # 按行（每 100 像素一行）再按列排
    dedup.sort(key=lambda c: (round(c[1] / 100), c[0]))
    return tuple(Point(int(cx), int(cy)) for cx, cy in dedup)
