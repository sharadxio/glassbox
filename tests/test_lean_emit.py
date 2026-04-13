"""Tests for lean_emit.py."""
from glassbox.extract import Op
from glassbox.lean_emit import emit_lean
from glassbox.policy import Policy


def test_emit_hello_agent() -> None:
    ops = [
        Op(kind="read", target="./data/input.txt", line=4),
        Op(kind="write", target="./out/result.json", line=5),
    ]
    policy = Policy(
        name="test",
        reads=["./data/input.txt"],
        writes=["./out/result.json"],
        fetches=[],
        calls=[],
    )
    lean = emit_lean(ops, policy)
    assert "import Glassbox.Core" in lean
    assert '.read "./data/input.txt"' in lean
    assert '.write "./out/result.json"' in lean
    assert "theorem agent_safe" in lean
    assert "by decide" in lean
    assert '"./data/input.txt"' in lean  # in policy block


def test_emit_empty_agent() -> None:
    lean = emit_lean([], Policy(name="x", reads=[], writes=[], fetches=[], calls=[]))
    assert "agentOps : List Op := []" in lean
    assert "by decide" in lean


def test_emit_fetch() -> None:
    ops = [Op(kind="fetch", target="https://api.example.com/v1", line=3)]
    policy = Policy(
        name="p",
        reads=[],
        writes=[],
        fetches=["https://api.example.com/v1"],
        calls=[],
    )
    lean = emit_lean(ops, policy)
    assert '.fetch "https://api.example.com/v1"' in lean
    assert '"https://api.example.com/v1"' in lean  # in policy fetches


def test_lean_string_escaping() -> None:
    ops = [Op(kind="read", target='path/with"quote', line=1)]
    policy = Policy(name="p", reads=['path/with"quote'], writes=[], fetches=[], calls=[])
    lean = emit_lean(ops, policy)
    assert r'path/with\"quote' in lean
