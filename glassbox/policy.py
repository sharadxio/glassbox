"""
policy.py — parse a YAML capability policy into a typed dataclass.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Policy:
    name: str
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    fetches: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)

    def sha256(self, raw_yaml: str) -> str:
        return hashlib.sha256(raw_yaml.encode()).hexdigest()


class PolicyParseError(Exception):
    pass


def load_policy(path: Path) -> tuple[Policy, str]:
    """Load a YAML policy file.  Returns (Policy, raw_yaml_text)."""
    raw = path.read_text()
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise PolicyParseError(f"YAML parse error in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise PolicyParseError(f"{path}: expected a YAML mapping at top level")

    name = data.get("name", path.stem)
    if not isinstance(name, str):
        raise PolicyParseError(f"{path}: 'name' must be a string")

    def _str_list(key: str) -> list[str]:
        val = data.get(key, [])
        if not isinstance(val, list):
            raise PolicyParseError(f"{path}: '{key}' must be a list")
        for item in val:
            if not isinstance(item, str):
                raise PolicyParseError(f"{path}: each item in '{key}' must be a string")
        return val  # type: ignore[return-value]

    return Policy(
        name=name,
        reads=_str_list("reads"),
        writes=_str_list("writes"),
        fetches=_str_list("fetches"),
        calls=_str_list("calls"),
    ), raw
