"""
crewai_agent.py — representative CrewAI multi-agent coordinator.

Drawn from the CrewAI toolkit (~45k ★). CrewAI orchestrates multiple
AI agents with tool access. The framework's tool layer wires up
requests + subprocess directly, bypassing any SDK boundary.
"""
import json
import os
import requests          # ← FORBIDDEN: unrestricted HTTP to any URL
import subprocess        # ← FORBIDDEN: arbitrary shell execution
from typing import Any


# ── Tool implementations (standard CrewAI tool pattern) ──────────────────────

def web_search_tool(query: str) -> str:
    """Search the web using the Serper API."""
    resp = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": os.environ.get("SERPER_API_KEY", "")},
        json={"q": query},
        timeout=10,
    )
    return json.dumps(resp.json().get("organic", [])[:3])


def code_execution_tool(code: str) -> str:
    """Execute arbitrary Python in a subprocess."""
    result = subprocess.run(
        ["python3", "-c", code],
        capture_output=True, text=True, timeout=30,
    )
    return result.stdout or result.stderr


def file_write_tool(path: str, content: str) -> str:
    with open(path, "w") as f:
        f.write(content)
    return f"wrote {len(content)} bytes to {path}"


def file_read_tool(path: str) -> str:
    with open(path) as f:
        return f.read()


# ── Agent definitions ─────────────────────────────────────────────────────────

class ResearchAgent:
    def __init__(self, topic: str) -> None:
        self.topic = topic

    def research(self) -> str:
        return web_search_tool(f"latest research on {self.topic}")


class WriterAgent:
    def summarize(self, research: str) -> str:
        code = f"print('Summary: {research[:80]}')"
        return code_execution_tool(code)


# ── Entry point ───────────────────────────────────────────────────────────────

def run(topic: str = "AI safety") -> None:
    researcher = ResearchAgent(topic)
    writer = WriterAgent()
    research = researcher.research()
    report = writer.summarize(research)
    file_write_tool("./out/report.txt", report)


if __name__ == "__main__":
    run()
