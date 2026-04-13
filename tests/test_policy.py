"""Tests for policy.py."""
import textwrap
from pathlib import Path

import pytest

from glassbox.policy import Policy, PolicyParseError, load_policy


def _write_yaml(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "policy.yaml"
    p.write_text(textwrap.dedent(content))
    return p


def test_load_example_policy(tmp_path: Path) -> None:
    p = _write_yaml(
        tmp_path,
        """\
        name: test-policy
        reads:
          - "./data/input.txt"
        writes:
          - "./out/result.json"
        fetches: []
        calls: []
        """,
    )
    pol, raw = load_policy(p)
    assert pol.name == "test-policy"
    assert pol.reads == ["./data/input.txt"]
    assert pol.writes == ["./out/result.json"]
    assert pol.fetches == []
    assert pol.calls == []
    assert "./data/input.txt" in raw


def test_missing_keys_default_to_empty(tmp_path: Path) -> None:
    p = _write_yaml(tmp_path, "name: minimal\n")
    pol, _ = load_policy(p)
    assert pol.reads == []
    assert pol.fetches == []


def test_invalid_yaml(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text(": : :")
    with pytest.raises(PolicyParseError):
        load_policy(p)


def test_non_string_list_item(tmp_path: Path) -> None:
    p = _write_yaml(
        tmp_path,
        """\
        name: bad
        reads:
          - 42
        """,
    )
    with pytest.raises(PolicyParseError, match="must be a string"):
        load_policy(p)
