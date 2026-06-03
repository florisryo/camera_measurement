"""断面プロファイル抽出。

frame は RGB の (H, W, 3) 配列。輝度値は float で返す（平均化のため）。
half_width は線の片側の平均化幅（ピクセル）。0 なら 1 ピクセル幅。
"""

from __future__ import annotations

import numpy as np


def vertical_profile(frame: np.ndarray, x: int, half_width: int = 0) -> np.ndarray:
    """縦線（x 固定）に沿った縦断面。戻り値 (H, 3) = 各行の [R, G, B]。"""
    h, w = frame.shape[:2]
    x = int(np.clip(x, 0, w - 1))
    x0 = max(0, x - half_width)
    x1 = min(w, x + half_width + 1)
    band = frame[:, x0:x1, :].astype(np.float64)  # (H, band_w, 3)
    return band.mean(axis=1)


def horizontal_profile(frame: np.ndarray, y: int, half_width: int = 0) -> np.ndarray:
    """横線（y 固定）に沿った横断面。戻り値 (W, 3) = 各列の [R, G, B]。"""
    h, w = frame.shape[:2]
    y = int(np.clip(y, 0, h - 1))
    y0 = max(0, y - half_width)
    y1 = min(h, y + half_width + 1)
    band = frame[y0:y1, :, :].astype(np.float64)  # (band_h, W, 3)
    return band.mean(axis=0)
