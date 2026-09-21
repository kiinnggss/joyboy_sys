import asyncio
import json
import pytest
from httpx import AsyncClient, ASGITransport
import server
from server import app
from config import reset_rate_limiter


@pytest.fixture(autouse=True)
def cleanup_server_state(monkeypatch):
    reset_rate_limiter()
    server.chat_queues.clear()
    server.chat_subscribers.clear()
    server.runner.conversations.clear()

    async def default_mock_run_prompt(conv_id: str, prompt: str):
        yield {"type": "status", "content": "Thinking..."}
        yield {"type": "chat_token", "content": f"Echo: {prompt}"}
        yield {"type": "chat_complete", "content": f"Echo: {prompt}", "speech_text": "Echo"}
        yield {"type": "status", "content": "Idle"}

    monkeypatch.setattr(server.runner, "run_prompt", default_mock_run_prompt)
    yield
    server.chat_queues.clear()
    server.chat_subscribers.clear()
    server.runner.conversations.clear()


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


@pytest.mark.asyncio
async def test_end_to_end_full_flow_with_sse_streaming(monkeypatch):
    """
    Verifies the complete end-to-end flow from asset loading to PIN auth,
    conversation creation, prompt queuing, and SSE streaming with terminal logs.
    """
    async def mock_run_prompt(conv_id: str, prompt: str):
        yield {"type": "status", "content": "Thinking..."}
        yield {
            "type": "terminal_log",
            "content": {"command": "ls -la", "output": "total 42\nfile.txt"}
        }
        yield {"type": "chat_token", "content": f"Answer to: {prompt}"}
        yield {
            "type": "chat_complete",
            "content": f"Answer to: {prompt}",
            "speech_text": "Answer"
        }

    monkeypatch.setattr(server.runner, "run_prompt", mock_run_prompt)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Static assets check
        static_resp = await ac.get("/")
        assert static_resp.status_code == 200
        manifest_resp = await ac.get("/manifest.json")
        assert manifest_resp.status_code == 200
        app_js_resp = await ac.get("/app.js")
        assert app_js_resp.status_code == 200

        # 2. Unauthenticated attempt fails
        unauth_resp = await ac.get("/api/conversations")
        assert unauth_resp.status_code == 401

        # 3. PIN Authentication
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert auth_resp.status_code == 200
        token = auth_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 4. Create conversation
        conv_resp = await ac.post("/api/conversations/new", headers=headers)
        assert conv_resp.status_code == 200
        conv_id = conv_resp.json()["conversation_id"]

        # Verify conversation in list
        list_resp = await ac.get("/api/conversations", headers=headers)
        assert list_resp.status_code == 200
        assert any(c.get("id") == conv_id for c in list_resp.json())

        # 5. Dispatch prompt
        chat_resp = await ac.post(
            "/api/chat",
            headers=headers,
            json={"conversation_id": conv_id, "prompt": "Check server status"}
        )
        assert chat_resp.status_code == 200
        assert chat_resp.json()["status"] == "queued"

        # Wait on server._active_tasks and poll queue to ensure worker task finishes before enqueuing sentinel
        if server._active_tasks:
            await asyncio.gather(*list(server._active_tasks), return_exceptions=True)
        for _ in range(50):
            if conv_id in server.chat_queues and server.chat_queues[conv_id].qsize() >= 4:
                break
            await asyncio.sleep(0.005)
        q = server.chat_queues[conv_id]
        # Append sentinel None so the SSE stream generator exits cleanly
        await q.put(None)

        # 6. Stream SSE events
        async with ac.stream("GET", f"/api/chat/stream/{conv_id}?token={token}") as stream_resp:
            assert stream_resp.status_code == 200
            assert "text/event-stream" in stream_resp.headers.get("content-type", "")

            received_events = []
            async for line in stream_resp.aiter_lines():
                if line.startswith("data: "):
                    payload = json.loads(line[6:])
                    received_events.append(payload)

        # Validate streamed event sequence
        assert len(received_events) == 4
        assert received_events[0]["type"] == "status"
        assert received_events[0]["content"] == "Thinking..."

        assert received_events[1]["type"] == "terminal_log"
        assert received_events[1]["content"]["command"] == "ls -la"

        assert received_events[2]["type"] == "chat_token"
        assert received_events[2]["content"] == "Answer to: Check server status"

        assert received_events[3]["type"] == "chat_complete"
        assert received_events[3]["speech_text"] == "Answer"


@pytest.mark.asyncio
async def test_end_to_end_invalid_pin_rejection_and_rate_limit():
    """
    Verifies that invalid PINs are rejected with 403 and rate limiting kicks in after 5 attempts.
    """
    reset_rate_limiter()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for _ in range(5):
            fail_resp = await ac.post("/api/auth/verify", json={"pin": "0000"})
            assert fail_resp.status_code == 403
            assert fail_resp.json()["detail"] == "Invalid PIN"

        rate_limited_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert rate_limited_resp.status_code == 403
        assert "Too many attempts" in rate_limited_resp.json()["detail"]

        # Reset rate limiter allows immediate unlock
        reset_rate_limiter()
        ok_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert ok_resp.status_code == 200
        assert "token" in ok_resp.json()
