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


def test_launcher_env_export_and_sourcing():
    content = RUN_SH.read_text(encoding="utf-8")
    assert "export APP_PIN=" in content, "Generated .env must use export for APP_PIN"
    assert "export APP_SECRET=" in content, "Generated .env must use export for APP_SECRET"
    assert "set -a" in content, "run.sh must enable allexport (set -a) before sourcing .env"
    assert "source .env" in content
    assert "set +a" in content, "run.sh must disable allexport (set +a) after sourcing .env"


def test_launcher_trap_installed_before_child_processes():
    content = RUN_SH.read_text(encoding="utf-8")

    # Safe PID cleanup trap handler
    assert "SERVER_PID=" in content
    assert "CF_PID=" in content
    assert "trap 'kill $SERVER_PID 2>/dev/null || true; kill $CF_PID 2>/dev/null || true; rm -f \"$CF_LOG\"' EXIT INT TERM" in content

    # Verify trap is registered BEFORE starting background processes
    trap_idx = content.find("trap ")
    server_idx = content.find("uvicorn server:app")
    cf_idx = content.find("$CF tunnel")

    assert trap_idx != -1, "trap statement not found in run.sh"
    assert server_idx != -1, "uvicorn server:app not found in run.sh"
    assert cf_idx != -1, "$CF tunnel not found in run.sh"
    assert trap_idx < server_idx, "trap must be installed before starting uvicorn server"
    assert server_idx < cf_idx, "uvicorn server must be started before tunnel"


def test_launcher_tunnel_redirection_and_mktemp():
    content = RUN_SH.read_text(encoding="utf-8")

    # Mktemp usage and cleanup
    assert "CF_LOG=$(mktemp /tmp/cf_tunnel_XXXXXX.log)" in content
    assert 'rm -f "$CF_LOG"' in content

    # Direct redirection without tee (to avoid CF_PID capturing tee instead of cloudflared)
    assert '> "$CF_LOG" 2>&1 &' in content
    assert "| tee" not in content, "tunnel output must not be piped through tee to prevent PID capture bug"


def test_launcher_qr_and_wait():
    content = RUN_SH.read_text(encoding="utf-8")
    assert "qrcode.QRCode()" in content
    assert "qr.print_ascii(invert=True)" in content
    assert "wait $SERVER_PID" in content


def test_launcher_trap_terminates_child_processes_and_cleans_log():
    script = """
    SERVER_PID=""
    CF_PID=""
    CF_LOG=$(mktemp /tmp/cf_test_XXXXXX.log)
    echo "tunnel output" > "$CF_LOG"
    trap 'kill $SERVER_PID 2>/dev/null || true; kill $CF_PID 2>/dev/null || true; rm -f "$CF_LOG"' EXIT INT TERM

    sleep 30 &
    SERVER_PID=$!
    sleep 30 &
    CF_PID=$!
    echo "$SERVER_PID $CF_PID $CF_LOG"
    exit 0
    """
    res = subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        check=True,
    )
    tokens = res.stdout.strip().split()
    assert len(tokens) == 3
    server_pid, cf_pid, cf_log = tokens

    # Verify both PIDs are terminated
    check_server = subprocess.run(["ps", "-p", server_pid], capture_output=True)
    check_cf = subprocess.run(["ps", "-p", cf_pid], capture_output=True)
    assert check_server.returncode != 0, f"SERVER_PID {server_pid} was not killed"
    assert check_cf.returncode != 0, f"CF_PID {cf_pid} was not killed"

    # Verify log file was deleted
    assert not Path(cf_log).exists(), f"CF_LOG {cf_log} was not cleaned up"
