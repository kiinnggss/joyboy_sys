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

        msg_type = str(data.get("type") or data.get("event") or "")

        # Real agy step_update event
        if msg_type == "step_update":
            step_obj = data.get("step_update")
            if isinstance(step_obj, dict):
                thought = str(step_obj.get("thought") or step_obj.get("thinking") or "")
                if thought:
                    return {"type": "terminal_log", "content": f"[Thinking] {thought}"}

                output = str(step_obj.get("output") or "")
                if output:
                    return {"type": "terminal_log", "content": output}

                step_type = str(step_obj.get("step_type") or "")
                tool_info = step_obj.get("tool_info")
                tool_name = str(
                    step_obj.get("tool_name")
                    or (tool_info.get("name") if isinstance(tool_info, dict) else "")
                    or ""
                )
                if tool_name or isinstance(tool_info, dict) or step_type == "tool":
                    params = (
                        (tool_info.get("parameters") or tool_info.get("args"))
                        if isinstance(tool_info, dict)
                        else step_obj.get("args")
                    )
                    if params is None:
                        params = {}
                    return {"type": "terminal_log", "content": f"$ {tool_name} {json.dumps(params)}"}

                content = str(step_obj.get("content") or step_obj.get("text") or step_obj.get("delta") or "")
                if content:
                    return {"type": "chat_token", "content": content}

            return {"type": "terminal_log", "content": raw_line}

        # Real agy result event
        if msg_type == "result":
            res_obj = data.get("result")
            if isinstance(res_obj, dict):
                response = str(res_obj.get("response") or res_obj.get("content") or res_obj.get("text") or "")
                if response:
                    return {"type": "chat_token", "content": response}
            return {"type": "terminal_log", "content": raw_line}

        # Direct mock / stream-json types
        if msg_type in ("text_delta", "token", "content"):
            content = str(data.get("content") or data.get("text") or "")
            return {"type": "chat_token", "content": content}
        elif msg_type in ("tool_call", "command", "bash", "execute"):
            cmd = str(data.get("name") or data.get("command") or "")
            args = data.get("args")
            if args is None:
                args = {}
            return {"type": "terminal_log", "content": f"$ {cmd} {json.dumps(args)}"}
        elif msg_type in ("tool_output", "stdout", "stderr"):
            output = str(data.get("output") or data.get("content") or "")
            return {"type": "terminal_log", "content": output}
        elif msg_type == "thought":
            thought = str(data.get("thought") or data.get("thinking") or "")
            return {"type": "terminal_log", "content": f"[Thinking] {thought}"}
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
        conv = self.conversations.setdefault(conv_id, {"id": conv_id, "history": []})
        conv["history"].append({"role": "user", "content": prompt})

        full_text = []
        yield {"type": "status", "content": "Thinking..."}

        cmd = [
            self.config.agy_binary,
            "--prompt", prompt,
            "--output-format", "stream-json",
            "--continue"
        ]

        process = None
        stderr_task = None
        try:
            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                # Drain stderr concurrently in the background to prevent pipe buffer deadlock
                stderr_task = asyncio.create_task(process.stderr.read())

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
                err = await stderr_task
                if process.returncode != 0:
                    yield {"type": "error", "content": err.decode(errors="replace")}

            except Exception as e:
                yield {"type": "error", "content": str(e)}

            complete_response = "".join(full_text)
            conv["history"].append({"role": "assistant", "content": complete_response})

            speech_text = sanitize_for_speech(complete_response)
            yield {
                "type": "chat_complete",
                "content": complete_response,
                "speech_text": speech_text
            }
            yield {"type": "status", "content": "Idle"}
        finally:
            if stderr_task and not stderr_task.done():
                stderr_task.cancel()
                try:
                    await stderr_task
                except (asyncio.CancelledError, Exception):
                    pass
            if process and process.returncode is None:
                try:
                    process.terminate()
                except ProcessLookupError:
                    pass
                except Exception:
                    pass

    send_prompt = run_prompt
