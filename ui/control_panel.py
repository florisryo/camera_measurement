"""操作パネル。

線位置の数値入力、断面平均化幅、カメラ選択、露出 / WB / ゲインの手動制御、
保存・終了ボタンを提供する。値変更はシグナルで MainWindow に通知する。
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from camera import (
    BACKENDS,
    CONTROL_PROPS,
    CSI_AVAILABLE,
    DEFAULT_BACKEND_NAME,
    EXPOSURE_AUTO_OFF,
    EXPOSURE_AUTO_ON,
    EXPOSURE_RANGE,
    EXPOSURE_STEP,
    format_exposure_time,
)


class ControlPanel(QWidget):
    line_pos_changed = Signal(int, int)       # (x, y)
    width_changed = Signal(int)               # half width
    property_change = Signal(int, float)      # (prop_id, value)
    source_changed = Signal(dict)             # 入力ソース変更 {type, index/sensor_id, backend}
    refresh_cameras_requested = Signal()      # 利用可能カメラの再列挙
    save_requested = Signal()
    exit_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._updating = False
        self.setMaximumWidth(320)

        root = QVBoxLayout(self)

        # --- 状態表示 ---
        self.status_label = QLabel("解像度: -    FPS: -")
        root.addWidget(self.status_label)

        # --- カメラ選択 ---
        cam_box = QGroupBox("カメラ")
        cam_form = QFormLayout(cam_box)
        # 入力ソース種別。CSI(nvarguscamerasrc) は Jetson(Linux) のみ。
        self.source_combo = QComboBox()
        self.source_combo.addItem("USB (V4L2/UVC)", "usb")
        if CSI_AVAILABLE:
            self.source_combo.addItem("CSI (nvarguscamerasrc)", "csi")
        self.source_combo.currentIndexChanged.connect(self._on_source_type_changed)
        # 開けた（接続中の）index のみを列挙したドロップダウン（CSI 時は sensor-id）
        self.index_combo = QComboBox()
        self.index_combo.currentIndexChanged.connect(self._on_index_combo_changed)
        self.backend_combo = QComboBox()
        for name in BACKENDS:
            self.backend_combo.addItem(name, BACKENDS[name])
        self.backend_combo.setCurrentText(DEFAULT_BACKEND_NAME)
        self.backend_combo.currentIndexChanged.connect(self._on_index_combo_changed)
        self.refresh_btn = QPushButton("カメラ更新")
        self.refresh_btn.clicked.connect(self.refresh_cameras_requested.emit)
        if CSI_AVAILABLE:
            cam_form.addRow("入力ソース", self.source_combo)
        cam_form.addRow("デバイス", self.index_combo)
        cam_form.addRow("バックエンド", self.backend_combo)
        cam_form.addRow(self.refresh_btn)
        root.addWidget(cam_box)

        # --- 断面位置 ---
        sec_box = QGroupBox("断面位置")
        sec_form = QFormLayout(sec_box)
        self.x_spin = QSpinBox()
        self.x_spin.setRange(0, 9999)
        self.y_spin = QSpinBox()
        self.y_spin.setRange(0, 9999)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(0, 50)
        self.x_spin.valueChanged.connect(self._emit_line_pos)
        self.y_spin.valueChanged.connect(self._emit_line_pos)
        self.width_spin.valueChanged.connect(self.width_changed.emit)
        sec_form.addRow("縦線 x [px]", self.x_spin)
        sec_form.addRow("横線 y [px]", self.y_spin)
        sec_form.addRow("平均化幅 ±[px]", self.width_spin)
        root.addWidget(sec_box)

        # --- 露出・WB・ゲイン ---
        exp_box = QGroupBox("露出 / ホワイトバランス")
        exp_form = QFormLayout(exp_box)

        self.auto_exp_check = QCheckBox("自動露出")
        self.auto_exp_check.toggled.connect(self._on_auto_exposure)
        self.exposure_spin = QDoubleSpinBox()
        # 露出値の刻み・範囲は OS（DSHOW/V4L2）で意味が異なる。camera 側の定義に従う。
        self.exposure_spin.setDecimals(0)
        self.exposure_spin.setRange(*EXPOSURE_RANGE)
        self.exposure_spin.setSingleStep(EXPOSURE_STEP)
        self.exposure_spin.valueChanged.connect(self._on_exposure_changed)
        # 露光時間の併記ラベル
        self.exposure_time_label = QLabel("")
        self.exposure_time_label.setStyleSheet("color: gray;")

        self.auto_wb_check = QCheckBox("自動ホワイトバランス")
        self.auto_wb_check.toggled.connect(self._on_auto_wb)
        self.wb_spin = QDoubleSpinBox()
        self.wb_spin.setRange(2000, 10000)
        self.wb_spin.setSingleStep(100)
        self.wb_spin.valueChanged.connect(
            lambda v: self.property_change.emit(CONTROL_PROPS["wb_temperature"], v)
        )

        self.gain_spin = QDoubleSpinBox()
        self.gain_spin.setRange(0, 255)
        self.gain_spin.valueChanged.connect(
            lambda v: self.property_change.emit(CONTROL_PROPS["gain"], v)
        )

        exp_form.addRow(self.auto_exp_check)
        exp_form.addRow("露出値", self.exposure_spin)
        exp_form.addRow("露光時間", self.exposure_time_label)
        exp_form.addRow(self.auto_wb_check)
        exp_form.addRow("WB 色温度", self.wb_spin)
        exp_form.addRow("ゲイン", self.gain_spin)
        root.addWidget(exp_box)

        self._update_exposure_time_label()

        root.addStretch(1)

        # --- 保存・終了 ---
        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.clicked.connect(self.save_requested.emit)
        self.exit_btn = QPushButton("終了")
        self.exit_btn.clicked.connect(self.exit_requested.emit)
        btn_row.addWidget(self.save_btn)
        btn_row.addWidget(self.exit_btn)
        root.addLayout(btn_row)

    # --- 外部から状態を反映 ---

    def set_status(self, width: int, height: int, fps: float) -> None:
        self.status_label.setText(f"解像度: {width}x{height}    FPS: {fps:.1f}")

    def set_line_limits(self, max_x: int, max_y: int) -> None:
        self.x_spin.setMaximum(max_x)
        self.y_spin.setMaximum(max_y)

    def set_line_pos(self, x: int, y: int) -> None:
        """画像側のドラッグを spinbox に反映（シグナル再発火を抑制）。"""
        self._updating = True
        self.x_spin.setValue(x)
        self.y_spin.setValue(y)
        self._updating = False

    def apply_camera_props(self, props: dict[str, float]) -> None:
        """カメラから読んだプロパティ値を UI に反映。-1 は非対応として無効化。"""
        self._updating = True

        # 自動露出: OpenCV では 0.75=auto, 0.25=manual が一般的だが機種差あり。
        auto_exp = props.get("auto_exposure", -1.0)
        self.auto_exp_check.setChecked(auto_exp >= 0.5)

        # 露出は測定の核なので常に操作可能（自動露出ONの時のみ無効化される）。
        self._set_spin(self.exposure_spin, props.get("exposure", -1.0))

        auto_wb = props.get("auto_wb", -1.0)
        self.auto_wb_check.setEnabled(auto_wb != -1.0)
        self.auto_wb_check.setChecked(auto_wb >= 0.5)
        # 値の初期反映のみ。対応可否は apply_capabilities（実機プローブ）が決める。
        self._set_spin(self.wb_spin, props.get("wb_temperature", -1.0))
        self._set_spin(self.gain_spin, props.get("gain", -1.0))

        self._updating = False
        self._update_exposure_time_label()

    def apply_capabilities(self, caps: dict) -> None:
        """実機プローブ結果で、設定が効かないプロパティをグレーアウトする。"""
        if caps.get("csi"):
            # CSI/Argus は cv2 の CAP_PROP では制御不可。露出系を一括で無効化。
            note = "CSIカメラの露出/WBは nvarguscamerasrc のパイプライン設定で行う（実機で調整）"
            for w in (self.exposure_spin, self.wb_spin, self.gain_spin,
                      self.auto_exp_check, self.auto_wb_check):
                w.setEnabled(False)
                w.setToolTip(note)
            return
        self._set_supported(self.wb_spin, caps.get("wb_temperature", True))
        self._set_supported(self.gain_spin, caps.get("gain", True))
        if not caps.get("wb_temperature", True):
            self.wb_spin.setToolTip("このカメラでは色温度の手動設定に非対応（自動WBのON/OFFのみ有効）")

    def current_settings(self) -> dict:
        x, y = self.x_spin.value(), self.y_spin.value()
        return {
            "line_x": x,
            "line_y": y,
            "half_width": self.width_spin.value(),
            "source": self.source_combo.currentData(),
            "device_index": self.current_index(),
            "backend": self.backend_combo.currentText(),
            "auto_exposure": self.auto_exp_check.isChecked(),
            "exposure": self.exposure_spin.value(),
            "auto_wb": self.auto_wb_check.isChecked(),
            "wb_temperature": self.wb_spin.value(),
            "gain": self.gain_spin.value(),
        }

    # --- 内部 ---

    @staticmethod
    def _set_spin(spin: QDoubleSpinBox, value: float) -> None:
        if value != -1.0:
            spin.setValue(value)

    @staticmethod
    def _set_supported(spin: QDoubleSpinBox, supported: bool) -> None:
        spin.setEnabled(supported)
        spin.setToolTip("" if supported else "このカメラでは非対応")

    def _on_exposure_changed(self, value: float) -> None:
        self._update_exposure_time_label()
        if self._updating:
            return
        self.property_change.emit(CONTROL_PROPS["exposure"], value)

    def _update_exposure_time_label(self) -> None:
        self.exposure_time_label.setText(format_exposure_time(self.exposure_spin.value()))

    def _emit_line_pos(self) -> None:
        if self._updating:
            return
        self.line_pos_changed.emit(self.x_spin.value(), self.y_spin.value())

    def current_index(self) -> int:
        data = self.index_combo.currentData()
        return int(data) if data is not None else 0

    def current_source(self) -> dict:
        """現在の入力ソース記述子を返す（USB か CSI か）。"""
        if self.source_combo.currentData() == "csi":
            return {"type": "csi", "sensor_id": self.current_index()}
        return {
            "type": "usb",
            "index": self.current_index(),
            "backend": self.backend_combo.currentData(),
        }

    def set_available_cameras(self, indices: list[int], select: int | None = None) -> None:
        """利用可能な index でドロップダウンを更新する。"""
        self._updating = True
        self.index_combo.clear()
        for i in indices:
            self.index_combo.addItem(f"index {i}", i)
        if not indices:
            self.index_combo.addItem("（カメラなし）", None)
        elif select is not None and select in indices:
            self.index_combo.setCurrentIndex(indices.index(select))
        self._updating = False

    def _on_source_type_changed(self) -> None:
        """USB / CSI 切替時に UI を組み替えて再接続を要求する。"""
        is_csi = self.source_combo.currentData() == "csi"
        self._updating = True
        self.index_combo.clear()
        if is_csi:
            # CSI は sensor-id（0/1）を選ぶ。バックエンド/列挙は USB 用なので無効化。
            self.index_combo.addItem("CSI sensor 0", 0)
            self.index_combo.addItem("CSI sensor 1", 1)
        self.backend_combo.setEnabled(not is_csi)
        self.refresh_btn.setEnabled(not is_csi)
        self._updating = False
        if is_csi:
            self.source_changed.emit(self.current_source())
        else:
            # USB に戻したら MainWindow 側で再列挙してもらう
            self.refresh_cameras_requested.emit()

    def _on_index_combo_changed(self) -> None:
        if self._updating:
            return
        if self.index_combo.currentData() is not None:
            self.source_changed.emit(self.current_source())

    def _on_auto_exposure(self, checked: bool) -> None:
        self.exposure_spin.setEnabled(not checked)
        if self._updating:
            return
        # 自動露出 ON/OFF の値は OS で異なる（DSHOW: 0.75/0.25, V4L2: 3/1）
        self.property_change.emit(
            CONTROL_PROPS["auto_exposure"],
            EXPOSURE_AUTO_ON if checked else EXPOSURE_AUTO_OFF,
        )
        # 手動に切り替えた時は現在の露出値を即時反映させる
        if not checked:
            self.property_change.emit(
                CONTROL_PROPS["exposure"], self.exposure_spin.value()
            )

    def _on_auto_wb(self, checked: bool) -> None:
        if self._updating:
            return
        self.property_change.emit(CONTROL_PROPS["auto_wb"], 1.0 if checked else 0.0)
        self.wb_spin.setEnabled(not checked)
