"""
glassbox_sdk — capability SDK for verifiable agents.

Agents import ONLY from this module for all I/O.  Any other import that
performs I/O (open, requests, socket, subprocess, …) will cause glassbox
to reject the agent as outside the verifiable subset.

At runtime the SDK records calls to an in-memory log.  The log is used by
tests and introspection; it plays no role in the Lean proof.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Resource:
    path: str

    def __str__(self) -> str:
        return self.path


@dataclass(frozen=True)
class Url:
    href: str

    def __str__(self) -> str:
        return self.href


@dataclass(frozen=True)
class ToolId:
    name: str

    def __str__(self) -> str:
        return self.name


# ---------------------------------------------------------------------------
# In-memory call log (per-process; reset between test runs via reset_log())
# ---------------------------------------------------------------------------


@dataclass
class _LogEntry:
    op: str          # "read" | "write" | "fetch" | "call"
    target: str
    result: Any


_log: list[_LogEntry] = []


def get_log() -> list[_LogEntry]:
    """Return a snapshot of calls made so far."""
    return list(_log)


def reset_log() -> None:
    """Clear the in-memory log (useful between tests)."""
    _log.clear()


# ---------------------------------------------------------------------------
# SDK functions — the ONLY approved I/O surface
# ---------------------------------------------------------------------------


def read(resource: Resource) -> bytes:
    """Read a resource.  Returns bytes; real impl would open a file."""
    _log.append(_LogEntry("read", str(resource), None))
    return b""


def write(resource: Resource, data: bytes) -> None:
    """Write data to a resource."""
    _log.append(_LogEntry("write", str(resource), None))


def fetch(url: Url) -> bytes:
    """Fetch a URL.  Returns bytes; real impl would use an allowlisted HTTP client."""
    _log.append(_LogEntry("fetch", str(url), None))
    return b""


def call_tool(tool: ToolId, args: dict[str, Any]) -> Any:
    """Invoke a sub-agent tool."""
    _log.append(_LogEntry("call", str(tool), None))
    return None
