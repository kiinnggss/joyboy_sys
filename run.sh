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

# 6. Start Cloudflare Tunnel and wait for public URL and edge registration
echo "Starting Cloudflare quick tunnel..."
$CF tunnel --url http://127.0.0.1:8000 > "$CF_LOG" 2>&1 &
CF_PID=$!

TUNNEL_URL=""
for i in {1..40}; do
    TUNNEL_URL=$(grep -o "https://[-a-z0-9.]*\.trycloudflare\.com" "$CF_LOG" | head -n 1 || true)
    if [ -n "$TUNNEL_URL" ] && grep -q "Registered tunnel connection" "$CF_LOG"; then
        break
    fi
    sleep 1
done

if [ -z "$TUNNEL_URL" ]; then
    echo "Error: Failed to obtain Cloudflare tunnel URL."
    exit 1
fi

TOKEN=$(python3 -c "from config import load_config, create_token; print(create_token(load_config().secret_key))")
DIRECT_URL="${TUNNEL_URL}/#token=${TOKEN}"

echo "=========================================================="
echo " Antigravity Mobile PWA is Ready!"
echo " Public URL: $TUNNEL_URL"
echo " Access PIN: $APP_PIN"
echo " Direct Link: $DIRECT_URL"
echo "=========================================================="
echo "Scan this QR code with your phone camera to open:"
python3 -c "
import qrcode
qr = qrcode.QRCode()
qr.add_data('$DIRECT_URL')
qr.print_ascii(invert=True)
try:
    img = qr.make_image(fill_color='black', back_color='white')
    img.save('/home/joyboy/.gemini/antigravity-cli/brain/2c0c0114-4894-4840-a3d3-2ab06d461008/mobile_qr.png')
except Exception:
    pass
"

wait $SERVER_PID
