#!/usr/bin/env bash
# ==============================================================================
# Tool Dịch - One-Click Application Launcher (Arch Linux)
# Tự động khởi động máy chủ Tool Dịch và mở trình duyệt web (tương tự file .exe)
# ==============================================================================

set -e

# Chuyển về thư mục chứa mã nguồn của Tool Dịch
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$APP_DIR"

PORT=8000
HOST="127.0.0.1"
URL="http://localhost:$PORT"

echo "======================================================="
echo "   🚀 KHỞI ĐỘNG HỆ THỐNG TOOL DỊCH NOVEL AI"
echo "======================================================="

# Hàm kiểm tra máy chủ đã sẵn sàng phục vụ
is_server_ready() {
    # 1. Thử gọi API kiểm tra endpoint phản hồi
    if curl -s -m 0.5 "http://$HOST:$PORT/api/novels" >/dev/null 2>&1; then
        return 0
    fi
    # 2. Thử kết nối TCP socket qua Python
    if python3 -c "import socket; s = socket.socket(); s.settimeout(0.3); res = s.connect_ex(('$HOST', $PORT)); s.close(); exit(0 if res == 0 else 1)" 2>/dev/null; then
        return 0
    fi
    # 3. Kiểm tra cổng mạng qua fuser hoặc ss
    if command -v fuser >/dev/null 2>&1 && fuser "$PORT/tcp" >/dev/null 2>&1; then
        return 0
    fi
    if command -v ss >/dev/null 2>&1 && ss -tlpn 2>/dev/null | grep -q ":$PORT "; then
        return 0
    fi
    # 4. Kiểm tra tiến trình main.py đang chạy
    if pgrep -f "python.*main\.py" >/dev/null 2>&1; then
        return 0
    fi
    return 1
}

if is_server_ready; then
    echo "⚡ Máy chủ Tool Dịch đã đang hoạt động tại: $URL"
else
    echo "📦 Đang khởi động Backend Server (uv run python main.py)..."
    mkdir -p storage
    nohup uv run python main.py > storage/server.log 2>&1 &
    SERVER_PID=$!
    echo "   PID tiến trình: $SERVER_PID (Nhật ký: storage/server.log)"

    # Đợi máy chủ sẵn sàng phản hồi (tối đa 15 giây)
    echo -n "⏳ Đang kết nối máy chủ"
    READY=0
    for i in {1..30}; do
        if is_server_ready; then
            READY=1
            break
        fi
        echo -n "."
        sleep 0.5
    done
    echo ""

    if [ $READY -eq 1 ]; then
        echo "✅ Máy chủ đã sẵn sàng phục vụ!"
    else
        echo "❌ Khởi động máy chủ thất bại hoặc phản hồi quá chậm."
        echo "   Vui lòng kiểm tra nhật ký tại: storage/server.log"
        exit 1
    fi
fi

# Tự động mở trình duyệt mặc định
echo "🌐 Đang mở trình duyệt web: $URL"
if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
elif command -v sensible-browser >/dev/null 2>&1; then
    sensible-browser "$URL" >/dev/null 2>&1 &
elif command -v google-chrome >/dev/null 2>&1; then
    google-chrome "$URL" >/dev/null 2>&1 &
elif command -v firefox >/dev/null 2>&1; then
    firefox "$URL" >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
    chromium "$URL" >/dev/null 2>&1 &
else
    echo "💡 Trình duyệt tự động không khả dụng. Bạn có thể mở trình duyệt và truy cập:"
    echo "   $URL"
fi

echo "✨ Khởi chạy hoàn tất! Chúc bạn có trải nghiệm dịch truyện tuyệt vời."
