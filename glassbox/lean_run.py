"""
lean_run.py — shell out to `lake build`, parse success/failure.

On success: returns LeanSuccess.
On proof failure: returns LeanFailure with the offending op identified.
On timeout: returns LeanTimeout.
On missing toolchain: returns LeanNotInstalled with install hint.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from glassbox.extract import Op
from glassbox.lean_emit import write_lean_file
from glassbox.policy import Policy

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LeanSuccess:
    lean_file: Path
    lean_file_text: str      # content captured before temp dir cleanup
    stdout: str
    stderr: str


@dataclass(frozen=True)
class LeanFailure:
    lean_file: Path
    stdout: str
    stderr: str
    counterexample_op: Op | None   # the first op not in the policy, if identifiable
    message: str


@dataclass(frozen=True)
class LeanTimeout:
    timeout_seconds: int


@dataclass(frozen=True)
class LeanNotInstalled:
    hint: str = (
        "Lean 4 / lake not found.  Install via elan:\n"
        "  curl https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh "
        "-sSf | sh\n"
        "Then restart your shell."
    )


LeanResult = LeanSuccess | LeanFailure | LeanTimeout | LeanNotInstalled

# ---------------------------------------------------------------------------
# Lean project template files
# ---------------------------------------------------------------------------

LAKEFILE = """\
import Lake
open Lake DSL

require Glassbox from git
  "https://github.com/leanprover/lean4" @ "main"  -- placeholder; we copy Core locally

lean_lib Glassbox where
  srcDir := "."

lean_lib Agent where
  srcDir := "."
"""

# We embed Core / Semantics / Theorems directly so the proof is self-contained
# and works offline after first `lake build`.

CORE_LEAN = """\
-- Glassbox trusted kernel — embedded in proof workspace.

/-- A single I/O operation performed by an agent. -/
inductive Op where
  | read  : String → Op
  | write : String → Op
  | fetch : String → Op
  | call  : String → Op
  deriving DecidableEq, Repr

/-- The declared capability policy for an agent. -/
structure Policy where
  reads   : List String
  writes  : List String
  fetches : List String
  calls   : List String
  deriving Repr

/-- Is a single op permitted by the policy? -/
def opAllowed (p : Policy) : Op → Bool
  | .read  s => decide (s ∈ p.reads)
  | .write s => decide (s ∈ p.writes)
  | .fetch s => decide (s ∈ p.fetches)
  | .call  s => decide (s ∈ p.calls)

/-- Safety: every op in the list is allowed by the policy. -/
def Safe (p : Policy) (ops : List Op) : Prop :=
  ∀ o ∈ ops, opAllowed p o = true

/-- Safe is decidable for concrete lists — `by decide` closes it. -/
instance (p : Policy) (ops : List Op) : Decidable (Safe p ops) :=
  inferInstanceAs (Decidable (∀ o ∈ ops, opAllowed p o = true))
"""

SEMANTICS_LEAN = """\
import Glassbox.Core

/-- The composed op set of two agents. -/
def composeOps (opsA opsB : List Op) : List Op := opsA ++ opsB

/-- If both agents are individually safe, their composition is safe. -/
theorem compose_safe (p : Policy) (opsA opsB : List Op)
    (hA : Safe p opsA) (hB : Safe p opsB) : Safe p (composeOps opsA opsB) := by
  intro o ho
  simp [composeOps] at ho
  cases ho with
  | inl h => exact hA o h
  | inr h => exact hB o h
"""

THEOREMS_LEAN = """\
import Glassbox.Core
import Glassbox.Semantics
-- v0: concrete goals close by `decide` in the emitted agent file.
-- v1 tactic lemmas for symbolic arguments go here.
"""

LAKEFILE_TOML = """\
name = "GlassboxProof"
version = "0.1.0"
defaultTargets = ["Glassbox", "Agent"]

[[lean_lib]]
name = "Glassbox"

[[lean_lib]]
name = "Agent"
"""


# ---------------------------------------------------------------------------
# Build logic
# ---------------------------------------------------------------------------


def _augmented_path() -> str:
    """Return PATH with known Lean installation directories prepended."""
    extra = [
        str(Path.home() / ".elan" / "bin"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
    ]
    current = os.environ.get("PATH", "")
    return ":".join(extra + [current])


def _find_lake() -> str | None:
    return shutil.which("lake", path=_augmented_path())


def _find_lean() -> str | None:
    return shutil.which("lean", path=_augmented_path())


def _identify_counterexample(ops: list[Op], policy: Policy) -> Op | None:
    """Return the first op not covered by the policy."""
    from glassbox.policy import Policy as _P

    allowed: dict[str, list[str]] = {
        "read": policy.reads,
        "write": policy.writes,
        "fetch": policy.fetches,
        "call": policy.calls,
    }
    for op in ops:
        if op.target not in allowed[op.kind]:
            return op
    return None


def run_lean_proof(
    ops: list[Op],
    policy: Policy,
    *,
    timeout: int = 120,
    work_dir: Path | None = None,
) -> LeanResult:
    """
    Emit a proof workspace, run `lake build`, and return a typed result.

    Parameters
    ----------
    ops:       extracted op list from extract.py
    policy:    parsed policy from policy.py
    timeout:   hard timeout in seconds for lake build
    work_dir:  if provided, write proof files here (for inspection / caching);
               otherwise a NamedTemporaryDirectory is used
    """
    if _find_lake() is None or _find_lean() is None:
        return LeanNotInstalled()

    with tempfile.TemporaryDirectory(prefix="glassbox_proof_") as _tmp:
        base = work_dir or Path(_tmp)
        base.mkdir(parents=True, exist_ok=True)

        # Write lakefile
        (base / "lakefile.toml").write_text(LAKEFILE_TOML)

        # Write toolchain pin — use whatever lean is on PATH
        env = {**os.environ, "PATH": _augmented_path()}
        try:
            lean_version_out = subprocess.check_output(
                ["lean", "--version"], text=True, timeout=10, env=env
            ).strip()
            # e.g. "Lean (version 4.29.0, ...)"
            match = re.search(r"version (\d+\.\d+\.\d+)", lean_version_out)
            ver = f"v{match.group(1)}" if match else "stable"
        except Exception:
            ver = "stable"
        (base / "lean-toolchain").write_text(f"leanprover/lean4:{ver}\n")

        # Write library files
        glassbox_dir = base / "Glassbox"
        glassbox_dir.mkdir(exist_ok=True)
        (glassbox_dir / "Core.lean").write_text(CORE_LEAN)
        (glassbox_dir / "Semantics.lean").write_text(SEMANTICS_LEAN)
        (glassbox_dir / "Theorems.lean").write_text(THEOREMS_LEAN)
        # Root import file required by Lake
        (base / "Glassbox.lean").write_text(
            "import Glassbox.Core\nimport Glassbox.Semantics\nimport Glassbox.Theorems\n"
        )

        # Write agent proof file
        agent_dir = base / "Agent"
        agent_dir.mkdir(exist_ok=True)
        lean_file = agent_dir / "Proof.lean"
        write_lean_file(lean_file, ops, policy)
        # Root import file required by Lake
        (base / "Agent.lean").write_text("import Agent.Proof\n")

        # Run lake build
        try:
            proc = subprocess.run(
                ["lake", "build"],
                cwd=base,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return LeanTimeout(timeout_seconds=timeout)
        except Exception as exc:
            return LeanFailure(
                lean_file=lean_file,
                stdout="",
                stderr=str(exc),
                counterexample_op=None,
                message=f"lake build invocation error: {exc}",
            )

        stdout = proc.stdout
        stderr = proc.stderr

        if proc.returncode == 0:
            return LeanSuccess(
                lean_file=lean_file,
                lean_file_text=lean_file.read_text(),
                stdout=stdout,
                stderr=stderr,
            )
        else:
            counterexample = _identify_counterexample(ops, policy)
            # Parse lake stderr for a human-readable message
            msg_lines = [l for l in stderr.splitlines() if "error:" in l.lower()]
            message = msg_lines[0] if msg_lines else stderr[:500] or "lake build failed"
            return LeanFailure(
                lean_file=lean_file,
                stdout=stdout,
                stderr=stderr,
                counterexample_op=counterexample,
                message=message,
            )


def lean_toolchain_version() -> str:
    """Return the lean version string, or 'not installed'."""
    if _find_lean() is None:
        return "not installed"
    try:
        env = {**os.environ, "PATH": _augmented_path()}
        return subprocess.check_output(
            ["lean", "--version"], text=True, timeout=10, env=env
        ).strip()
    except Exception:
        return "unknown"
