# Google Antigravity Mobile Controller & Voice Assistant

A lightweight Progressive Web App (PWA) and FastAPI streaming supervisor that lets you control Google Antigravity (`agy`) on a host Linux workstation from your phone using voice dictation, synthesized speech responses, text input, and a live terminal drawer.

## Architecture

```
 Mobile Phone (Browser PWA)
  │
  │ HTTPS / TLS (Web Speech API mic permission)
  ▼
 Cloudflare Quick Tunnel (cloudflared)
  │
  ▼ Local port forwarding (default: 8000)
 FastAPI Backend (server.py)
  ├── PIN verification & HMAC SHA-256 session tokens (config.py)
  ├── Sliding-window IP rate limiting (config.py)
  ├── Server-Sent Events fan-out broadcasting (server.py)
  └── Subprocess Supervisor (agent_runner.py)
       ├── Concurrent stderr draining to prevent pipe deadlock
       ├── Non-blocking stdout stream-json parser
       ├── Clean subprocess lifecycle termination in finally block
       └── Speech text sanitizer (speech_sanitizer.py)
            │
            ▼
       Google Antigravity CLI (`agy`)
```

### Components

1. **Zero-build PWA frontend (`static/`)**:
   - Built with vanilla HTML5, CSS3, and modern JavaScript without Node.js bundlers.
   - Web Speech API integration provides hands-free speech-to-text dictation and speech synthesis playback.
   - Slide-up terminal drawer mirroring the CLI `Ctrl+O` hotkey for live command and tool execution inspection.
   - Bounded DOM log buffer prevents browser memory bloat during high-volume tool runs.

2. **Subprocess supervisor (`agent_runner.py`)**:
   - Executes `/home/joyboy/.local/bin/agy` with streaming flags (`--output-format stream-json`).
   - Drains `stderr` concurrently in an async background task to eliminate pipe buffer saturation deadlocks.
   - Terminates running subprocesses upon stream disconnection or client abort in a `finally` block.

3. **Speech text sanitizer (`speech_sanitizer.py`)**:
   - Cleans assistant responses before speech synthesis playback on the phone.
   - Replaces multiline code blocks with brief spoken placeholders.
   - Converts markdown links to plain anchor text.
   - Strips bare URLs while preserving ending sentence punctuation.
   - Preserves `snake_case` variable names and converts inline markdown syntax to spoken text.

4. **FastAPI server (`server.py` & `config.py`)**:
   - Exposes REST endpoints (`POST /api/auth`, `POST /api/chat`, `GET /api/health`).
   - Streams live tokens and terminal events via Server-Sent Events (`GET /api/stream/{conv_id}`).
   - Secures access with a configurable PIN and constant-time digest comparison.
   - Issues HMAC SHA-256 signed session tokens with timestamp skew checks.
   - Automatically prunes expired rate limit attempts to prevent memory growth.

5. **Automated launcher (`run.sh`)**:
   - Starts the FastAPI ASGI server using `uvicorn`.
   - Provisions an ad-hoc HTTPS tunnel via Cloudflare Quick Tunnels (`cloudflared`).
   - Renders a terminal ASCII QR code containing the full HTTPS tunnel URL with embedded auth token for instant one-scan mobile access.
   - Traps exit signals (`SIGINT`, `SIGTERM`, `EXIT`) to shut down child server and tunnel processes cleanly.

## Prerequisites

- Linux workstation with Python 3.10+
- Google Antigravity CLI (`agy`) installed and configured
- `cloudflared` installed (for automated HTTPS tunneling)
- Python virtual environment with dependencies installed

## Installation

1. Clone or navigate to the repository:
   ```bash
   git clone https://github.com/kiinnggss/joyboy_sys.git
   cd joyboy_sys
   ```

2. Create and activate a Python virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Configure environment variables (optional, sensible defaults provided):
   ```bash
   export AGY_PIN="1234"
   export APP_SECRET="your-secure-random-secret-key"
   export APP_HOST="127.0.0.1"
   export APP_PORT="8000"
   ```

## Running the Application

Run the launcher script:
```bash
./run.sh
```

The script will:
1. Verify Python dependencies and `cloudflared`.
2. Launch the FastAPI server in the background.
3. Start the Cloudflare HTTPS tunnel.
4. Print the public HTTPS URL and display an ASCII QR code in your terminal.
5. Scan the QR code with your phone camera to open the authenticated PWA directly.

To run only the local server without a tunnel:
```bash
.venv/bin/python3 -m uvicorn server:app --host 127.0.0.1 --port 8000
```

## API Reference

### `POST /api/auth`
Validates access PIN and returns a signed session token.
- **Request**: `{"pin": "1234"}`
- **Response**: `{"token": "timestamp.signature"}`

### `POST /api/chat`
Submits a user prompt to the active session.
- **Headers**: `Authorization: Bearer <token>`
- **Request**: `{"prompt": "Run git status", "conv_id": "optional-uuid"}`
- **Response**: `{"conv_id": "uuid", "status": "started"}`

### `GET /api/stream/{conv_id}`
Establishes a Server-Sent Events (SSE) connection streaming real-time tokens and terminal logs.
- **Headers**: `Authorization: Bearer <token>`
- **Event Types**:
  - `status`: Lifecycle updates (`running`, `complete`, `error`)
  - `chat_token`: Partial LLM text deltas
  - `terminal_log`: Live tool invocations, shell commands, and stdout
  - `chat_complete`: Final sanitized speech text and raw text

### `GET /api/health`
Health check endpoint reporting process state.
- **Response**: `{"status": "ok"}`

## Test Suite

Run the full automated test suite with pytest:
```bash
.venv/bin/python3 -m pytest -v
```

The test suite covers:
- Configuration validation, PIN timing defense, and token forgery rejection.
- Speech sanitization edge cases (URLs, code fences, markdown delimiters, punctuation).
- Agent runner stream-json parsing and asynchronous process supervision.
- FastAPI REST endpoints, rate limiting, and SSE message broadcast fan-out.
- Frontend static asset integrity and Web Speech fallback contracts.
- Bash launcher signal trapping and process lifecycle handling.
- Full end-to-end integration workflows.

## License

MIT
