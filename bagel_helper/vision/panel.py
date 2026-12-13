"""搜查面板状态：面板是否打开、「全部拾取」是否变灰（箱子搜空）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from one_dragon.base.geometry.rectangle import Rect

if TYPE_CHECKING:
    from cv2.typing import MatLike
    from zzz_od.context.zzz_context import ZContext


# 「全部拾取」按钮区域（1920x1080）
PICKUP_ALL_AREA = (1600, 430, 1820, 580)
# 按钮变灰时，区内亮像素（RGB 均值 >150）占比低于这个值
PICKUP_ALL_DISABLED_RATIO: float = 0.025


def panel_open(ctx: ZContext, screen: MatLike) -> bool:
    """搜查面板是否打开：按钮区域能读到「全部拾取」。"""
    x1, y1, x2, y2 = PICKUP_ALL_AREA
    hits = ctx.ocr_service.get_ocr_result_list(
        image=screen, rect=Rect(x1, y1, x2, y2),
    )
    return any('全部拾取' in (hit.data or '') for hit in (hits or []))


def pickup_all_disabled(screen: MatLike) -> bool:
    """「全部拾取」是否变灰。

    实测（2026-12-14 截图对比）：
    - 搜空变灰：区内亮像素（>150）占比约 0.0075
    - 还有物品：约 0.045，差六倍
    阈值取 0.025 落在中间。
    """
    x1, y1, x2, y2 = PICKUP_ALL_AREA
    crop = screen[y1:y2, x1:x2]
    if crop is None or crop.size == 0:
        return False
    gray = crop.mean(axis=2)
    ratio = float((gray > 150).mean())
    return ratio < PICKUP_ALL_DISABLED_RATIO
