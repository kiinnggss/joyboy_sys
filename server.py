# server.py
import os
import json
import asyncio
from typing import Dict, Optional, Set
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
_active_tasks: Set[asyncio.Task] = set()


class PinRequest(BaseModel):
    pin: str


class ChatRequest(BaseModel):
    conversation_id: str
    prompt: str


async def verify_auth(authorization: Optional[str] = Header(None)) -> bool:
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
        try:
            async for event in runner.run_prompt(req.conversation_id, req.prompt):
                await chat_queues[req.conversation_id].put(event)
        except Exception as e:
            await chat_queues[req.conversation_id].put({"type": "error", "content": str(e)})

    task = asyncio.create_task(worker())
    _active_tasks.add(task)
    task.add_done_callback(_active_tasks.discard)
    return {"status": "queued"}


@app.get("/api/chat/stream/{conversation_id}")
async def chat_stream(conversation_id: str, token: str = ""):
    if not validate_token(token, config.secret_key):
        raise HTTPException(status_code=401, detail="Invalid token")

    if conversation_id not in chat_queues:
        chat_queues[conversation_id] = asyncio.Queue()

    async def event_generator():
        q = chat_queues[conversation_id]
        try:
            while True:
                event = await q.get()
                if event is None:
                    break
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") == "chat_complete":
                    pass
        except asyncio.CancelledError:
            pass

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# Mount static folder for PWA assets if it exists
os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")
