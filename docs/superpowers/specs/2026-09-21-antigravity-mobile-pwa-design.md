# Antigravity Mobile PWA Design

**Date:** 2026-09-21  
**Status:** Approved  
**Topic:** Mobile voice and text companion app for Google Antigravity

---

## 1. Goal and Scope

This system enables a user to talk to and command Google Antigravity running on a Linux machine directly from their mobile phone over the internet.

Key capabilities:
- **Two-way voice communication:** The phone records speech commands via browser speech recognition and speaks back agent answers using browser speech synthesis.
- **Text chat and markdown:** Full support for typing prompts, viewing formatted markdown, and reading code snippets.
- **Terminal inspection drawer:** A dedicated mobile equivalent to CLI `Ctrl+O` that displays real-time tool commands, shell executions, and process logs in a slide-up console.
- **Universal internet reachability:** Uses an automatic Cloudflare quick tunnel to provide genuine HTTPS with valid certificates, satisfying mobile browser microphone permission requirements without opening firewall ports.
- **PIN passcode security:** An access gate requiring a PIN on first load, issuing an HMAC bearer token saved in phone browser storage.
- **Zero-build PWA:** Vanilla HTML5, CSS, and JavaScript with a service worker and manifest for native home screen installation.

---

## 2. Architecture Overview

```
[Mobile Phone (Safari / Chrome PWA)]
   │  - Voice Input (Web Speech API)
   │  - Voice Output (SpeechSynthesis)
   │  - Text Input & Markdown Feed
   │  - Terminal Log Drawer (Ctrl+O)
   │
   ▼ HTTPS / WSS (over Internet)
[Cloudflare Quick Tunnel (cloudflared)]
   │
   ▼ HTTP localhost:8000
[FastAPI Server (Linux Host)]
   │  - Auth verification & session tokens
   │  - Static PWA asset hosting
   │  - SSE stream router
   │
   ▼ Process IPC (stream-json)
[Google Antigravity Runtime (agy)]
```

---

## 3. System Components

### 3.1 Backend Server (`server.py`)

A Python FastAPI server managing client authentication, session state, and Antigravity execution.

**Endpoints:**
- `POST /api/auth/verify`: Accepts `{ "pin": "..." }`. Validates against the configured PIN. Enforces a lockout after 5 failed attempts within 60 seconds. Returns `{ "token": "..." }`.
- `GET /api/conversations`: Returns a list of available conversation session IDs and timestamps.
- `POST /api/conversations/new`: Generates a fresh session ID.
- `POST /api/chat`: Accepts `{ "prompt": "...", "conversation_id": "..." }`. Dispatches the turn to Antigravity.
- `GET /api/chat/stream/{conversation_id}`: An SSE endpoint. Streams events with distinct types:
  - `chat_token`: Delta text of the assistant response.
  - `chat_complete`: Final response payload with speech-sanitized plain text.
  - `terminal_log`: Raw command execution lines, stdout/stderr, and tool parameters.
  - `status`: Lifecycle updates ("Thinking", "Running command", "Idle").
  - `error`: Subprocess or permission errors.
- `GET /`: Serves the single-page PWA application and static assets.

### 3.2 Antigravity Process Runner (`agent_runner.py`)

Manages the background execution of `agy`.
- Executes `agy` using `asyncio.subprocess` with `--input-format stream-json` and `--output-format stream-json`.
- Maintains the conversation ID across multiple turns so context is preserved.
- Parses NDJSON lines emitted by `agy` and translates them into SSE events.
- Filters code blocks and formatting symbols from the response to generate clean text for the voice synthesizer.

### 3.3 Tunnel and Launch Manager (`run.sh`)

Automates starting the service with zero manual configuration.
- Checks dependencies (`python3`, `cloudflared`, `agy`).
- Reads or generates a random 4-digit PIN in `.env`.
- Spawns the FastAPI backend on port 8000.
- Spawns `cloudflared tunnel --url http://127.0.0.1:8000`.
- Scrapes the assigned `https://*.trycloudflare.com` URL.
- Prints the URL and displays an ASCII QR code in the terminal for instant phone camera scanning.

### 3.4 Mobile PWA Client (`static/`)

Built with HTML5, modern CSS, and vanilla JavaScript without bundlers or npm dependencies.
- **Security gate:** Modal PIN pad overlay. Submits PIN to `/api/auth/verify`. Caches the bearer token in `localStorage`.
- **Top bar:**
  - Status indicator (Connected, Thinking, Running, Error).
  - Audio toggle (Mute / Unmute spoken replies).
  - Terminal button (`Terminal / Ctrl+O`) with active command pulse dot.
  - New chat session button.
- **Chat feed:** Displays messages in chronologically ordered bubbles. Renders markdown code blocks with copy buttons.
- **Terminal drawer:** Slide-up full-height panel with monospace font, displaying raw bash commands and execution output. Includes auto-scroll with manual scroll pause.
- **Voice controller:**
  - Microphone button with recording state animation.
  - Captures voice using `webkitSpeechRecognition` or `SpeechRecognition`.
  - Displays a live transcription preview banner while speaking.
  - Submits the query upon button tap or speech silence.
  - Reads back completed responses using `window.speechSynthesis.speak()`.

---

## 4. Data Flow

### Voice Turn Workflow
1. User taps the microphone button on their phone and speaks.
2. The browser captures microphone audio and transcribes it locally in real time.
3. The user taps stop (or pauses), and the client sends `POST /api/chat` with `{ "prompt": "...", "conversation_id": "..." }`.
4. The backend writes the query to the `agy` process stream.
5. As `agy` executes:
   - Tool calls and command output are broadcast via SSE as `terminal_log` events. The mobile terminal drawer appends these lines live.
   - Text response tokens are broadcast as `chat_token` events, updating the active message bubble.
6. When `agy` finishes, the backend sends `chat_complete` with a sanitized text string.
7. The mobile browser invokes `window.speechSynthesis` to speak the sanitized text aloud through the phone speaker.

---

## 5. Security and Access Control

1. **Encrypted transport:** All mobile communication travels through Cloudflare's TLS edge, providing valid certificates to satisfy mobile browser media security.
2. **PIN gate:** Access to all API endpoints and streams requires a bearer token signed with an HMAC secret.
3. **Local isolation:** The backend binds strictly to `127.0.0.1:8000`. Only the authenticated Cloudflare tunnel connects to it.
4. **Rate limiting:** 5 failed PIN attempts trigger a 60-second cool-down period.

---

## 6. Error Handling

- **Tunnel disconnection:** If the network disconnects, the mobile PWA indicates connection status and reconnects with exponential backoff.
- **Microphone denial:** If the browser denies microphone access, an alert guides the user while keeping the text input fully functional.
- **Subprocess failures:** If `agy` exits with an error code, the backend sends an `error` SSE event, rendering an error alert in the chat feed and details in the terminal drawer.

---

## 7. Verification Plan

1. **Unit tests:**
   - Test PIN verification, rate limiting, and token creation with `pytest` and `httpx`.
   - Test the speech sanitizer with sample markdown containing code blocks, backticks, and URLs.
2. **Mock runner tests:**
   - Test the SSE streaming pipeline against a mock agent process to verify proper event formatting.
3. **End-to-end local test:**
   - Launch the FastAPI server locally.
   - Run a test conversation through the web interface using `curl` and a headless browser check.
4. **Tunnel and mobile check:**
   - Run `run.sh` to start the tunnel, verify the QR code output, and confirm connection from mobile browser.
