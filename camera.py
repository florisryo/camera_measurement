"""カメラ取得・プロパティ制御。

GUI スレッドをブロックしないよう、QThread でフレームを取得し RGB に変換して
シグナルで GUI に渡す。露出 / ホワイトバランス / ゲインの手動制御に対応する。

OS で利用するバックエンドと露出セマンティクスが異なる:
- Windows: CAP_DSHOW を既定（MSMF は set() が効かない機種があるため）。
  露出値は log2(秒)。AUTO_EXPOSURE は 0.75=auto / 0.25=manual。
- Linux (Jetson 等): CAP_V4L2 を既定。露出値は絶対値（概ね 100µs 単位）。
  AUTO_EXPOSURE は 3=auto / 1=manual（V4L2 列挙値）。
"""

from __future__ import annotations

import sys
import time

import cv2
import numpy as np
from PySide6.QtCore import QMutex, QMutexLocker, QThread, Signal

# 存在しない index を試す際の OpenCV 警告ログを抑制する
try:
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except Exception:  # noqa: BLE001 - 古い OpenCV では未提供
    pass


IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")


# バックエンド候補（表示名 -> OpenCV ID）と露出セマンティクスを OS で切り替える。
if IS_WINDOWS:
    BACKENDS: dict[str, int] = {
        "DSHOW": cv2.CAP_DSHOW,
        "MSMF": cv2.CAP_MSMF,
        "ANY": cv2.CAP_ANY,
    }
    DEFAULT_BACKEND = cv2.CAP_DSHOW
    # DSHOW: EXPOSURE は log2(秒)。整数刻みのみ有効。
    EXPOSURE_AUTO_ON = 0.75
    EXPOSURE_AUTO_OFF = 0.25
    EXPOSURE_RANGE = (-15, 0)
    EXPOSURE_STEP = 1
else:
    # Linux / Jetson 等。GSTREAMER は index 直接 open に不向きなので候補から外す。
    BACKENDS = {
        "V4L2": cv2.CAP_V4L2,
        "ANY": cv2.CAP_ANY,
    }
    DEFAULT_BACKEND = cv2.CAP_V4L2
    # V4L2: exposure_absolute は概ね 100µs 単位。範囲・桁は機種依存（広めに取る）。
    EXPOSURE_AUTO_ON = 3.0   # V4L2_EXPOSURE_APERTURE_PRIORITY
    EXPOSURE_AUTO_OFF = 1.0  # V4L2_EXPOSURE_MANUAL
    EXPOSURE_RANGE = (1, 10000)
    EXPOSURE_STEP = 1

DEFAULT_BACKEND_NAME = next(k for k, v in BACKENDS.items() if v == DEFAULT_BACKEND)


def format_exposure_time(v: float) -> str:
    """露出値を露光時間の文字列にする（OS でスケールが異なる）。"""
    if IS_WINDOWS:
        # log2(秒)。例: -4 -> 1/16 s
        t = 2.0 ** v
        if t >= 1.0:
            return f"≈ {t:.2f} s"
        return f"≈ 1/{round(1.0 / t)} s ({t * 1000.0:.1f} ms)"
    # V4L2: 概ね 100µs 単位（機種依存。目安として併記）
    ms = v * 0.1  # 100us = 0.1ms
    if ms >= 1.0:
        return f"≈ {ms:.1f} ms (目安)"
    return f"≈ {ms * 1000.0:.0f} µs (目安)"


def _warmup(index: int) -> None:
    """MSMF で一瞬開いて解放する。DSHOW のコールドスタート失敗を回避するため。"""
    c = cv2.VideoCapture(index, cv2.CAP_MSMF)
    if c.isOpened():
        c.read()
    c.release()
    time.sleep(0.3)


def open_capture(
    index: int, backend: int = DEFAULT_BACKEND, retries: int = 6
) -> cv2.VideoCapture | None:
    """1 フレーム取得まで確認して開く。失敗時は MSMF ウォームアップ後にリトライ。

    DSHOW は時々 "can't be used to capture by index" でコールド失敗するため、
    数回リトライし、途中で MSMF ウォームアップを挟む。
    """
    warmed = False
    for attempt in range(retries):
        cap = cv2.VideoCapture(index, backend)
        if cap.isOpened():
            ok, _ = cap.read()
            if ok:
                return cap
        cap.release()
        # 2 回失敗したら一度だけ MSMF ウォームアップ
        if attempt == 1 and not warmed and backend == cv2.CAP_DSHOW:
            warmed = True
            _warmup(index)
        else:
            time.sleep(0.4)
    return None


def list_cameras(backend: int = DEFAULT_BACKEND, max_index: int = 8) -> list[int]:
    """実際に開いて 1 フレーム取得できた（=接続中で利用可能な）index のみ返す。"""
    if backend == cv2.CAP_DSHOW:
        _warmup(0)  # DSHOW を安定させてから一気に probe する
    available: list[int] = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, backend)
        ok = cap.isOpened() and cap.read()[0]
        cap.release()
        if ok:
            available.append(i)
    return available

# UI から制御するカメラプロパティ（キー -> OpenCV プロパティ ID）
CONTROL_PROPS: dict[str, int] = {
    "auto_exposure": cv2.CAP_PROP_AUTO_EXPOSURE,
    "exposure": cv2.CAP_PROP_EXPOSURE,
    "auto_wb": cv2.CAP_PROP_AUTO_WB,
    "wb_temperature": cv2.CAP_PROP_WB_TEMPERATURE,
    "gain": cv2.CAP_PROP_GAIN,
    "brightness": cv2.CAP_PROP_BRIGHTNESS,
}


class CameraWorker(QThread):
    """別スレッドでカメラフレームを取得する。

    frame_ready: RGB の np.ndarray (H, W, 3) を emit。
    opened:      open 成功時に {width, height, fps} を emit。
    props_updated: プロパティ値の dict を emit（初回 open 後・set 後）。
    error:       エラーメッセージを emit。
    """

    frame_ready = Signal(np.ndarray)
    opened = Signal(dict)
    props_updated = Signal(dict)
    caps_detected = Signal(dict)  # {prop_key: bool} 設定が実際に効くか
    error = Signal(str)

    def __init__(self, index: int = 0, backend: int = DEFAULT_BACKEND) -> None:
        super().__init__()
        self.index = index
        self.backend = backend
        self._running = False
        self._lock = QMutex()
        self._pending: list[tuple[int, float]] = []  # (prop_id, value)
        self._read_props = False  # 次ループでプロパティを読み直すフラグ

    # --- 公開 API（GUI スレッドから呼ぶ） ---

    def set_property(self, prop_id: int, value: float) -> None:
        """プロパティ設定を予約する。実際の適用は取得ループ内で行う。"""
        with QMutexLocker(self._lock):
            self._pending.append((prop_id, value))
            self._read_props = True

    def request_props(self) -> None:
        with QMutexLocker(self._lock):
            self._read_props = True

    def stop(self) -> None:
        self._running = False
        self.wait(2000)

    # --- スレッド本体 ---

    def run(self) -> None:
        cap = open_capture(self.index, self.backend)
        if cap is None:
            self.error.emit(
                f"カメラを開けませんでした (index={self.index}, backend={self.backend})"
            )
            return

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        self.opened.emit({"width": width, "height": height, "fps": fps})
        self._emit_props(cap)
        self.caps_detected.emit(self._probe_caps(cap))

        self._running = True
        frame_count = 0
        t0 = time.time()
        while self._running:
            self._apply_pending(cap)

            ok, frame = cap.read()
            if not ok or frame is None:
                # 一時的な失敗はスキップ。連続失敗時はループ継続で再試行。
                self.msleep(5)
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.frame_ready.emit(rgb)

            frame_count += 1
            if frame_count % 30 == 0:
                now = time.time()
                measured_fps = 30.0 / (now - t0) if now > t0 else 0.0
                t0 = now
                self.opened.emit(
                    {"width": rgb.shape[1], "height": rgb.shape[0], "fps": measured_fps}
                )

        cap.release()

    # --- 内部ヘルパ ---

    def _apply_pending(self, cap: cv2.VideoCapture) -> None:
        with QMutexLocker(self._lock):
            pending = self._pending
            self._pending = []
            read_props = self._read_props
            self._read_props = False

        for prop_id, value in pending:
            cap.set(prop_id, value)

        if read_props:
            self._emit_props(cap)

    def _emit_props(self, cap: cv2.VideoCapture) -> None:
        values: dict[str, float] = {}
        for key, prop_id in CONTROL_PROPS.items():
            values[key] = cap.get(prop_id)
        self.props_updated.emit(values)

    def _probe_caps(self, cap: cv2.VideoCapture) -> dict[str, bool]:
        """値系プロパティが実際に設定できるか（readback が変化するか）を判定する。

        露出は測定の核なので常に有効扱い。WB 色温度・ゲインのみ実機判定する。
        判定後は元の値に戻す。
        """
        caps = {"exposure": True, "auto_exposure": True, "auto_wb": True}
        caps["wb_temperature"] = self._is_settable(cap, cv2.CAP_PROP_WB_TEMPERATURE)
        caps["gain"] = self._is_settable(cap, cv2.CAP_PROP_GAIN)
        caps["brightness"] = self._is_settable(cap, cv2.CAP_PROP_BRIGHTNESS)
        return caps

    @staticmethod
    def _is_settable(cap: cv2.VideoCapture, prop_id: int) -> bool:
        v0 = cap.get(prop_id)
        # 別の値を書いて readback が動くかを見る
        target = 100.0 if v0 == -1.0 else v0 + max(1.0, abs(v0) * 0.1 + 50.0)
        cap.set(prop_id, target)
        cap.read()  # 反映を促す
        v1 = cap.get(prop_id)
        # 後始末: 元の値へ戻す（v0 が -1 の場合は戻す意味がないので何もしない）
        if v0 != -1.0:
            cap.set(prop_id, v0)
            cap.read()
        return v1 != -1.0 and abs(v1 - v0) > 1e-6
