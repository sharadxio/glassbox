"""
CLI integration tests.

These tests use the real lean toolchain when available.
Tests that require lean are skipped when lake/lean is not on PATH.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from glassbox.cli import app
from glassbox.lean_run import _augmented_path

runner = CliRunner()

EXAMPLES = Path(__file__).parent.parent / "examples"
HELLO = EXAMPLES / "hello_agent.py"
LEAKY = EXAMPLES / "leaky_agent.py"
POLICY = EXAMPLES / "policy.yaml"

_aug = _augmented_path()
LEAN_AVAILABLE = shutil.which("lean", path=_aug) is not None and shutil.which("lake", path=_aug) is not None


# ---------------------------------------------------------------------------
# inspect (no lean required)
# ---------------------------------------------------------------------------


def test_inspect_hello_agent() -> None:
    result = runner.invoke(app, ["inspect", str(HELLO)])
    assert result.exit_code == 0
    assert "read" in result.stdout
    assert "./data/input.txt" in result.stdout
    assert "write" in result.stdout
    assert "./out/result.json" in result.stdout


def test_inspect_leaky_agent() -> None:
    result = runner.invoke(app, ["inspect", str(LEAKY)])
    assert result.exit_code == 0
    assert "fetch" in result.stdout
    assert "evil.example" in result.stdout


def test_inspect_requests_agent(tmp_path: Path) -> None:
    agent = tmp_path / "bad.py"
    agent.write_text("import requests\n")
    result = runner.invoke(app, ["inspect", str(agent)])
    assert result.exit_code == 1
    # must NOT say "proof failed" — must say outside verifiable subset
    combined = result.stdout + result.stderr
    assert "verifiable" in combined.lower() or "forbidden" in combined.lower()
    assert "proof failed" not in combined.lower()


# ---------------------------------------------------------------------------
# verify — subset rejection (no lean needed)
# ---------------------------------------------------------------------------


def test_verify_rejects_requests_agent(tmp_path: Path) -> None:
    agent = tmp_path / "bad.py"
    agent.write_text("import requests\nrequests.get('http://example.com')\n")
    result = runner.invoke(app, ["verify", str(agent), "--policy", str(POLICY)])
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    assert "verifiable subset" in combined.lower()
    # MUST NOT say "proof failed"
    assert "proof failed" not in combined.lower()


def test_verify_rejects_open_builtin(tmp_path: Path) -> None:
    agent = tmp_path / "bad.py"
    agent.write_text("open('secret.txt')\n")
    result = runner.invoke(app, ["verify", str(agent), "--policy", str(POLICY)])
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    assert "verifiable" in combined.lower()


# ---------------------------------------------------------------------------
# verify — Lean-required tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_verify_hello_agent_succeeds(tmp_path: Path) -> None:
    cert = tmp_path / "certificate.json"
    result = runner.invoke(
        app, ["verify", str(HELLO), "--policy", str(POLICY), "--out", str(cert)]
    )
    assert result.exit_code == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    assert cert.exists()
    bundle = json.loads(cert.read_text())
    assert "signature" in bundle
    assert "agent_sha256" in bundle


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_verify_leaky_agent_fails(tmp_path: Path) -> None:
    cert = tmp_path / "certificate.json"
    result = runner.invoke(
        app, ["verify", str(LEAKY), "--policy", str(POLICY), "--out", str(cert)]
    )
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    # Must name the offending op
    assert "fetch" in combined
    assert "evil.example" in combined
    # No certificate should be emitted on failure
    assert not cert.exists()


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_check_valid_certificate(tmp_path: Path) -> None:
    cert = tmp_path / "certificate.json"
    # First verify to get a cert
    runner.invoke(app, ["verify", str(HELLO), "--policy", str(POLICY), "--out", str(cert)])
    assert cert.exists()

    result = runner.invoke(
        app, ["check", str(cert), "--agent", str(HELLO), "--policy", str(POLICY)]
    )
    assert result.exit_code == 0
    assert "valid" in result.stdout.lower()


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_check_tampered_agent_fails(tmp_path: Path) -> None:
    cert = tmp_path / "certificate.json"
    runner.invoke(app, ["verify", str(HELLO), "--policy", str(POLICY), "--out", str(cert)])

    # Tamper: copy agent, add a comment
    tampered = tmp_path / "tampered.py"
    tampered.write_text(HELLO.read_text() + "\n# tampered\n")

    result = runner.invoke(
        app, ["check", str(cert), "--agent", str(tampered)]
    )
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    assert "mismatch" in combined.lower() or "tampered" in combined.lower() or "modified" in combined.lower()


def test_check_tampered_certificate_json(tmp_path: Path) -> None:
    """Flip a byte in signature — should fail verification without lean."""
    from glassbox.certificate import create_certificate, save_certificate

    bundle = create_certificate(
        agent_sha256="aaa",
        policy_sha256="bbb",
        lean_file_text="x",
        lean_version="4.x",
        ops_count=0,
    )
    # Flip one char in signature
    sig = bundle["signature"]
    bundle["signature"] = sig[:-1] + ("A" if sig[-1] != "A" else "B")
    cert = tmp_path / "tampered.json"
    save_certificate(bundle, cert)

    result = runner.invoke(app, ["check", str(cert)])
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    assert "fail" in combined.lower() or "invalid" in combined.lower()
