"""保存処理: PNG（画像）, CSV（断面データ）, JSON（設定）。

ファイル名は capture_YYYYMMDD_HHMMSS をベースに付与する。
画像は線なし（生）と線あり（オーバーレイ）の 2 枚を保存する。
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

# オーバーレイ線の色（BGR）。UI と合わせる: 縦=水色, 横=橙。
V_LINE_BGR = (255, 200, 0)   # cyan 相当
H_LINE_BGR = (0, 200, 255)   # orange 相当


def _imwrite_unicode(path: Path, bgr: np.ndarray) -> None:
    """非 ASCII パス（日本語等）でも確実に書けるよう imencode 経由で保存する。

    cv2.imwrite は Windows の非 ASCII パスで黙って失敗するため使わない。
    """
    ext = path.suffix or ".png"
    ok, buf = cv2.imencode(ext, bgr)
    if not ok:
        raise OSError(f"画像エンコードに失敗: {path}")
    buf.tofile(str(path))


def save_capture(
    out_dir: str | Path,
    rgb_frame: np.ndarray,
    v_profile: np.ndarray,
    h_profile: np.ndarray,
    settings: dict,
    line_x: int | None = None,
    line_y: int | None = None,
) -> dict[str, str]:
    """1 回分のキャプチャを保存する。

    Args:
        out_dir: 保存先ディレクトリ。
        rgb_frame: RGB 画像 (H, W, 3)。
        v_profile: 縦断面プロファイル (H, 3) [R, G, B]。
        h_profile: 横断面プロファイル (W, 3) [R, G, B]。
        settings: 設定 dict（線位置・露出など）。
        line_x, line_y: オーバーレイ線の位置（None なら線あり画像は保存しない）。

    Returns:
        保存したファイルパスの dict。
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"capture_{stamp}"

    png_path = out / f"{base}.png"
    overlay_path = out / f"{base}_overlay.png"
    csv_path = out / f"{base}.csv"
    json_path = out / f"{base}.json"

    # 画像: RGB -> BGR にして書き出し（線なし）
    bgr = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)
    _imwrite_unicode(png_path, bgr)

    # 線あり画像
    saved_overlay = None
    if line_x is not None and line_y is not None:
        h, w = bgr.shape[:2]
        overlay = bgr.copy()
        x = int(max(0, min(w - 1, line_x)))
        y = int(max(0, min(h - 1, line_y)))
        cv2.line(overlay, (x, 0), (x, h - 1), V_LINE_BGR, 1)
        cv2.line(overlay, (0, y), (w - 1, y), H_LINE_BGR, 1)
        _imwrite_unicode(overlay_path, overlay)
        saved_overlay = str(overlay_path)

    # 断面データ: 縦と横を section 列で区別して 1 ファイルにまとめる
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["section", "position", "R", "G", "B"])
        for y, (r, g, b) in enumerate(v_profile):
            writer.writerow(["vertical", y, f"{r:.3f}", f"{g:.3f}", f"{b:.3f}"])
        for x, (r, g, b) in enumerate(h_profile):
            writer.writerow(["horizontal", x, f"{r:.3f}", f"{g:.3f}", f"{b:.3f}"])

    # 設定
    meta = dict(settings)
    meta["timestamp"] = stamp
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    result = {
        "png": str(png_path),
        "csv": str(csv_path),
        "json": str(json_path),
    }
    if saved_overlay is not None:
        result["png_overlay"] = saved_overlay
    return result
