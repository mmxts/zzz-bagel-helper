"""电子保险箱解锁：识别扩张光圈，判断什么时候点按。

从原贝果插件移植。圆盘中心固定在屏幕 (960, 543)，光圈是红色或黄色的亮圆环，
从中心往外扩；点按窗口取半径 185~220（约等于彩色光圈的命中位置）。
"""

from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from cv2.typing import MatLike


@lru_cache(maxsize=1)
def _ring_sample_maps() -> tuple[np.ndarray, np.ndarray]:
    """沿 1080p 解锁圆盘的同心圆采样，复用坐标减少逐帧计算。"""
    angles = np.arange(360) * np.pi / 180
    radii = np.arange(15, 236)[:, None]
    return (
        (960 + radii * np.cos(angles)).astype(np.float32),
        (543 + radii * np.sin(angles)).astype(np.float32),
    )


def unlock_ring(screen: MatLike) -> tuple[str, float] | None:
    """返回扩张光圈颜色和外缘半径；零散背景颜色不足以组成圆周。"""
    map_x, map_y = _ring_sample_maps()
    sampled = cv2.remap(screen, map_x, map_y, cv2.INTER_LINEAR)
    hue, saturation, value = cv2.split(cv2.cvtColor(sampled, cv2.COLOR_RGB2HSV))
    bright = (saturation >= 95) & (value >= 140)
    candidates: list[tuple[float, str, float]] = []
    for name, color in (
        ('红', (hue <= 10) | (hue >= 165)),
        ('黄', (hue >= 10) & (hue <= 40)),
    ):
        coverage = (bright & color).mean(axis=1)
        valid = np.flatnonzero(coverage > 0.4)
        if len(valid):
            candidates.append((float(coverage.max()), name, float(valid[-1] + 15)))
    if not candidates:
        return None
    _, name, radius = max(candidates)
    return name, radius


# 命中窗口：光圈半径落在这一段时点按
HIT_RADIUS_MIN: float = 185.0
HIT_RADIUS_MAX: float = 220.0
# 小半径等于新一圈刚出现，需要重新上膛
REARM_RADIUS: float = 120.0
