# tests/test_launcher.py
import os
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RUN_SH = ROOT_DIR / "run.sh"


def test_launcher_file_exists_and_is_executable():
    assert RUN_SH.exists(), "run.sh must exist in the root repository directory"
    assert RUN_SH.is_file(), "run.sh must be a file"
    assert os.access(RUN_SH, os.X_OK), "run.sh must have executable permissions"


def test_launcher_bash_syntax_check():
    result = subprocess.run(
        ["bash", "-n", str(RUN_SH)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"bash syntax check failed: {result.stderr}"
    assert result.stderr == ""


def test_launcher_content_and_trap_handlers():
    content = RUN_SH.read_text(encoding="utf-8")

    # Shebang and basic directory setup
    assert content.startswith("#!/usr/bin/env bash")
    assert "set -e" in content
    assert 'DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"' in content

    # Python virtual environment & dependencies
    assert '.venv' in content
    assert 'requirements.txt' in content
    assert 'qrcode' in content

    # Cloudflared resolution / download
    assert 'cloudflared' in content
    assert 'CLOUDFLARED_BIN="$HOME/.local/bin/cloudflared"' in content
    assert '$CF tunnel --url http://127.0.0.1:8000' in content

    # PIN and secret generation
    assert 'APP_PIN' in content
    assert 'APP_SECRET' in content
    assert '.env' in content

    # Server execution & port binding
    assert 'uvicorn server:app --host 127.0.0.1 --port 8000' in content
    assert 'SERVER_PID=$!' in content
    assert 'CF_PID=$!' in content

    # Safe PID cleanup in trap handler
    expected_trap = 'kill $SERVER_PID 2>/dev/null || true; kill $CF_PID 2>/dev/null || true'
    assert expected_trap in content
    assert f'trap "{expected_trap}" EXIT' in content

    # Terminal ASCII QR code display
    assert 'qrcode.QRCode()' in content
    assert 'qr.print_ascii(invert=True)' in content
    assert 'wait $SERVER_PID' in content


def test_launcher_trap_terminates_child_processes():
    # Test that the trap expression terminates background processes on script exit
    script = """
    sleep 30 &
    SERVER_PID=$!
    sleep 30 &
    CF_PID=$!
    trap "kill $SERVER_PID 2>/dev/null || true; kill $CF_PID 2>/dev/null || true" EXIT
    echo "$SERVER_PID $CF_PID"
    exit 0
    """
    res = subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        check=True,
    )
    pids = res.stdout.strip().split()
    assert len(pids) == 2
    server_pid, cf_pid = pids

    # Verify both PIDs are terminated
    check_server = subprocess.run(["ps", "-p", server_pid], capture_output=True)
    check_cf = subprocess.run(["ps", "-p", cf_pid], capture_output=True)
    assert check_server.returncode != 0, f"SERVER_PID {server_pid} was not killed"
    assert check_cf.returncode != 0, f"CF_PID {cf_pid} was not killed"
