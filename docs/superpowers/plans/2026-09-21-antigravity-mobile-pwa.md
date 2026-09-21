# Antigravity Mobile PWA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a mobile Progressive Web App and FastAPI streaming backend enabling two-way voice, text commands, and a live terminal drawer for Google Antigravity over the internet.

**Architecture:** Python FastAPI server orchestrates Antigravity via `agy` CLI/SDK and serves Server-Sent Events (SSE) to a zero-build vanilla PWA. Cloudflare quick tunnel provides instant HTTPS with valid certificates for phone microphone access.

**Tech Stack:** Python 3, FastAPI, Uvicorn, SSE, vanilla HTML5/CSS/JavaScript (Web Speech API, SpeechSynthesis), Cloudflare Tunnel (`cloudflared`), Pytest.

**Spec:** `docs/superpowers/specs/2026-09-21-antigravity-mobile-pwa-design.md`

## Global Constraints

- Python version: Python 3.10+ standard library and lightweight packages (`fastAPI`, `uvicorn`, `pydantic`, `httpx`, `pytest`).
- No frontend build tools: Pure HTML5, CSS3, vanilla JavaScript with Service Worker and Web Manifest.
- Communication: Encrypted HTTPS/WSS via Cloudflare quick tunnel (`cloudflared`).
- Antigravity binary: `/home/joyboy/.local/bin/agy`.
- Security: PIN authentication with HMAC signed bearer tokens and brute-force rate limiting.
- Writing rules: Apply `unslop` to all user-facing text and documentation.

---

### Task 1: Configuration, Authentication, and Rate Limiting

**Files:**
- Create: `config.py`
- Create: `requirements.txt`
- Test: `tests/test_config_auth.py`

**Interfaces:**
- Consumes: None (base module)
- Produces:
  - `load_config() -> AppConfig`
  - `verify_pin(pin: str, client_ip: str) -> tuple[bool, str]`
  - `create_token(secret: str) -> str`
  - `validate_token(token: str, secret: str) -> bool`

- [ ] **Step 1: Write requirements.txt**

```txt
fastapi>=0.110.0
uvicorn[standard]>=0.28.0
pydantic>=2.6.0
httpx>=0.27.0
pytest>=8.0.0
pytest-asyncio>=0.23.0
```

- [ ] **Step 2: Write failing test for config and authentication**

```python
# tests/test_config_auth.py
import pytest
import time
from config import AppConfig, verify_pin, create_token, validate_token, reset_rate_limiter

def test_token_creation_and_validation():
    secret = "test-secret-key-123"
    token = create_token(secret)
    assert validate_token(token, secret) is True
    assert validate_token("invalid-token", secret) is False
    assert validate_token(token, "wrong-secret") is False

def test_pin_verification_success():
    reset_rate_limiter()
    config = AppConfig(pin="1234", secret_key="test-secret")
    success, token = verify_pin("1234", "127.0.0.1", config)
    assert success is True
    assert len(token) > 0

def test_pin_verification_rate_limiting():
    reset_rate_limiter()
    config = AppConfig(pin="1234", secret_key="test-secret")
    client_ip = "192.168.1.100"
    for _ in range(5):
        success, msg = verify_pin("9999", client_ip, config)
        assert success is False
    success, msg = verify_pin("1234", client_ip, config)
    assert success is False
    assert "Too many attempts" in msg
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_config_auth.py -v`  
Expected: FAIL (ModuleNotFoundError: No module named 'config')

- [ ] **Step 4: Implement config.py**

```python
# config.py
import os
import hmac
import hashlib
import time
from typing import Dict, Tuple, List
from pydantic import BaseModel

class AppConfig(BaseModel):
    pin: str = "1234"
    secret_key: str = "antigravity-pwa-secret-token"
    host: str = "127.0.0.1"
    port: int = 8000
    agy_binary: str = "/home/joyboy/.local/bin/agy"

_attempt_history: Dict[str, List[float]] = {}

def reset_rate_limiter():
    _attempt_history.clear()

def load_config() -> AppConfig:
    pin = os.getenv("APP_PIN", "1234")
    secret_key = os.getenv("APP_SECRET", os.urandom(24).hex())
    agy_bin = os.getenv("AGY_BIN", "/home/joyboy/.local/bin/agy")
    return AppConfig(pin=pin, secret_key=secret_key, agy_binary=agy_bin)

def create_token(secret: str) -> str:
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), timestamp.encode(), hashlib.sha256).hexdigest()
    return f"{timestamp}.{signature}"

def validate_token(token: str, secret: str) -> bool:
    if not token or "." not in token:
        return False
    timestamp, signature = token.split(".", 1)
    expected_sig = hmac.new(secret.encode(), timestamp.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        return False
    try:
        ts = int(timestamp)
        # Token valid for 30 days
        if time.time() - ts > 30 * 86400:
            return False
    except ValueError:
        return False
    return True

def verify_pin(pin: str, client_ip: str, config: AppConfig) -> Tuple[bool, str]:
    now = time.time()
    attempts = _attempt_history.get(client_ip, [])
    # Keep attempts within 60 seconds
    attempts = [t for t in attempts if now - t < 60]
    _attempt_history[client_ip] = attempts

    if len(attempts) >= 5:
        return False, "Too many attempts. Please wait 60 seconds."

    if pin == config.pin:
        _attempt_history[client_ip] = []
        token = create_token(config.secret_key)
        return True, token
    else:
        attempts.append(now)
        _attempt_history[client_ip] = attempts
        return False, "Invalid PIN"
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_config_auth.py -v`  
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add config.py requirements.txt tests/test_config_auth.py
git commit -m "feat: add config, authentication, and rate limiting"
```

---

### Task 2: Speech Sanitizer Module

**Files:**
- Create: `speech_sanitizer.py`
- Test: `tests/test_speech_sanitizer.py`

**Interfaces:**
- Consumes: Raw assistant markdown response strings
- Produces: `sanitize_for_speech(text: str) -> str`

- [ ] **Step 1: Write failing test for speech sanitizer**

```python
# tests/test_speech_sanitizer.py
from speech_sanitizer import sanitize_for_speech

def test_strips_code_blocks():
    raw = "Here is the code:\n```python\nprint('hello world')\n```\nIt works."
    sanitized = sanitize_for_speech(raw)
    assert "print('hello world')" not in sanitized
    assert "code omitted" in sanitized
    assert "It works." in sanitized

def test_strips_urls_and_markdown_links():
    raw = "Check [our website](https://example.com/docs) for information."
    sanitized = sanitize_for_speech(raw)
    assert "https://example.com/docs" not in sanitized
    assert "our website" in sanitized

def test_strips_inline_code_and_asterisks():
    raw = "Run `git status` to see **changed** files."
    sanitized = sanitize_for_speech(raw)
    assert "`" not in sanitized
    assert "**" not in sanitized
    assert "Run git status to see changed files." == sanitized
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_speech_sanitizer.py -v`  
Expected: FAIL (ModuleNotFoundError: No module named 'speech_sanitizer')

- [ ] **Step 3: Implement speech_sanitizer.py**

```python
# speech_sanitizer.py
import re

def sanitize_for_speech(text: str) -> str:
    if not text:
        return ""

    # Replace multi-line code blocks with speech-friendly placeholder
    clean = re.sub(r"```[\w]*\n[\s\S]*?\n```", " (code block omitted) ", text)
    
    # Replace inline markdown links [text](url) with just text
    clean = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", clean)

    # Remove bare URLs
    clean = re.sub(r"https?://\S+", "", clean)

    # Strip inline backticks and bold/italic asterisks/underscores
    clean = re.sub(r"`([^`]+)`", r"\1", clean)
    clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)
    clean = re.sub(r"\*([^*]+)\*", r"\1", clean)
    clean = re.sub(r"__([^_]+)__", r"\1", clean)
    clean = re.sub(r"_([^_]+)_", r"\1", clean)

    # Remove markdown header hashes
    clean = re.sub(r"^#{1,6}\s+", "", clean, flags=re.MULTILINE)

    # Clean up whitespace and newlines
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    return " ".join(lines)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_speech_sanitizer.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add speech_sanitizer.py tests/test_speech_sanitizer.py
git commit -m "feat: add speech text sanitizer"
```

---

### Task 3: Antigravity Agent Runner and Streaming Parser

**Files:**
- Create: `agent_runner.py`
- Test: `tests/test_agent_runner.py`

**Interfaces:**
- Consumes: `AppConfig`, `speech_sanitizer.sanitize_for_speech`
- Produces:
  - `AgentRunner.start_conversation() -> str`
  - `AgentRunner.send_prompt(conv_id: str, prompt: str) -> AsyncGenerator[dict, None]`

- [ ] **Step 1: Write failing test for agent runner parsing**

```python
# tests/test_agent_runner.py
import pytest
import json
from agent_runner import AgentRunner, parse_stream_line

def test_parse_text_token():
    line = json.dumps({"type": "text_delta", "content": "Hello world"})
    event = parse_stream_line(line)
    assert event["type"] == "chat_token"
    assert event["content"] == "Hello world"

def test_parse_tool_event():
    line = json.dumps({"type": "tool_call", "name": "run_command", "args": {"CommandLine": "ls"}})
    event = parse_stream_line(line)
    assert event["type"] == "terminal_log"
    assert "run_command" in event["content"]

def test_parse_unknown_fallback():
    event = parse_stream_line("Not valid json")
    assert event["type"] == "terminal_log"
    assert "Not valid json" in event["content"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_agent_runner.py -v`  
Expected: FAIL (ModuleNotFoundError: No module named 'agent_runner')

- [ ] **Step 3: Implement agent_runner.py**

```python
# agent_runner.py
import json
import uuid
import asyncio
from typing import AsyncGenerator, Dict, Optional
from config import AppConfig
from speech_sanitizer import sanitize_for_speech

def parse_stream_line(raw_line: str) -> Dict[str, str]:
    raw_line = raw_line.strip()
    if not raw_line:
        return {"type": "noop", "content": ""}
    try:
        data = json.loads(raw_line)
        msg_type = data.get("type", "")
        if msg_type in ("text_delta", "token", "content"):
            return {"type": "chat_token", "content": data.get("content", "")}
        elif msg_type in ("tool_call", "command", "bash", "execute"):
            cmd = data.get("name", "") or data.get("command", "")
            args = data.get("args", {})
            return {"type": "terminal_log", "content": f"$ {cmd} {json.dumps(args)}"}
        elif msg_type in ("tool_output", "stdout", "stderr"):
            return {"type": "terminal_log", "content": data.get("output", "")}
        elif msg_type == "thought":
            return {"type": "terminal_log", "content": f"[Thinking] {data.get('thought', '')}"}
        else:
            return {"type": "terminal_log", "content": raw_line}
    except json.JSONDecodeError:
        return {"type": "terminal_log", "content": raw_line}

class AgentRunner:
    def __init__(self, config: AppConfig):
        self.config = config
        self.conversations: Dict[str, dict] = {}

    def start_conversation(self) -> str:
        conv_id = str(uuid.uuid4())
        self.conversations[conv_id] = {"id": conv_id, "history": []}
        return conv_id

    async def run_prompt(self, conv_id: str, prompt: str) -> AsyncGenerator[Dict[str, str], None]:
        full_text = []
        yield {"type": "status", "content": "Thinking..."}

        cmd = [
            self.config.agy_binary,
            "--prompt", prompt,
            "--output-format", "stream-json",
            "--continue"
        ]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                decoded = line.decode(errors="replace")
                event = parse_stream_line(decoded)
                if event["type"] == "chat_token":
                    full_text.append(event["content"])
                if event["type"] != "noop":
                    yield event

            await process.wait()
            if process.returncode != 0:
                err = await process.stderr.read()
                yield {"type": "error", "content": err.decode(errors="replace")}

        except Exception as e:
            yield {"type": "error", "content": str(e)}

        complete_response = "".join(full_text)
        speech_text = sanitize_for_speech(complete_response)
        yield {
            "type": "chat_complete",
            "content": complete_response,
            "speech_text": speech_text
        }
        yield {"type": "status", "content": "Idle"}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_agent_runner.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agent_runner.py tests/test_agent_runner.py
git commit -m "feat: add agent runner and stream parser"
```

---

### Task 4: FastAPI Server and API Endpoints

**Files:**
- Create: `server.py`
- Test: `tests/test_api_endpoints.py`

**Interfaces:**
- Consumes: `config`, `agent_runner`
- Produces:
  - `POST /api/auth/verify`
  - `GET /api/conversations`
  - `POST /api/conversations/new`
  - `POST /api/chat`
  - `GET /api/chat/stream/{conversation_id}`
  - Static file mounts for PWA

- [ ] **Step 1: Write failing test for API endpoints**

```python
# tests/test_api_endpoints.py
import pytest
from httpx import AsyncClient, ASGITransport
from server import app
from config import reset_rate_limiter

@pytest.mark.asyncio
async def test_auth_verify_success():
    reset_rate_limiter()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data

@pytest.mark.asyncio
async def test_protected_conversations_endpoint():
    reset_rate_limiter()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Without token
        resp = await ac.get("/api/conversations")
        assert resp.status_code == 401

        # With token
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        token = auth_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        resp = await ac.get("/api/conversations", headers=headers)
        assert resp.status_code == 200
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_endpoints.py -v`  
Expected: FAIL (ModuleNotFoundError: No module named 'server')

- [ ] **Step 3: Implement server.py**

```python
# server.py
import os
import json
import asyncio
from typing import Dict
from fastapi import FastAPI, HTTPException, Request, Header, Depends
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import load_config, verify_pin, validate_token, AppConfig
from agent_runner import AgentRunner

config = load_config()
runner = AgentRunner(config)
app = FastAPI(title="Antigravity Mobile PWA")

# In-memory turn queues for SSE streams
chat_queues: Dict[str, asyncio.Queue] = {}

class PinRequest(BaseModel):
    pin: str

class ChatRequest(BaseModel):
    conversation_id: str
    prompt: str

async def verify_auth(authorization: str = Header(None)) -> bool:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.split(" ", 1)[1]
    if not validate_token(token, config.secret_key):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return True

@app.post("/api/auth/verify")
async def auth_verify(req: PinRequest, request: Request):
    client_ip = request.client.host if request.client else "127.0.0.1"
    success, result = verify_pin(req.pin, client_ip, config)
    if not success:
        raise HTTPException(status_code=403, detail=result)
    return {"token": result}

@app.get("/api/conversations")
async def get_conversations(authorized: bool = Depends(verify_auth)):
    return list(runner.conversations.values())

@app.post("/api/conversations/new")
async def new_conversation(authorized: bool = Depends(verify_auth)):
    conv_id = runner.start_conversation()
    return {"conversation_id": conv_id}

@app.post("/api/chat")
async def chat_post(req: ChatRequest, authorized: bool = Depends(verify_auth)):
    if req.conversation_id not in chat_queues:
        chat_queues[req.conversation_id] = asyncio.Queue()
    
    # Run the turn in background and pipe events to the queue
    async def worker():
        async for event in runner.run_prompt(req.conversation_id, req.prompt):
            await chat_queues[req.conversation_id].put(event)

    asyncio.create_task(worker())
    return {"status": "queued"}

@app.get("/api/chat/stream/{conversation_id}")
async def chat_stream(conversation_id: str, token: str = ""):
    if not validate_token(token, config.secret_key):
        raise HTTPException(status_code=401, detail="Invalid token")

    if conversation_id not in chat_queues:
        chat_queues[conversation_id] = asyncio.Queue()

    async def event_generator():
        q = chat_queues[conversation_id]
        while True:
            event = await q.get()
            yield f"data: {json.dumps(event)}\n\n"
            if event.get("type") == "chat_complete":
                pass

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# Mount static folder for PWA assets if it exists
os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_endpoints.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add server.py tests/test_api_endpoints.py
git commit -m "feat: add FastAPI endpoints and SSE streaming handler"
```

---

### Task 5: Mobile PWA Frontend (HTML, CSS, App Logic, PWA Manifest)

**Files:**
- Create: `static/index.html`
- Create: `static/style.css`
- Create: `static/app.js`
- Create: `static/manifest.json`
- Create: `static/sw.js`

**Interfaces:**
- Consumes: `/api/auth/verify`, `/api/chat`, `/api/chat/stream/{id}`
- Produces: Complete mobile web UI with voice input, text chat, speech synthesis, and PWA manifest.

- [ ] **Step 1: Create static/manifest.json**

```json
{
  "name": "Antigravity Assistant",
  "short_name": "Antigravity",
  "description": "Mobile companion for Google Antigravity on Linux",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#121212",
  "theme_color": "#121212",
  "icons": [
    {
      "src": "icon-192.png",
      "sizes": "192x192",
      "type": "image/png"
    }
  ]
}
```

- [ ] **Step 2: Create static/sw.js**

```javascript
// static/sw.js
const CACHE_NAME = "antigravity-pwa-v1";
const ASSETS = [
  "/",
  "/index.html",
  "/style.css",
  "/app.js",
  "/manifest.json"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS))
  );
});

self.addEventListener("fetch", (e) => {
  if (e.request.url.includes("/api/")) {
    return; // Pass API calls through to network
  }
  e.respondWith(
    fetch(e.request).catch(() => caches.match(e.request))
  );
});
```

- [ ] **Step 3: Create static/style.css**

```css
/* static/style.css */
:root {
  --bg-primary: #121418;
  --bg-card: #1c1f26;
  --bg-input: #242933;
  --text-primary: #f0f3f6;
  --text-secondary: #9aa5b5;
  --accent-color: #3b82f6;
  --accent-hover: #2563eb;
  --terminal-bg: #090b0e;
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
  -webkit-tap-highlight-color: transparent;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background-color: var(--bg-primary);
  color: var(--text-primary);
  height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* Header */
header {
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  background-color: var(--bg-card);
  border-bottom: 1px solid #2d333f;
}

.header-title {
  font-weight: 600;
  font-size: 1.1rem;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.btn-icon {
  background: none;
  border: none;
  color: var(--text-primary);
  font-size: 1.2rem;
  cursor: pointer;
  padding: 6px;
  border-radius: 6px;
}

.badge-status {
  font-size: 0.75rem;
  padding: 3px 8px;
  border-radius: 12px;
  background: #222;
  color: var(--text-secondary);
}

/* Chat container */
#chat-feed {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.message-bubble {
  max-width: 85%;
  padding: 12px 16px;
  border-radius: 14px;
  line-height: 1.5;
  word-break: break-word;
}

.message-bubble.user {
  align-self: flex-end;
  background-color: var(--accent-color);
  color: #fff;
}

.message-bubble.assistant {
  align-self: flex-start;
  background-color: var(--bg-card);
  border: 1px solid #2d333f;
}

/* Bottom dock */
#bottom-dock {
  padding: 12px 16px;
  background-color: var(--bg-card);
  border-top: 1px solid #2d333f;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

#transcription-preview {
  font-size: 0.85rem;
  color: var(--accent-color);
  min-height: 18px;
}

.input-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

#text-input {
  flex: 1;
  background-color: var(--bg-input);
  border: 1px solid #3b4252;
  border-radius: 20px;
  padding: 10px 16px;
  color: var(--text-primary);
  font-size: 1rem;
  outline: none;
}

#btn-mic {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: none;
  background-color: var(--accent-color);
  color: white;
  font-size: 1.2rem;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

#btn-mic.recording {
  background-color: #ef4444;
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0% { transform: scale(1); }
  50% { transform: scale(1.08); }
  100% { transform: scale(1); }
}

/* PIN overlay */
#pin-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.92);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  z-index: 100;
}

.pin-card {
  background: var(--bg-card);
  padding: 24px;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  width: 280px;
}

.pin-input {
  width: 100%;
  padding: 10px;
  border-radius: 8px;
  border: 1px solid #3b4252;
  background: var(--bg-input);
  color: #fff;
  font-size: 1.2rem;
  text-align: center;
  letter-spacing: 4px;
}

.btn-primary {
  width: 100%;
  padding: 10px;
  border-radius: 8px;
  border: none;
  background: var(--accent-color);
  color: white;
  font-weight: 600;
  cursor: pointer;
}
```

- [ ] **Step 4: Create static/index.html**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Antigravity Mobile</title>
  <link rel="stylesheet" href="/style.css">
  <link rel="manifest" href="/manifest.json">
</head>
<body>

  <!-- PIN Entry Modal -->
  <div id="pin-overlay">
    <div class="pin-card">
      <h3>Antigravity Access</h3>
      <p style="font-size: 0.85rem; color: #9aa5b5;">Enter your passcode</p>
      <input type="password" id="pin-input" class="pin-input" maxlength="6" inputmode="numeric" placeholder="••••">
      <button id="btn-submit-pin" class="btn-primary">Unlock</button>
      <div id="pin-error" style="color: #ef4444; font-size: 0.8rem; display: none;"></div>
    </div>
  </div>

  <!-- Main View -->
  <header>
    <div class="header-title">Antigravity</div>
    <div class="header-actions">
      <span id="badge-status" class="badge-status">Idle</span>
      <button id="btn-toggle-sound" class="btn-icon" title="Toggle audio reply">🔊</button>
      <button id="btn-terminal" class="btn-icon" title="Terminal logs (Ctrl+O)">💻</button>
      <button id="btn-new-chat" class="btn-icon" title="New chat">➕</button>
    </div>
  </header>

  <main id="chat-feed"></main>

  <footer id="bottom-dock">
    <div id="transcription-preview"></div>
    <div class="input-row">
      <input type="text" id="text-input" placeholder="Speak or type a command...">
      <button id="btn-mic" title="Hold/Tap to Speak">🎤</button>
      <button id="btn-send" class="btn-icon" title="Send" style="display: none;">➤</button>
    </div>
  </footer>

  <script src="/app.js"></script>
</body>
</html>
```

- [ ] **Step 5: Create static/app.js**

```javascript
// static/app.js
let token = localStorage.getItem("antigravity_token") || "";
let conversationId = localStorage.getItem("antigravity_conv_id") || "";
let isAudioEnabled = true;
let recognition = null;
let isRecording = false;

const chatFeed = document.getElementById("chat-feed");
const textInput = document.getElementById("text-input");
const btnMic = document.getElementById("btn-mic");
const btnSend = document.getElementById("btn-send");
const preview = document.getElementById("transcription-preview");
const badgeStatus = document.getElementById("badge-status");
const btnToggleSound = document.getElementById("btn-toggle-sound");
const pinOverlay = document.getElementById("pin-overlay");
const pinInput = document.getElementById("pin-input");
const btnSubmitPin = document.getElementById("btn-submit-pin");
const pinError = document.getElementById("pin-error");

// PWA Service Worker registration
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

// Authentication
btnSubmitPin.onclick = async () => {
  const pin = pinInput.value.trim();
  try {
    const res = await fetch("/api/auth/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin })
    });
    if (!res.ok) {
      const err = await res.json();
      pinError.textContent = err.detail || "Invalid PIN";
      pinError.style.display = "block";
      return;
    }
    const data = await res.json();
    token = data.token;
    localStorage.setItem("antigravity_token", token);
    pinOverlay.style.display = "none";
    initApp();
  } catch (e) {
    pinError.textContent = "Network error";
    pinError.style.display = "block";
  }
};

if (token) {
  pinOverlay.style.display = "none";
  initApp();
}

async function initApp() {
  if (!conversationId) {
    const res = await fetch("/api/conversations/new", {
      method: "POST",
      headers: { "Authorization": `Bearer ${token}` }
    });
    const data = await res.json();
    conversationId = data.conversation_id;
    localStorage.setItem("antigravity_conv_id", conversationId);
  }
  setupSpeechRecognition();
  connectSSE();
}

function setupSpeechRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    btnMic.style.display = "none";
    return;
  }
  recognition = new SpeechRec();
  recognition.continuous = false;
  recognition.interimResults = true;

  recognition.onstart = () => {
    isRecording = true;
    btnMic.classList.add("recording");
    preview.textContent = "Listening...";
  };

  recognition.onresult = (e) => {
    let transcript = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      transcript += e.results[i][0].transcript;
    }
    preview.textContent = transcript;
    textInput.value = transcript;
  };

  recognition.onend = () => {
    isRecording = false;
    btnMic.classList.remove("recording");
    const spoken = textInput.value.trim();
    if (spoken) {
      sendMessage(spoken);
      textInput.value = "";
      preview.textContent = "";
    }
  };

  btnMic.onclick = () => {
    if (isRecording) {
      recognition.stop();
    } else {
      recognition.start();
    }
  };
}

function connectSSE() {
  const es = new EventSource(`/api/chat/stream/${conversationId}?token=${token}`);
  let currentBubble = null;

  es.onmessage = (e) => {
    const event = JSON.parse(e.data);
    if (event.type === "status") {
      badgeStatus.textContent = event.content;
    } else if (event.type === "chat_token") {
      if (!currentBubble) {
        currentBubble = appendBubble("assistant", "");
      }
      currentBubble.textContent += event.content;
      chatFeed.scrollTop = chatFeed.scrollHeight;
    } else if (event.type === "chat_complete") {
      currentBubble = null;
      if (isAudioEnabled && event.speech_text) {
        speakResponse(event.speech_text);
      }
    }
  };
}

function speakResponse(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  window.speechSynthesis.speak(utterance);
}

btnToggleSound.onclick = () => {
  isAudioEnabled = !isAudioEnabled;
  btnToggleSound.textContent = isAudioEnabled ? "🔊" : "🔇";
  if (!isAudioEnabled && window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
};

async function sendMessage(text) {
  appendBubble("user", text);
  textInput.value = "";
  await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`
    },
    body: JSON.stringify({ conversation_id: conversationId, prompt: text })
  });
}

function appendBubble(role, content) {
  const div = document.createElement("div");
  div.className = `message-bubble ${role}`;
  div.textContent = content;
  chatFeed.appendChild(div);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return div;
}

textInput.oninput = () => {
  btnSend.style.display = textInput.value.trim() ? "block" : "none";
};

btnSend.onclick = () => {
  const val = textInput.value.trim();
  if (val) {
    sendMessage(val);
    btnSend.style.display = "none";
  }
};

textInput.onkeydown = (e) => {
  if (e.key === "Enter" && textInput.value.trim()) {
    sendMessage(textInput.value.trim());
    btnSend.style.display = "none";
  }
};
```

- [ ] **Step 6: Commit**

```bash
git add static/index.html static/style.css static/app.js static/manifest.json static/sw.js
git commit -m "feat: add mobile PWA frontend with voice and chat capabilities"
```

---

### Task 6: Terminal Inspection Drawer (Mobile Ctrl+O)

**Files:**
- Modify: `static/index.html`
- Modify: `static/style.css`
- Modify: `static/app.js`

**Interfaces:**
- Consumes: `terminal_log` events from SSE stream
- Produces: Slide-up monospace terminal drawer with real-time log feed and scroll lock toggle.

- [ ] **Step 1: Add drawer markup to static/index.html**

Add the drawer element before closing `</body>`:

```html
  <!-- Terminal Drawer (Ctrl+O) -->
  <div id="terminal-drawer">
    <div class="terminal-header">
      <span>Terminal Logs (Ctrl+O)</span>
      <div class="terminal-actions">
        <button id="btn-clear-logs" class="btn-icon" title="Clear logs">🗑️</button>
        <button id="btn-close-terminal" class="btn-icon" title="Close">✕</button>
      </div>
    </div>
    <div id="terminal-logs"></div>
  </div>
```

- [ ] **Step 2: Add styling to static/style.css**

Append terminal drawer styles:

```css
/* Terminal Drawer */
#terminal-drawer {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: 60vh;
  background-color: var(--terminal-bg);
  border-top: 2px solid #3b4252;
  display: flex;
  flex-direction: column;
  transform: translateY(100%);
  transition: transform 0.25s ease-out;
  z-index: 50;
}

#terminal-drawer.open {
  transform: translateY(0);
}

.terminal-header {
  height: 40px;
  background: #1a1e24;
  padding: 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 0.85rem;
  color: var(--text-secondary);
}

#terminal-logs {
  flex: 1;
  padding: 12px;
  overflow-y: auto;
  font-family: "Courier New", Courier, monospace;
  font-size: 0.8rem;
  color: #38ef7d;
  line-height: 1.4;
  white-space: pre-wrap;
  word-break: break-all;
}

.terminal-line {
  margin-bottom: 4px;
}
```

- [ ] **Step 3: Wire terminal toggle and event streaming in static/app.js**

Add to `static/app.js`:

```javascript
const terminalDrawer = document.getElementById("terminal-drawer");
const terminalLogs = document.getElementById("terminal-logs");
const btnTerminal = document.getElementById("btn-terminal");
const btnCloseTerminal = document.getElementById("btn-close-terminal");
const btnClearLogs = document.getElementById("btn-clear-logs");

btnTerminal.onclick = () => {
  terminalDrawer.classList.toggle("open");
};

btnCloseTerminal.onclick = () => {
  terminalDrawer.classList.remove("open");
};

btnClearLogs.onclick = () => {
  terminalLogs.innerHTML = "";
};

// Inside connectSSE: handle terminal_log
// In es.onmessage:
// else if (event.type === "terminal_log") {
//   appendTerminalLog(event.content);
// }

function appendTerminalLog(line) {
  const div = document.createElement("div");
  div.className = "terminal-line";
  div.textContent = line;
  terminalLogs.appendChild(div);
  terminalLogs.scrollTop = terminalLogs.scrollHeight;
}
```

- [ ] **Step 4: Commit**

```bash
git add static/index.html static/style.css static/app.js
git commit -m "feat: add slide-up terminal drawer for live command inspection"
```

---

### Task 7: Launcher Script, Tunnel Automation, and QR Code

**Files:**
- Create: `run.sh`

**Interfaces:**
- Consumes: `config.py`, `server.py`, `cloudflared`
- Produces: Executable startup script that boots the server, sets up the tunnel, and renders a terminal QR code.

- [ ] **Step 1: Implement run.sh**

```bash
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
    echo "APP_PIN=$PIN" > .env
    echo "APP_SECRET=$(openssl rand -hex 16)" >> .env
    echo "Created .env with random PIN: $PIN"
fi
source .env

# 4. Start FastAPI server in background
echo "Starting Antigravity PWA server..."
uvicorn server:app --host 127.0.0.1 --port 8000 --log-level warning &
SERVER_PID=$!

trap "kill $SERVER_PID 2>/dev/null || true; killall cloudflared 2>/dev/null || true" EXIT

# 5. Start Cloudflare Tunnel and wait for public URL
echo "Starting Cloudflare quick tunnel..."
$CF tunnel --url http://127.0.0.1:8000 2>&1 | tee /tmp/cf_tunnel.log &
CF_PID=$!

TUNNEL_URL=""
for i in {1..30}; do
    if grep -o "https://[-a-z0-9.]*\.trycloudflare\.com" /tmp/cf_tunnel.log | head -n 1 > /tmp/cf_url.txt; then
        TUNNEL_URL=$(cat /tmp/cf_url.txt)
        if [ -n "$TUNNEL_URL" ]; then
            break
        fi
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
```

- [ ] **Step 2: Make run.sh executable and commit**

```bash
chmod +x run.sh
git add run.sh
git commit -m "feat: add launcher script with automated tunnel and QR code generator"
```

---

### Task 8: End-to-End Verification

**Files:**
- Test: `tests/test_end_to_end.py`

**Interfaces:**
- Consumes: All modules
- Produces: Passing test suite confirming PIN authentication, static asset delivery, and stream dispatching.

- [ ] **Step 1: Write integration test**

```python
# tests/test_end_to_end.py
import pytest
from httpx import AsyncClient, ASGITransport
from server import app
from config import reset_rate_limiter

@pytest.mark.asyncio
async def test_end_to_end_static_and_auth_flow():
    reset_rate_limiter()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Fetch index.html
        resp = await ac.get("/")
        assert resp.status_code == 200
        assert "Antigravity Access" in resp.text
        assert "Terminal Logs (Ctrl+O)" in resp.text

        # 2. Verify PIN
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert auth_resp.status_code == 200
        token = auth_resp.json()["token"]

        # 3. Create conversation
        conv_resp = await ac.post(
            "/api/conversations/new",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert conv_resp.status_code == 200
        conv_id = conv_resp.json()["conversation_id"]
        assert len(conv_id) > 0

        # 4. Post chat turn
        chat_resp = await ac.post(
            "/api/chat",
            headers={"Authorization": f"Bearer {token}"},
            json={"conversation_id": conv_id, "prompt": "Hello test"}
        )
        assert chat_resp.status_code == 200
        assert chat_resp.json()["status"] == "queued"
```

- [ ] **Step 2: Run full test suite**

Run: `pytest -v`  
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_end_to_end.py
git commit -m "test: add end-to-end integration test"
```
