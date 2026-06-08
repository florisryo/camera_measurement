"""エントリポイント。

使い方:
    python main.py [--index N] [--backend MSMF|DSHOW|ANY]
"""

from __future__ import annotations

import argparse
import sys

import pyqtgraph as pg
from PySide6.QtWidgets import QApplication

from camera import BACKENDS, DEFAULT_BACKEND_NAME
from ui.main_window import MainWindow


def main() -> int:
    parser = argparse.ArgumentParser(description="USB カメラ輝度断面測定アプリ")
    parser.add_argument("--index", type=int, default=0, help="カメラデバイス index")
    parser.add_argument(
        "--backend",
        choices=list(BACKENDS),
        default=DEFAULT_BACKEND_NAME,
        help="OpenCV バックエンド",
    )
    args = parser.parse_args()

    # pyqtgraph 全体設定
    pg.setConfigOptions(imageAxisOrder="row-major", antialias=False)

    app = QApplication(sys.argv)
    win = MainWindow(index=args.index, backend=BACKENDS[args.backend])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
