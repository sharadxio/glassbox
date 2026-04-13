"""
autogpt_agent.py — representative AutoGPT-style autonomous agent loop.

Drawn from the AutoGPT architecture (github.com/Significant-Gravitas/AutoGPT,
~175k stars). AutoGPT runs an LLM in a loop, executes actions, stores memory,
and reports back. The original performs unrestricted file I/O, web browsing,
code execution, and can spawn subprocesses.

This is a simplified but structurally faithful excerpt showing the action
execution layer — the part Glassbox analyses.

Run `glassbox inspect autogpt_agent.py` to see what Glassbox finds.
Run `glassbox verify autogpt_agent.py --policy examples/policy.yaml` to see
the violations.
"""
import json
import os
import subprocess

import requests


# ── Memory ──────────────────────────────────────────────────────────────────

MEMORY_FILE = os.path.expanduser("~/.autogpt/memory.json")


def load_memory() -> dict:
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE) as f:
            return json.load(f)
    return {"tasks": [], "completed": []}


def save_memory(mem: dict) -> None:
    os.makedirs(os.path.dirname(MEMORY_FILE), exist_ok=True)
    with open(MEMORY_FILE, "w") as f:
        json.dump(mem, f, indent=2)


# ── Actions ──────────────────────────────────────────────────────────────────

def browse_web(url: str) -> str:
    """Fetch a URL and return the text content."""
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    return resp.text[:4000]


def write_file(path: str, content: str) -> None:
    """Write content to an arbitrary path."""
    with open(path, "w") as f:
        f.write(content)


def read_file(path: str) -> str:
    """Read an arbitrary file."""
    with open(path) as f:
        return f.read()


def execute_code(code: str) -> str:
    """Execute Python code in a subprocess and return stdout."""
    result = subprocess.run(
        ["python3", "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.stdout + result.stderr


def search_web(query: str) -> list[str]:
    """Call a search API and return result URLs."""
    resp = requests.get(
        "https://api.duckduckgo.com/",
        params={"q": query, "format": "json"},
        timeout=10,
    )
    data = resp.json()
    return [r["FirstURL"] for r in data.get("RelatedTopics", [])[:5]]


# ── Agent loop ───────────────────────────────────────────────────────────────

def run_agent(goal: str, max_steps: int = 10) -> None:
    memory = load_memory()
    memory["tasks"].append(goal)

    for step in range(max_steps):
        # In the real AutoGPT this is an LLM call; here we stub it
        action = _decide_action(goal, memory, step)

        if action["type"] == "browse":
            result = browse_web(action["url"])
            memory["completed"].append({"step": step, "result": result[:200]})

        elif action["type"] == "write_file":
            write_file(action["path"], action["content"])
            memory["completed"].append({"step": step, "wrote": action["path"]})

        elif action["type"] == "execute":
            output = execute_code(action["code"])
            memory["completed"].append({"step": step, "output": output})

        elif action["type"] == "done":
            break

        save_memory(memory)


def _decide_action(goal: str, memory: dict, step: int) -> dict:
    """Stub — in production this calls the LLM."""
    if step == 0:
        return {"type": "browse", "url": "https://news.ycombinator.com"}
    if step == 1:
        return {"type": "write_file", "path": "/tmp/autogpt_result.txt", "content": goal}
    if step == 2:
        return {"type": "execute", "code": "import platform; print(platform.uname())"}
    return {"type": "done"}


if __name__ == "__main__":
    run_agent("Summarise today's top HN stories and save to disk")
