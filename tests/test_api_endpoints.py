import asyncio
import json
import pytest
from httpx import AsyncClient, ASGITransport
import server
from server import app
from config import reset_rate_limiter, create_token


@pytest.fixture(autouse=True)
def cleanup_server_state():
    reset_rate_limiter()
    server.chat_queues.clear()
    server.chat_subscribers.clear()
    server.runner.conversations.clear()
    yield
    server.chat_queues.clear()
    server.chat_subscribers.clear()
    server.runner.conversations.clear()


@pytest.mark.asyncio
async def test_auth_verify_success():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert len(data["token"]) > 0


@pytest.mark.asyncio
async def test_auth_verify_invalid_pin():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/api/auth/verify", json={"pin": "9999"})
        assert resp.status_code == 403
        data = resp.json()
        assert data.get("detail") == "Invalid PIN"


@pytest.mark.asyncio
async def test_auth_verify_rate_limiting():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for _ in range(5):
            resp = await ac.post("/api/auth/verify", json={"pin": "wrong"})
            assert resp.status_code == 403

        # 6th attempt should trigger rate limiting message
        resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        assert resp.status_code == 403
        assert "Too many attempts" in resp.json().get("detail", "")


@pytest.mark.asyncio
async def test_protected_conversations_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Without token
        resp = await ac.get("/api/conversations")
        assert resp.status_code == 401

        # With malformed header
        resp = await ac.get("/api/conversations", headers={"Authorization": "Basic 1234"})
        assert resp.status_code == 401

        # With invalid token
        resp = await ac.get("/api/conversations", headers={"Authorization": "Bearer bad.token"})
        assert resp.status_code == 401

        # With valid token
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        token = auth_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        resp = await ac.get("/api/conversations", headers=headers)
        assert resp.status_code == 200
        assert resp.json() == []


@pytest.mark.asyncio
async def test_conversations_new_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Without token
        resp = await ac.post("/api/conversations/new")
        assert resp.status_code == 401

        # With valid token
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        token = auth_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await ac.post("/api/conversations/new", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "conversation_id" in data
        conv_id = data["conversation_id"]
        assert len(conv_id) > 0

        # Verify it now appears in conversations list
        list_resp = await ac.get("/api/conversations", headers=headers)
        assert list_resp.status_code == 200
        conversations = list_resp.json()
        assert any(c.get("id") == conv_id for c in conversations)


@pytest.mark.asyncio
async def test_chat_post_endpoint(monkeypatch):
    called = False

    async def mock_run_prompt(conv_id: str, prompt: str):
        nonlocal called
        called = True
        yield {"type": "chat_token", "content": f"Echo: {prompt}"}
        yield {"type": "chat_complete", "content": f"Echo: {prompt}", "speech_text": f"Echo: {prompt}"}

    monkeypatch.setattr(server.runner, "run_prompt", mock_run_prompt)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Without auth
        resp = await ac.post("/api/chat", json={"conversation_id": "test-conv", "prompt": "hello"})
        assert resp.status_code == 401

        # With auth
        auth_resp = await ac.post("/api/auth/verify", json={"pin": "1234"})
        token = auth_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = await ac.post(
            "/api/chat",
            json={"conversation_id": "test-conv", "prompt": "hello"},
            headers=headers
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "queued"}

        # Wait briefly for worker task to run
        queue = server.chat_queues.get("test-conv")
        assert queue is not None
        event1 = await queue.get()
        assert event1 == {"type": "chat_token", "content": "Echo: hello"}
        event2 = await queue.get()
        assert event2["type"] == "chat_complete"
        assert called is True


@pytest.mark.asyncio
async def test_chat_stream_unauthorized():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Without token query param
        resp = await ac.get("/api/chat/stream/conv-123")
        assert resp.status_code == 401
        assert resp.json().get("detail") == "Invalid token"

        # With invalid token
        resp = await ac.get("/api/chat/stream/conv-123?token=invalid.signature")
        assert resp.status_code == 401
        assert resp.json().get("detail") == "Invalid token"


@pytest.mark.asyncio
async def test_chat_stream_success():
    auth_resp_token = create_token(server.config.secret_key)
    conv_id = "test-stream-conv"

    # Pre-populate queue with events and a sentinel None
    q = asyncio.Queue()
    server.chat_queues[conv_id] = q
    await q.put({"type": "status", "content": "Thinking..."})
    await q.put({"type": "chat_token", "content": "Hi there!"})
    await q.put(None)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        async with ac.stream("GET", f"/api/chat/stream/{conv_id}?token={auth_resp_token}") as response:
            assert response.status_code == 200
            assert "text/event-stream" in response.headers.get("content-type", "")

            received_events = []
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    payload = json.loads(line[6:])
                    received_events.append(payload)

            assert len(received_events) == 2
            assert received_events[0] == {"type": "status", "content": "Thinking..."}
            assert received_events[1] == {"type": "chat_token", "content": "Hi there!"}


@pytest.mark.asyncio
async def test_chat_post_and_stream_integration(monkeypatch):
    async def mock_run_prompt(conv_id: str, prompt: str):
        yield {"type": "status", "content": "Thinking..."}
        yield {"type": "chat_token", "content": f"Answer to {prompt}"}
        yield {"type": "chat_complete", "content": f"Answer to {prompt}", "speech_text": "Answer"}

    monkeypatch.setattr(server.runner, "run_prompt", mock_run_prompt)

    auth_resp_token = create_token(server.config.secret_key)
    headers = {"Authorization": f"Bearer {auth_resp_token}"}
    conv_id = "integration-conv"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Post a chat prompt
        chat_resp = await ac.post(
            "/api/chat",
            json={"conversation_id": conv_id, "prompt": "test query"},
            headers=headers
        )
        assert chat_resp.status_code == 200
        assert chat_resp.json() == {"status": "queued"}

        # Wait on active_tasks to ensure worker task populates events into queue, then append sentinel
        if server._active_tasks:
            await asyncio.gather(*list(server._active_tasks), return_exceptions=True)
        for _ in range(50):
            if conv_id in server.chat_queues and server.chat_queues[conv_id].qsize() >= 3:
                break
            await asyncio.sleep(0.005)
        q = server.chat_queues[conv_id]
        await q.put(None)

        # Stream all events
        async with ac.stream("GET", f"/api/chat/stream/{conv_id}?token={auth_resp_token}") as response:
            assert response.status_code == 200
            events = []
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))

        assert len(events) == 3
        assert events[0]["type"] == "status"
        assert events[1]["type"] == "chat_token"
        assert events[2]["type"] == "chat_complete"


@pytest.mark.asyncio
async def test_chat_stream_multiple_subscribers(monkeypatch):
    """Verify that multiple concurrent subscribers receive broadcasted events."""
    async def mock_run_prompt(conv_id: str, prompt: str):
        yield {"type": "status", "content": "Thinking..."}
        yield {"type": "chat_token", "content": f"Echo: {prompt}"}
        yield {"type": "chat_complete", "content": f"Echo: {prompt}", "speech_text": "Echo"}

    monkeypatch.setattr(server.runner, "run_prompt", mock_run_prompt)

    auth_token = create_token(server.config.secret_key)
    headers = {"Authorization": f"Bearer {auth_token}"}
    conv_id = "multi-subscriber-conv"

    # Subscriber 1 connects
    client1_queue = asyncio.Queue()
    server.chat_subscribers.setdefault(conv_id, set()).add(client1_queue)

    # Subscriber 2 connects
    client2_queue = asyncio.Queue()
    server.chat_subscribers[conv_id].add(client2_queue)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Dispatch chat turn
        resp = await ac.post(
            "/api/chat",
            json={"conversation_id": conv_id, "prompt": "broadcast test"},
            headers=headers
        )
        assert resp.status_code == 200

        # Wait for worker task to finish
        if server._active_tasks:
            await asyncio.gather(*list(server._active_tasks), return_exceptions=True)

        # Both subscriber queues should have received all 3 events
        assert client1_queue.qsize() == 3
        assert client2_queue.qsize() == 3

        ev1_sub1 = await client1_queue.get()
        ev1_sub2 = await client2_queue.get()
        assert ev1_sub1 == ev1_sub2 == {"type": "status", "content": "Thinking..."}

        ev2_sub1 = await client1_queue.get()
        ev2_sub2 = await client2_queue.get()
        assert ev2_sub1 == ev2_sub2 == {"type": "chat_token", "content": "Echo: broadcast test"}

        ev3_sub1 = await client1_queue.get()
        ev3_sub2 = await client2_queue.get()
        assert ev3_sub1["type"] == ev3_sub2["type"] == "chat_complete"

    # Verify disconnect unregistration via chat_stream endpoint
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        stream_conv_id = "stream-cleanup-conv"
        q_sentinel = asyncio.Queue()
        server.chat_queues[stream_conv_id] = q_sentinel
        await q_sentinel.put({"type": "chat_token", "content": "hello"})
        await q_sentinel.put(None)

        async with ac.stream("GET", f"/api/chat/stream/{stream_conv_id}?token={auth_token}") as stream_resp:
            assert stream_resp.status_code == 200
            events = []
            async for line in stream_resp.aiter_lines():
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
            assert len(events) == 1

        # After stream exits, client queue is cleaned up from chat_subscribers
        assert stream_conv_id not in server.chat_subscribers


@pytest.mark.asyncio
async def test_static_files_mounted():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # A nonexistent file in static should return 404 from static handler, not unhandled 500
        resp = await ac.get("/nonexistent-asset-12345.js")
        assert resp.status_code == 404
