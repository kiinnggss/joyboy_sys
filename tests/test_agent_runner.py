import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import json
import pytest
from unittest.mock import AsyncMock, patch
from config import AppConfig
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


def test_parse_empty_and_whitespace():
    assert parse_stream_line("") == {"type": "noop", "content": ""}
    assert parse_stream_line("   \n\t") == {"type": "noop", "content": ""}


def test_parse_token_and_content_aliases():
    event_token = parse_stream_line(json.dumps({"type": "token", "content": "chunk1"}))
    assert event_token == {"type": "chat_token", "content": "chunk1"}

    event_content = parse_stream_line(json.dumps({"type": "content", "content": "chunk2"}))
    assert event_content == {"type": "chat_token", "content": "chunk2"}


def test_parse_tool_output_and_thought():
    event_out = parse_stream_line(json.dumps({"type": "tool_output", "output": "output text"}))
    assert event_out == {"type": "terminal_log", "content": "output text"}

    event_stdout = parse_stream_line(json.dumps({"type": "stdout", "output": "stdout text"}))
    assert event_stdout == {"type": "terminal_log", "content": "stdout text"}

    event_stderr = parse_stream_line(json.dumps({"type": "stderr", "output": "stderr text"}))
    assert event_stderr == {"type": "terminal_log", "content": "stderr text"}

    event_thought = parse_stream_line(json.dumps({"type": "thought", "thought": "analyzing request"}))
    assert event_thought == {"type": "terminal_log", "content": "[Thinking] analyzing request"}


def test_parse_tool_call_command_and_bash():
    event_cmd = parse_stream_line(json.dumps({"type": "command", "command": "grep", "args": {"pattern": "foo"}}))
    assert event_cmd["type"] == "terminal_log"
    assert "$ grep" in event_cmd["content"]

    event_bash = parse_stream_line(json.dumps({"type": "bash", "command": "echo hi", "args": {}}))
    assert event_bash["type"] == "terminal_log"
    assert "$ echo hi" in event_bash["content"]


def test_start_conversation():
    cfg = AppConfig(agy_binary="/fake/bin/agy")
    runner = AgentRunner(cfg)
    conv_id = runner.start_conversation()
    assert isinstance(conv_id, str)
    assert len(conv_id) > 0
    assert conv_id in runner.conversations
    assert runner.conversations[conv_id] == {"id": conv_id, "history": []}


@pytest.mark.asyncio
async def test_run_prompt_stream_success():
    cfg = AppConfig(agy_binary="/mock/bin/agy")
    runner = AgentRunner(cfg)
    conv_id = runner.start_conversation()

    lines = [
        json.dumps({"type": "text_delta", "content": "Hello "}).encode() + b"\n",
        b"\n",  # empty line producing noop
        json.dumps({"type": "tool_call", "name": "read_file", "args": {"path": "a.txt"}}).encode() + b"\n",
        json.dumps({"type": "text_delta", "content": "world! Here is `code`."}).encode() + b"\n",
        b"",  # EOF
    ]

    mock_process = AsyncMock()
    mock_process.stdout.readline = AsyncMock(side_effect=lines)
    mock_process.stderr.read = AsyncMock(return_value=b"")
    mock_process.wait = AsyncMock(return_value=0)
    mock_process.returncode = 0

    with patch("asyncio.create_subprocess_exec", return_value=mock_process) as mock_exec:
        events = []
        async for event in runner.run_prompt(conv_id, "test prompt"):
            events.append(event)

        mock_exec.assert_called_once_with(
            "/mock/bin/agy",
            "--prompt",
            "test prompt",
            "--output-format",
            "stream-json",
            "--continue",
            stdout=pytest.importorskip("asyncio").subprocess.PIPE,
            stderr=pytest.importorskip("asyncio").subprocess.PIPE,
        )

    assert events[0] == {"type": "status", "content": "Thinking..."}
    assert events[1] == {"type": "chat_token", "content": "Hello "}
    assert events[2]["type"] == "terminal_log"
    assert "read_file" in events[2]["content"]
    assert events[3] == {"type": "chat_token", "content": "world! Here is `code`."}
    assert events[4] == {
        "type": "chat_complete",
        "content": "Hello world! Here is `code`.",
        "speech_text": "Hello world! Here is code.",
    }
    assert events[5] == {"type": "status", "content": "Idle"}


@pytest.mark.asyncio
async def test_send_prompt_alias():
    cfg = AppConfig(agy_binary="/mock/bin/agy")
    runner = AgentRunner(cfg)
    assert runner.send_prompt == runner.run_prompt


@pytest.mark.asyncio
async def test_run_prompt_process_error():
    cfg = AppConfig(agy_binary="/mock/bin/agy")
    runner = AgentRunner(cfg)
    conv_id = runner.start_conversation()

    mock_process = AsyncMock()
    mock_process.stdout.readline = AsyncMock(side_effect=[b""])
    mock_process.stderr.read = AsyncMock(return_value=b"Something went wrong in agy")
    mock_process.wait = AsyncMock(return_value=1)
    mock_process.returncode = 1

    with patch("asyncio.create_subprocess_exec", return_value=mock_process):
        events = []
        async for event in runner.run_prompt(conv_id, "fail prompt"):
            events.append(event)

    error_events = [e for e in events if e.get("type") == "error"]
    assert len(error_events) == 1
    assert "Something went wrong in agy" in error_events[0]["content"]
    assert events[-1] == {"type": "status", "content": "Idle"}


@pytest.mark.asyncio
async def test_run_prompt_exception_handling():
    cfg = AppConfig(agy_binary="/mock/bin/agy")
    runner = AgentRunner(cfg)
    conv_id = runner.start_conversation()

    with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError("agy binary not found")):
        events = []
        async for event in runner.run_prompt(conv_id, "missing binary prompt"):
            events.append(event)

    error_events = [e for e in events if e.get("type") == "error"]
    assert len(error_events) == 1
    assert "agy binary not found" in error_events[0]["content"]
    assert events[-2]["type"] == "chat_complete"
    assert events[-1] == {"type": "status", "content": "Idle"}
