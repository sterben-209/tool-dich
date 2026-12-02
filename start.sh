#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "=========================================================="
echo "   TOOL DICH - HE THONG DICH TIEU THUYET CHUYEN NGHIEP    "
echo "=========================================================="

# Create storage directories
mkdir -p storage/uploads storage/exports storage/covers storage/models

# Check environment file
if [ ! -f .env ]; then
    echo "[+] Khoi tao file cau hinh .env tu .env.example..."
    cp .env.example .env
fi

# Determine package manager
if command -v uv >/dev/null 2>&1; then
    echo "[+] Phat hien uv - Cai dat nhanh tu pyproject.toml / uv.lock..."
    uv sync || {
        [ ! -d ".venv" ] && uv venv .venv
        uv pip install -r requirements.txt
    }

    echo "=========================================================="
    echo " [+] Dang khoi dong Web Server (Free Mode san sang)..."
    echo " [+] Truy cap ngay tai: http://localhost:8000"
    echo "=========================================================="
    uv run python main.py
else
    echo "[+] Khong tim thay uv, su dung python3 chuan..."
    if [ ! -d ".venv" ]; then
        echo "[+] Dang tao moi truong ao .venv..."
        python3 -m venv .venv
    fi
    source .venv/bin/activate
    echo "[+] Dang cai dat dependencies..."
    pip install -r requirements.txt
    
    echo "=========================================================="
    echo " [+] Dang khoi dong Web Server..."
    echo " [+] Truy cap ngay tai: http://localhost:8000"
    echo "=========================================================="
    python main.py
fi
