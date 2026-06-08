"""メインウィンドウ。3 カラム（映像 / 断面グラフ / 操作パネル）を組み立てる。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QWidget,
)

from camera import (
    DEFAULT_BACKEND,
    CameraWorker,
    gstreamer_csi_pipeline,
    list_cameras,
)
from profiles import horizontal_profile, vertical_profile
from saver import save_capture
from ui.control_panel import ControlPanel
from ui.image_panel import ImagePanel
from ui.profile_panel import ProfilePanel

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"


class MainWindow(QMainWindow):
    def __init__(self, index: int = 0, backend: int = DEFAULT_BACKEND) -> None:
        super().__init__()
        self.setWindowTitle("輝度断面測定 - USB カメラ")
        self.resize(1280, 720)

        self._frame: np.ndarray | None = None
        self._x = 320
        self._y = 240
        self._half_width = 0
        self._backend = backend
        self._props_applied = False  # カメラプロパティの初回適用フラグ
        self._lines_initialized = False  # 線位置の初期同期フラグ

        # --- パネル ---
        self.image_panel = ImagePanel()
        self.profile_panel = ProfilePanel()
        self.control_panel = ControlPanel()

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(self.image_panel, stretch=3)
        layout.addWidget(self.profile_panel, stretch=2)
        layout.addWidget(self.control_panel, stretch=0)
        self.setCentralWidget(central)

        # --- 配線 ---
        self.image_panel.lines_moved.connect(self._on_lines_moved_from_image)
        self.control_panel.line_pos_changed.connect(self._on_lines_moved_from_control)
        self.control_panel.width_changed.connect(self._on_width_changed)
        self.control_panel.property_change.connect(self._on_property_change)
        self.control_panel.source_changed.connect(self._on_source_changed)
        self.control_panel.refresh_cameras_requested.connect(self._refresh_cameras)
        self.control_panel.save_requested.connect(self._on_save)
        self.control_panel.exit_requested.connect(self.close)

        # --- カメラ列挙・起動 ---
        self.worker: CameraWorker | None = None
        available = list_cameras(backend)
        start_index = index if index in available else (available[0] if available else index)
        self.control_panel.set_available_cameras(available, select=start_index)
        if available:
            self._start_worker(start_index, backend)
        else:
            QMessageBox.warning(
                self, "カメラなし",
                "利用可能なカメラが見つかりません。接続を確認し『カメラ更新』を押してください。",
            )

    # --- カメラスレッド管理 ---

    def _start_worker(
        self, index: int, backend: int, pipeline: str | None = None
    ) -> None:
        self._backend = backend
        self._props_applied = False
        self._lines_initialized = False
        self.worker = CameraWorker(index, backend, pipeline=pipeline)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.opened.connect(self._on_opened)
        self.worker.props_updated.connect(self._on_props_updated)
        self.worker.caps_detected.connect(self.control_panel.apply_capabilities)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _stop_worker(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker = None

    def _on_source_changed(self, desc: dict) -> None:
        """入力ソース（USB / CSI）の変更要求を処理する。"""
        self._stop_worker()
        if desc.get("type") == "csi":
            pipeline = gstreamer_csi_pipeline(sensor_id=int(desc.get("sensor_id", 0)))
            self._start_worker(0, self._backend, pipeline=pipeline)
        else:
            self._start_worker(int(desc["index"]), int(desc["backend"]))

    def _refresh_cameras(self) -> None:
        """利用可能カメラを再列挙してドロップダウンを更新する。"""
        self._stop_worker()
        available = list_cameras(self._backend)
        select = available[0] if available else None
        self.control_panel.set_available_cameras(available, select=select)
        if available:
            self._start_worker(select, self._backend)
        else:
            QMessageBox.warning(
                self, "カメラなし", "利用可能なカメラが見つかりませんでした。"
            )

    def _on_props_updated(self, props: dict) -> None:
        # カメラ読み取り値の初回のみ UI に反映（以降は UI 側が状態を保持）。
        # 一部機種は readback が不安定なため、繰り返し反映すると操作と競合する。
        if self._props_applied:
            return
        self._props_applied = True
        self.control_panel.apply_camera_props(props)

    # --- スロット ---

    def _on_opened(self, info: dict) -> None:
        w, h = int(info["width"]), int(info["height"])
        self.control_panel.set_status(w, h, info.get("fps", 0.0))
        self.control_panel.set_line_limits(max(0, w - 1), max(0, h - 1))
        if not self._lines_initialized and w > 0 and h > 0:
            self._lines_initialized = True
            # 画像・操作パネル・内部状態を中央位置で一括同期する
            self.image_panel.set_line_positions(w // 2, h // 2)

    def _on_frame(self, rgb: np.ndarray) -> None:
        self._frame = rgb
        self.image_panel.set_image(rgb)
        self._update_profiles()

    def _on_error(self, msg: str) -> None:
        QMessageBox.warning(self, "カメラエラー", msg)

    def _on_lines_moved_from_image(self, x: int, y: int) -> None:
        self._x, self._y = x, y
        self.control_panel.set_line_pos(x, y)
        self._update_profiles()

    def _on_lines_moved_from_control(self, x: int, y: int) -> None:
        self._x, self._y = x, y
        self.image_panel.set_line_positions(x, y)
        self._update_profiles()

    def _on_width_changed(self, half_width: int) -> None:
        self._half_width = half_width
        self._update_profiles()

    def _on_property_change(self, prop_id: int, value: float) -> None:
        if self.worker is not None:
            self.worker.set_property(prop_id, value)

    def _update_profiles(self) -> None:
        if self._frame is None:
            return
        v = vertical_profile(self._frame, self._x, self._half_width)
        h = horizontal_profile(self._frame, self._y, self._half_width)
        self.profile_panel.update_vertical(v)
        self.profile_panel.update_horizontal(h)

    def _on_save(self) -> None:
        if self._frame is None:
            QMessageBox.information(self, "保存", "まだフレームがありません。")
            return
        v = vertical_profile(self._frame, self._x, self._half_width)
        h = horizontal_profile(self._frame, self._y, self._half_width)
        settings = self.control_panel.current_settings()
        try:
            paths = save_capture(
                OUTPUT_DIR, self._frame, v, h, settings,
                line_x=self._x, line_y=self._y,
            )
        except Exception as exc:  # noqa: BLE001 - ユーザーに理由を見せる
            QMessageBox.critical(self, "保存エラー", str(exc))
            return
        QMessageBox.information(
            self,
            "保存しました",
            "\n".join(f"{k}: {Path(p).name}" for k, p in paths.items()),
        )

    # --- 終了処理 ---

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt のオーバーライド
        self._stop_worker()
        event.accept()
