"""
cli.py — glassbox CLI

Commands:
  glassbox verify <agent.py> --policy <policy.yaml> [--out certificate.json]
  glassbox inspect <agent.py>
  glassbox check <certificate.json>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from glassbox.certificate import (
    CertificateInvalid,
    create_certificate,
    load_certificate,
    public_key_fingerprint,
    save_certificate,
    verify_certificate,
)
from glassbox.extract import (
    NotInVerifiableSubset,
    SymbolicArgument,
    extract_file,
)
from glassbox.lean_run import (
    LeanFailure,
    LeanNotInstalled,
    LeanSuccess,
    LeanTimeout,
    lean_toolchain_version,
    run_lean_proof,
)
from glassbox.policy import PolicyParseError, load_policy

app = typer.Typer(
    name="glassbox",
    help="Prove non-exfiltration properties of AI agents.",
    add_completion=False,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_RED = "\033[31m"
_GRN = "\033[32m"
_YLW = "\033[33m"
_BLD = "\033[1m"
_RST = "\033[0m"


def _err(msg: str) -> None:
    typer.echo(f"{_RED}error:{_RST} {msg}", err=True)


def _ok(msg: str) -> None:
    typer.echo(f"{_GRN}ok:{_RST} {msg}")


def _info(msg: str) -> None:
    typer.echo(f"  {msg}")


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------


@app.command()
def verify(
    agent: Path = typer.Argument(..., help="Path to the agent .py file."),
    policy: Path = typer.Option(..., "--policy", "-p", help="Path to the policy YAML."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Write certificate here."),
    timeout: int = typer.Option(120, "--timeout", help="lake build timeout in seconds."),
) -> None:
    """Verify an agent against a policy and emit a signed certificate on success."""

    # --- 1. Load policy ---
    if not policy.exists():
        _err(f"Policy file not found: {policy}")
        raise typer.Exit(1)
    try:
        pol, raw_policy = load_policy(policy)
    except PolicyParseError as exc:
        _err(str(exc))
        raise typer.Exit(1)

    typer.echo(f"Policy  : {pol.name}")

    # --- 2. Extract ops ---
    if not agent.exists():
        _err(f"Agent file not found: {agent}")
        raise typer.Exit(1)

    typer.echo(f"Agent   : {agent}")
    typer.echo("Extracting I/O surface …")

    try:
        ops, agent_sha = extract_file(agent)
    except NotInVerifiableSubset as exc:
        _err(f"Agent is outside the verifiable subset — {exc}")
        typer.echo(
            "\n  This is a scope limit of v0, not a judgment about the agent.\n"
            "  Only agents using glassbox_sdk for all I/O can be verified.\n"
            "  See README §Verifiable Subset for details.",
            err=True,
        )
        raise typer.Exit(1)
    except SymbolicArgument as exc:
        _err(f"Symbolic argument (v0 limitation) — {exc}")
        raise typer.Exit(1)
    except SyntaxError as exc:
        _err(f"Python syntax error in agent: {exc}")
        raise typer.Exit(1)

    _info(f"Found {len(ops)} SDK op(s):")
    for op in ops:
        _info(f"  line {op.line:4d}  {op.kind:10s}  {op.target!r}")

    # --- 3. Run Lean proof ---
    import hashlib
    policy_sha = hashlib.sha256(raw_policy.encode()).hexdigest()

    typer.echo("Running Lean proof …")
    result = run_lean_proof(ops, pol, timeout=timeout)

    if isinstance(result, LeanNotInstalled):
        _err("Lean / lake not found.")
        typer.echo(result.hint, err=True)
        raise typer.Exit(1)

    if isinstance(result, LeanTimeout):
        _err(f"lake build timed out after {result.timeout_seconds}s.")
        raise typer.Exit(1)

    if isinstance(result, LeanFailure):
        ce = result.counterexample_op
        if ce:
            _err(
                f"Proof failed — op not in policy:\n"
                f"  line {ce.line}: {ce.kind}({ce.target!r})\n"
                f"  This {ce.kind!r} target is not listed in the policy's "
                f"allowed-{ce.kind}s list."
            )
        else:
            _err(f"Proof failed — {result.message}")
        if result.stderr:
            typer.echo(f"\nlake stderr:\n{result.stderr[:2000]}", err=True)
        raise typer.Exit(1)

    assert isinstance(result, LeanSuccess)

    # --- 4. Sign certificate ---
    lean_text = result.lean_file_text
    bundle = create_certificate(
        agent_sha256=agent_sha,
        policy_sha256=policy_sha,
        lean_file_text=lean_text,
        lean_version=lean_toolchain_version(),
        ops_count=len(ops),
    )

    out_path = out or Path("certificate.json")
    save_certificate(bundle, out_path)

    _ok(f"glassbox verify  →  {out_path}")
    _info(f"Agent sha256   : {agent_sha[:16]}…")
    _info(f"Policy sha256  : {policy_sha[:16]}…")
    _info(f"Signing key    : {public_key_fingerprint()[:16]}…")
    _info(f"Lean version   : {lean_toolchain_version()}")


# ---------------------------------------------------------------------------
# inspect
# ---------------------------------------------------------------------------


@app.command()
def inspect(
    agent: Path = typer.Argument(..., help="Path to the agent .py file."),
) -> None:
    """Extract and print the I/O surface without running a proof."""
    if not agent.exists():
        _err(f"Agent file not found: {agent}")
        raise typer.Exit(1)

    try:
        ops, sha = extract_file(agent)
    except NotInVerifiableSubset as exc:
        _err(f"Agent is outside the verifiable subset — {exc}")
        raise typer.Exit(1)
    except SymbolicArgument as exc:
        _err(f"Symbolic argument — {exc}")
        raise typer.Exit(1)
    except SyntaxError as exc:
        _err(f"Syntax error: {exc}")
        raise typer.Exit(1)

    typer.echo(f"Agent: {agent}  (sha256: {sha[:16]}…)")
    typer.echo(f"{len(ops)} op(s):")
    for op in ops:
        typer.echo(f"  line {op.line:4d}  {op.kind:10s}  {op.target!r}")


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------


@app.command()
def check(
    certificate: Path = typer.Argument(..., help="Path to certificate.json."),
    agent: Optional[Path] = typer.Option(
        None, "--agent", help="Re-verify this agent file against the certificate hash."
    ),
    policy: Optional[Path] = typer.Option(
        None, "--policy", help="Re-verify this policy file against the certificate hash."
    ),
    timeout: int = typer.Option(120, "--timeout", help="lake build timeout in seconds."),
) -> None:
    """Re-verify a certificate: check signature, optionally re-run the Lean proof."""
    try:
        bundle = load_certificate(certificate)
    except CertificateInvalid as exc:
        _err(str(exc))
        raise typer.Exit(1)

    # Signature check
    try:
        verify_certificate(bundle)
    except CertificateInvalid as exc:
        _err(f"Signature verification FAILED: {exc}")
        raise typer.Exit(1)

    _ok("Signature valid")
    _info(f"Timestamp    : {bundle.get('timestamp', 'n/a')}")
    _info(f"Agent sha256 : {bundle.get('agent_sha256', 'n/a')[:16]}…")
    _info(f"Policy sha256: {bundle.get('policy_sha256', 'n/a')[:16]}…")
    _info(f"Lean version : {bundle.get('lean_version', 'n/a')}")

    # Optional: check agent file hash matches
    if agent is not None:
        import hashlib
        actual = hashlib.sha256(agent.read_bytes()).hexdigest()
        expected = bundle.get("agent_sha256", "")
        if actual != expected:
            _err(
                f"Agent file hash mismatch!\n"
                f"  Certificate : {expected[:16]}…\n"
                f"  On disk     : {actual[:16]}…\n"
                "The agent file has been modified since the certificate was issued."
            )
            raise typer.Exit(1)
        _ok("Agent file hash matches certificate")

    if policy is not None:
        import hashlib
        actual = hashlib.sha256(policy.read_bytes()).hexdigest()
        expected = bundle.get("policy_sha256", "")
        if actual != expected:
            _err("Policy file hash mismatch — policy has changed since certification.")
            raise typer.Exit(1)
        _ok("Policy file hash matches certificate")


if __name__ == "__main__":
    app()
