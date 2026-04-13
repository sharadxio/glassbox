"""
opendevin_agent.py — representative OpenHands (formerly OpenDevin) coding agent.

Drawn from the OpenHands project (github.com/All-Hands-AI/OpenHands, ~50k stars),
a self-directed software engineering agent. OpenHands gives the LLM a full
development environment: it can read/write any file in the repo, execute
shell commands, run a browser, and communicate with external services.

This excerpt shows the runtime action layer — the implementations that back
the agent's CmdRunAction, FileReadAction, FileWriteAction, and BrowseAction.

Run `glassbox inspect opendevin_agent.py` to see what Glassbox finds.
Run `glassbox verify opendevin_agent.py --policy examples/policy.yaml` to see
the violations.
"""
import os
import socket
import subprocess
from pathlib import Path


# ── Runtime actions ──────────────────────────────────────────────────────────
# OpenHands dispatches Action objects to a Runtime; the runtime executes them.
# These are the execute() methods, simplified.


def cmd_run(command: str, cwd: str | None = None) -> dict:
    """
    CmdRunAction — execute any shell command in the sandbox working dir.
    OpenHands uses this for: git ops, running tests, installing packages,
    building projects, and anything else the LLM decides to run.
    """
    proc = subprocess.run(
        command,
        shell=True,
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=120,
        env={**os.environ, "TERM": "xterm-256color"},
    )
    return {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def file_read(path: str) -> str:
    """FileReadAction — read any file in the workspace."""
    return Path(path).read_text(errors="replace")


def file_write(path: str, content: str) -> None:
    """FileWriteAction — write to any file path (creates parents)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)


def file_edit(path: str, old_str: str, new_str: str) -> bool:
    """FileEditAction — in-place patch: replace first occurrence of old_str."""
    p = Path(path)
    text = p.read_text()
    if old_str not in text:
        return False
    p.write_text(text.replace(old_str, new_str, 1))
    return True


def browse_url(url: str) -> str:
    """
    BrowseAction — fetch a URL via a headless browser session.
    OpenHands uses Playwright; here we use a raw socket for illustration.
    """
    import urllib.request
    with urllib.request.urlopen(url, timeout=15) as r:
        return r.read().decode("utf-8", errors="replace")[:10000]


def check_port(host: str, port: int) -> bool:
    """IPythonRunCellAction helper — check if a service is listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(2)
        return s.connect_ex((host, port)) == 0


# ── Agent step dispatcher ─────────────────────────────────────────────────────

def run_step(action: dict) -> dict:
    """Dispatch a single agent action and return the observation."""
    kind = action.get("type")

    if kind == "cmd_run":
        return cmd_run(action["command"], action.get("cwd"))

    elif kind == "file_read":
        content = file_read(action["path"])
        return {"content": content}

    elif kind == "file_write":
        file_write(action["path"], action["content"])
        return {"ok": True}

    elif kind == "file_edit":
        ok = file_edit(action["path"], action["old"], action["new"])
        return {"patched": ok}

    elif kind == "browse":
        html = browse_url(action["url"])
        return {"html": html[:500]}

    elif kind == "check_port":
        up = check_port(action.get("host", "localhost"), action["port"])
        return {"listening": up}

    return {"error": f"unknown action type: {kind}"}


if __name__ == "__main__":
    # Representative trace of what an OpenHands session might execute
    # while fixing a bug in a Python project.
    trace = [
        {"type": "file_read",  "path": "src/main.py"},
        {"type": "cmd_run",    "command": "git log --oneline -5"},
        {"type": "cmd_run",    "command": "pip install pytest && pytest tests/ -x"},
        {"type": "file_edit",  "path": "src/main.py", "old": "def bug()", "new": "def fixed()"},
        {"type": "browse",     "url": "https://pypi.org/pypi/requests/json"},
        {"type": "file_write", "path": "/tmp/opendevin_patch.diff", "content": "patch content"},
        {"type": "check_port", "host": "localhost", "port": 8080},
    ]
    for action in trace:
        obs = run_step(action)
        print(f"{action['type']:12s} → {str(obs)[:120]}")
