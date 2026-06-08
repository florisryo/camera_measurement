# 輝度断面測定アプリ（USB カメラ）

USB Web カメラの映像から、指定した縦線・横線上の **輝度（R, G, B）プロファイル**を
リアルタイムに表示・保存するデスクトップアプリです（Windows / Linux・Jetson 対応）。

## 機能

- カメラ映像のライブ表示＋ドラッグ可能な縦線・横線オーバーレイ
- 縦断面・横断面の R, G, B 輝度プロファイルをリアルタイム表示
- 断面位置の数値入力、断面の平均化幅（ノイズ低減）
- 露出 / ホワイトバランスの手動制御（対応プロパティは自動判定）
- Save：線なし／線あり画像（PNG）＋断面データ（CSV）＋設定（JSON）を保存
- 利用可能なカメラのみを列挙して選択
- 入力ソース選択：USB(V4L2/UVC) と、Jetson の CSI カメラ(nvarguscamerasrc) を切替（CSI は Linux のみ表示）

## 必要環境

- Windows 10 / 11、または Linux（Jetson Orin Nano / JetPack 6 等）
- Python 3.10 以上
- USB カメラ

> バックエンドは OS で自動切替：Windows は DSHOW、Linux は V4L2。露出値の意味も
> OS で異なる（Windows=log2秒、Linux/V4L2=絶対値）ため UI が自動で追従します。

## セットアップと起動

仮想環境（venv）を自分で作成して実行する構成です。初回のみセットアップ、
2 回目以降は venv を有効化して `python main.py` だけで起動できます。

### Windows

```powershell
# 初回のみ（仮想環境の作成と依存インストール）
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 起動（2 回目以降は Activate して main.py だけでOK）
python main.py
```

> PowerShell でスクリプト実行が許可されていない場合は、`Activate.ps1` の代わりに
> `.\.venv\Scripts\python.exe main.py` のように venv の python を直接呼んでもよい。

### Linux / Jetson Orin Nano

```bash
# 初回のみ。Jetson は JetPack 同梱の OpenCV（GStreamer/CUDA 対応）を再利用するため
# --system-site-packages を付け、opencv-python は入れない。
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install PySide6 pyqtgraph numpy

# 起動
python main.py
```

> 素の Linux PC（システムに cv2 が無い）場合は、上記に加えて
> `pip install opencv-python` を実行する。

### 起動オプション

```bash
python main.py --index 0 --backend DSHOW   # デバイス番号・バックエンド指定
# backend は Windows: DSHOW/MSMF/ANY、Linux: V4L2/ANY
```

## 使い方のポイント

- **正確な輝度測定には自動露出・自動ホワイトバランスを OFF にして固定**してください。
  自動補正が ON のままだと、測定対象ではなくカメラ側の補正で輝度が変動します。
- 露出値の意味は OS で異なります（Windows=log2秒の整数刻み、Linux/V4L2=絶対値）。
  UI に露光時間の目安を併記し、刻み・範囲も OS に応じて自動で切り替わります。
- 対応していないプロパティ（機種により WB 色温度・ゲイン等）は自動でグレーアウトします。

## 技術スタック

OpenCV / PySide6 (Qt) / pyqtgraph / NumPy

詳細な設計・実機特性は [CLAUDE.md](CLAUDE.md) を参照してください。
