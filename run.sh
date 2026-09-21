#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# 1. Check Python virtualenv
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt qrcode

# 2. Check or download cloudflared
CLOUDFLARED_BIN="$HOME/.local/bin/cloudflared"
if ! command -v cloudflared &>/dev/null && [ ! -f "$CLOUDFLARED_BIN" ]; then
    echo "Downloading cloudflared binary..."
    mkdir -p "$HOME/.local/bin"
    curl -sL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64" -o "$CLOUDFLARED_BIN"
    chmod +x "$CLOUDFLARED_BIN"
fi

if command -v cloudflared &>/dev/null; then
    CF="cloudflared"
else
    CF="$CLOUDFLARED_BIN"
fi

# 3. Generate PIN if not present
if [ ! -f ".env" ]; then
    PIN=$(shuf -i 1000-9999 -n 1)
    echo "export APP_PIN=$PIN" > .env
    echo "export APP_SECRET=$(openssl rand -hex 16)" >> .env
    echo "Created .env with random PIN: $PIN"
fi
set -a
source .env
set +a

# 4. Initialize process tracking and register cleanup trap before processes start
SERVER_PID=""
CF_PID=""
CF_LOG=$(mktemp /tmp/cf_tunnel_XXXXXX.log)
trap 'kill $SERVER_PID 2>/dev/null || true; kill $CF_PID 2>/dev/null || true; rm -f "$CF_LOG"' EXIT INT TERM

# 5. Start FastAPI server in background
echo "Starting Antigravity PWA server..."
uvicorn server:app --host 127.0.0.1 --port 8000 --log-level warning &
SERVER_PID=$!

# 6. Start Cloudflare Tunnel and wait for public URL
echo "Starting Cloudflare quick tunnel..."
$CF tunnel --url http://127.0.0.1:8000 > "$CF_LOG" 2>&1 &
CF_PID=$!

TUNNEL_URL=""
for i in {1..30}; do
    TUNNEL_URL=$(grep -o "https://[-a-z0-9.]*\.trycloudflare\.com" "$CF_LOG" | head -n 1 || true)
    if [ -n "$TUNNEL_URL" ]; then
        break
    fi
    sleep 1
done

if [ -z "$TUNNEL_URL" ]; then
    echo "Error: Failed to obtain Cloudflare tunnel URL."
    exit 1
fi

echo "=========================================================="
echo " Antigravity Mobile PWA is Ready!"
echo " Public URL: $TUNNEL_URL"
echo " Access PIN: $APP_PIN"
echo "=========================================================="
echo "Scan this QR code with your phone camera to open:"
python3 -c "import qrcode; qr = qrcode.QRCode(); qr.add_data('$TUNNEL_URL'); qr.print_ascii(invert=True)"

wait $SERVER_PID
