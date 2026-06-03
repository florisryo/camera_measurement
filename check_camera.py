"""USB カメラが OpenCV で開けるかを確認するスクリプト。

Windows 向け。DirectShow / MSMF バックエンドで利用可能なデバイスを探索し、
解像度・FPS・主要プロパティ（露出 / WB / ゲイン）の取得可否を表示する。

使い方:
    python check_camera.py
"""

import cv2


# Windows で試すバックエンド（順に試す）
BACKENDS = [
    ("CAP_DSHOW", cv2.CAP_DSHOW),
    ("CAP_MSMF", cv2.CAP_MSMF),
]

# 確認したいカメラプロパティ
PROPS = [
    ("WIDTH", cv2.CAP_PROP_FRAME_WIDTH),
    ("HEIGHT", cv2.CAP_PROP_FRAME_HEIGHT),
    ("FPS", cv2.CAP_PROP_FPS),
    ("AUTO_EXPOSURE", cv2.CAP_PROP_AUTO_EXPOSURE),
    ("EXPOSURE", cv2.CAP_PROP_EXPOSURE),
    ("AUTO_WB", cv2.CAP_PROP_AUTO_WB),
    ("WB_TEMPERATURE", cv2.CAP_PROP_WB_TEMPERATURE),
    ("GAIN", cv2.CAP_PROP_GAIN),
    ("BRIGHTNESS", cv2.CAP_PROP_BRIGHTNESS),
]

MAX_INDEX = 5  # 探索するデバイスインデックスの上限


def probe(index: int, backend_name: str, backend_id: int) -> bool:
    cap = cv2.VideoCapture(index, backend_id)
    if not cap.isOpened():
        cap.release()
        return False

    ok, frame = cap.read()
    if not ok or frame is None:
        print(f"  [index {index}] {backend_name}: open したが read 失敗")
        cap.release()
        return False

    h, w = frame.shape[:2]
    print(f"  [index {index}] {backend_name}: OK  frame={w}x{h} channels={frame.shape[2] if frame.ndim == 3 else 1}")
    for name, prop in PROPS:
        val = cap.get(prop)
        print(f"      {name:16s} = {val}")
    cap.release()
    return True


def main() -> None:
    print(f"OpenCV version: {cv2.__version__}")
    print(f"デバイスを index 0..{MAX_INDEX - 1} で探索します。\n")

    found = 0
    for backend_name, backend_id in BACKENDS:
        print(f"=== backend: {backend_name} ===")
        any_found = False
        for index in range(MAX_INDEX):
            if probe(index, backend_name, backend_id):
                found += 1
                any_found = True
        if not any_found:
            print("  （このバックエンドでは検出なし）")
        print()

    if found == 0:
        print("カメラが見つかりませんでした。接続と他アプリでの占有を確認してください。")
    else:
        print(f"検出した（open 成功した）デバイス数: {found}")


if __name__ == "__main__":
    main()
