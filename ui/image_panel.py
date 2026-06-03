"""カメラ映像表示パネル。

ImageItem に RGB フレームを表示し、縦線（縦断面位置）と横線（横断面位置）を
ドラッグ可能な InfiniteLine としてオーバーレイする。線位置はマウスでも
プログラムからも変更でき、変更時に lines_moved シグナルを emit する。
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget


class ImagePanel(QWidget):
    # (x, y) ピクセル座標を emit
    lines_moved = Signal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self._w = 640
        self._h = 480
        self._updating = False  # プログラムからの更新中フラグ（再帰防止）

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.glw = pg.GraphicsLayoutWidget()
        layout.addWidget(self.glw)

        self.view = self.glw.addViewBox(lockAspect=True, invertY=True)
        self.view.setMouseEnabled(x=False, y=False)  # 誤操作でのパン/ズーム抑制

        self.image_item = pg.ImageItem(axisOrder="row-major")
        self.view.addItem(self.image_item)

        pen_v = pg.mkPen((0, 200, 255), width=1)
        pen_h = pg.mkPen((255, 200, 0), width=1)
        self.v_line = pg.InfiniteLine(angle=90, movable=True, pen=pen_v)
        self.h_line = pg.InfiniteLine(angle=0, movable=True, pen=pen_h)
        self.view.addItem(self.v_line)
        self.view.addItem(self.h_line)

        self.v_line.setPos(self._w // 2)
        self.h_line.setPos(self._h // 2)
        self.v_line.sigPositionChanged.connect(self._on_line_drag)
        self.h_line.sigPositionChanged.connect(self._on_line_drag)

    # --- フレーム更新 ---

    def set_image(self, rgb: np.ndarray) -> None:
        h, w = rgb.shape[:2]
        if (w, h) != (self._w, self._h):
            self._w, self._h = w, h
            self._update_bounds()
        self.image_item.setImage(rgb, autoLevels=False, levels=(0, 255))

    def _update_bounds(self) -> None:
        self.v_line.setBounds((0, self._w - 1))
        self.h_line.setBounds((0, self._h - 1))
        self.view.setRange(
            xRange=(0, self._w), yRange=(0, self._h), padding=0
        )

    # --- 線位置 ---

    def line_positions(self) -> tuple[int, int]:
        x = int(round(self.v_line.value()))
        y = int(round(self.h_line.value()))
        x = max(0, min(self._w - 1, x))
        y = max(0, min(self._h - 1, y))
        return x, y

    def set_line_positions(self, x: int, y: int) -> None:
        self._updating = True
        self.v_line.setPos(int(x))
        self.h_line.setPos(int(y))
        self._updating = False
        self.lines_moved.emit(*self.line_positions())

    def _on_line_drag(self) -> None:
        if self._updating:
            return
        self.lines_moved.emit(*self.line_positions())
