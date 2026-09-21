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
        if not isinstance(data, dict):
            return {"type": "terminal_log", "content": raw_line}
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

    send_prompt = run_prompt
