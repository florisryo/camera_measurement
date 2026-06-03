@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem === 初回のみ仮想環境を作成して依存をインストール ===
if not exist ".venv\Scripts\python.exe" (
    echo [setup] Python の仮想環境を作成します...
    python -m venv .venv
    if errorlevel 1 (
        echo.
        echo [error] Python が見つかりません。
        echo https://www.python.org/downloads/windows/ から Python 3.10 以上をインストールし、
        echo インストール時に "Add python.exe to PATH" にチェックしてください。
        echo.
        pause
        exit /b 1
    )
    echo [setup] 依存パッケージをインストールします（初回は数分かかります）...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [error] パッケージのインストールに失敗しました。
        pause
        exit /b 1
    )
)

rem === アプリ起動 ===
".venv\Scripts\python.exe" main.py
if errorlevel 1 pause
