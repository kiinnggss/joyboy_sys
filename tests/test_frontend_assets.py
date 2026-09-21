# tests/test_frontend_assets.py
import json
import pytest
from httpx import AsyncClient, ASGITransport

from server import app


@pytest.mark.asyncio
async def test_get_root_index_html():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/html" in content_type
        text = resp.text
        assert "<!DOCTYPE html>" in text
        assert "<title>Antigravity Mobile</title>" in text
        assert 'id="pin-overlay"' in text
        assert 'id="chat-feed"' in text
        assert 'id="bottom-dock"' in text
        assert 'src="/app.js"' in text
        # Apple PWA meta tags
        assert 'name="apple-mobile-web-app-capable"' in text
        assert 'rel="apple-touch-icon"' in text
        # Terminal drawer (Ctrl+O)
        assert 'id="terminal-drawer"' in text
        assert 'class="terminal-header"' in text
        assert 'id="btn-clear-logs"' in text
        assert 'id="btn-close-terminal"' in text
        assert 'id="terminal-logs"' in text
        assert "Terminal Logs (Ctrl+O)" in text


@pytest.mark.asyncio
async def test_get_style_css():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/style.css")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "text/css" in content_type
        css = resp.text
        assert "--accent-color" in css
        assert "#chat-feed" in css
        assert ".message-bubble" in css
        # Terminal drawer styles
        assert "#terminal-drawer" in css
        assert "#terminal-drawer.open" in css
        assert ".terminal-header" in css
        assert "#terminal-logs" in css
        assert ".terminal-line" in css


@pytest.mark.asyncio
async def test_get_app_js():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/app.js")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "javascript" in content_type
        js = resp.text
        assert "btnSubmitPin" in js
        assert "EventSource" in js
        assert "sendMessage" in js
        assert "setupSpeechRecognition" in js
        # Authentication recovery & new chat & transcript tracking
        assert "handleAuthFailure" in js
        assert "btnNewChat" in js
        assert "spokenTranscript" in js
        # Terminal drawer controls & SSE log handling
        assert "terminalDrawer" in js
        assert "terminalLogs" in js
        assert "btnTerminal" in js
        assert "btnCloseTerminal" in js
        assert "btnClearLogs" in js
        assert "terminal_log" in js
        assert "appendTerminalLog" in js
        # DOM capping & Ctrl+O shortcut
        assert "childElementCount" in js
        assert "removeChild" in js
        assert "ctrlKey" in js
        assert "metaKey" in js


@pytest.mark.asyncio
async def test_get_manifest_json():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/manifest.json")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "application/json" in content_type
        data = resp.json()
        assert data["name"] == "Antigravity Assistant"
        assert data["short_name"] == "Antigravity"
        assert data["display"] == "standalone"
        assert len(data["icons"]) > 0
        assert data["icons"][0]["src"] == "icon-192.png"


@pytest.mark.asyncio
async def test_get_sw_js():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/sw.js")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "javascript" in content_type
        js = resp.text
        assert "CACHE_NAME" in js
        assert "caches.open" in js
        assert "install" in js
        assert "fetch" in js
        assert "/icon-192.png" in js


@pytest.mark.asyncio
async def test_get_icon_png():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/icon-192.png")
        assert resp.status_code == 200
        content_type = resp.headers.get("content-type", "")
        assert "image/png" in content_type
        # Verify valid PNG header
        assert resp.content.startswith(b"\x89PNG\r\n\x1a\n")
