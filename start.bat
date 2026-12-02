@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
echo ==========================================================
echo    TOOL DICH - HE THONG DICH TIEU THUYET CHUYEN NGHIEP    
echo ==========================================================

cd /d "%~dp0"
if not exist "storage" mkdir storage
if not exist "storage\uploads" mkdir storage\uploads
if not exist "storage\exports" mkdir storage\exports
if not exist "storage\covers" mkdir storage\covers
if not exist "storage\models" mkdir storage\models

if not exist ".env" (
    echo [+] Khoi tao file .env tu .env.example...
    copy .env.example .env
)

where uv >nul 2>nul
if %ERRORLEVEL% equ 0 (
    echo [+] Phat hien uv - Cai dat nhanh tu pyproject.toml / uv.lock...
    uv sync
    if errorlevel 1 (
        if not exist ".venv" uv venv .venv
        uv pip install -r requirements.txt
    )
    echo [+] Khoi dong server tai http://localhost:8000
    uv run python main.py
) else (
    echo [+] Su dung python chuan...
    if not exist ".venv" python -m venv .venv
    call .venv\Scripts\activate.bat
    pip install -r requirements.txt
    echo [+] Khoi dong server tai http://localhost:8000
    python main.py
)
pause
