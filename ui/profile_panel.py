"""断面プロファイル表示パネル。

上に縦断面、下に横断面の輝度プロファイル（R, G, B の 3 本）を表示する。
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QVBoxLayout, QWidget


class _ProfilePlot(pg.PlotWidget):
    """R, G, B の 3 本線を持つプロファイルプロット。"""

    def __init__(self, title: str, x_label: str) -> None:
        super().__init__()
        self.setTitle(title)
        self.setLabel("left", "輝度")
        self.setLabel("bottom", x_label)
        self.setYRange(0, 255)
        self.showGrid(x=True, y=True, alpha=0.3)
        self.addLegend(offset=(-10, 10))

        self.curve_r = self.plot(pen=pg.mkPen((255, 60, 60), width=1), name="R")
        self.curve_g = self.plot(pen=pg.mkPen((60, 200, 60), width=1), name="G")
        self.curve_b = self.plot(pen=pg.mkPen((80, 120, 255), width=1), name="B")

    def update_profile(self, profile: np.ndarray) -> None:
        """profile: (N, 3) = [R, G, B]。"""
        x = np.arange(profile.shape[0])
        self.curve_r.setData(x, profile[:, 0])
        self.curve_g.setData(x, profile[:, 1])
        self.curve_b.setData(x, profile[:, 2])


class ProfilePanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.vertical_plot = _ProfilePlot("縦断面 (縦線上)", "y 位置 [px]")
        self.horizontal_plot = _ProfilePlot("横断面 (横線上)", "x 位置 [px]")
        layout.addWidget(self.vertical_plot)
        layout.addWidget(self.horizontal_plot)

    def update_vertical(self, profile: np.ndarray) -> None:
        self.vertical_plot.update_profile(profile)

    def update_horizontal(self, profile: np.ndarray) -> None:
        self.horizontal_plot.update_profile(profile)
