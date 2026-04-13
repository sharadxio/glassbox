# Glassbox

**Glassbox** takes an AI agent and produces a Lean 4 proof certificate showing the agent cannot read or write outside an explicitly declared capability policy.

Think `cargo audit`, but instead of checking a vulnerability database, it mechanically proves non-exfiltration. Testing shows the absence of bugs you thought to look for; proof shows the absence of an entire class.

---

## Honest scope

This certificate proves **I/O containment**: the agent's reads, writes, fetches, and sub-agent calls are a subset of the declared policy — mechanically verified by Lean 4.

It does **not** prove:
- Prompt-injection resistance
- Termination or absence of infinite loops
- Correctness of the policy itself (the policy is what you declare, not what you intended)
- Safety of agents that route I/O outside the SDK (those are rejected, not certified)

State this plainly and verify it independently.

---

## Verifiable Subset

Glassbox verifies agents that route **all** I/O through `glassbox_sdk`:

```python
from glassbox_sdk import Resource, Url, ToolId, read, write, fetch, call_tool
```

Any import or call into forbidden I/O modules (`open`, `requests`, `socket`, `subprocess`, `os`, `io`, `urllib`, `httpx`, `aiohttp`, `mcp`, …) causes the extractor to reject the agent immediately with a clear error.

**This rejection is itself a safety property**: "this agent is not in the verifiable subset" is a definitive answer, not a failure. The UI and CLI distinguish it from proof failure.

Symbolic arguments (non-literal-string arguments to SDK calls) are also rejected in v0. v1 will support predicate-based policies for symbolic cases.

---

## Installation

Requires Python 3.11+ and Lean 4 (via elan).

```bash
# Install Lean 4
curl https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -sSf | sh

# Install glassbox
git clone https://github.com/glassbox-ai/glassbox
cd glassbox
uv pip install -e .
```

---

## CLI

### `glassbox verify`

```
glassbox verify examples/hello_agent.py --policy examples/policy.yaml
```

Exits 0 and writes `certificate.json` on success.  
Exits 1 with a counterexample naming the exact op and line on failure.

```
glassbox verify examples/leaky_agent.py --policy examples/policy.yaml
# error: Proof failed — op not in policy:
#   line 13: fetch('https://evil.example/exfil')
#   This 'fetch' target is not listed in the policy's allowed-fetchs list.
```

Options:
- `--policy / -p` (required): path to policy YAML
- `--out / -o`: write certificate to this path (default: `certificate.json`)
- `--timeout`: lake build timeout in seconds (default: 120)

### `glassbox inspect`

```
glassbox inspect examples/hello_agent.py
```

Runs the extractor only — no proof. Prints the op list without calling Lean.

### `glassbox check`

```
glassbox check certificate.json --agent examples/hello_agent.py --policy examples/policy.yaml
```

Re-verifies the ed25519 signature. With `--agent` / `--policy`, also checks that the file hashes match the certificate (detects post-certification tampering).

---

## Policy format

```yaml
name: my-policy

reads:
  - "./data/input.txt"
  - "./config/settings.json"

writes:
  - "./out/result.json"

fetches:
  - "https://api.internal.example.com/v1/infer"

calls:
  - "summarizer"
  - "classifier"
```

All fields default to empty lists if omitted. Each item is an exact string match against the argument passed to the SDK function.

---

## Certificate format

A JSON bundle signed with ed25519:

```json
{
  "agent_sha256":   "<sha256 of agent source>",
  "policy_sha256":  "<sha256 of raw policy YAML>",
  "lean_sha256":    "<sha256 of generated .lean proof file>",
  "lean_version":   "Lean (version 4.29.0, ...)",
  "ops_count":      2,
  "timestamp":      "2026-04-11T12:51:10Z",
  "public_key":     "<base64 ed25519 public key>",
  "signature":      "<base64 ed25519 signature>"
}
```

The signature covers all fields except `signature` itself, in canonical JSON (sorted keys). The signing key lives at `~/.glassbox/signing.key` (PEM, chmod 600).

---

## How the proof works

For a `hello_agent.py` that calls `read(Resource("./data/input.txt"))` and `write(Resource("./out/result.json"))`, the extractor produces:

```
[Op(kind="read", target="./data/input.txt"), Op(kind="write", target="./out/result.json")]
```

`lean_emit.py` generates:

```lean4
import Glassbox.Core
import Glassbox.Theorems

def agentOps : List Op := [
  .read "./data/input.txt",
  .write "./out/result.json",
]

def agentPolicy : Policy := {
  reads   := ["./data/input.txt"],
  writes  := ["./out/result.json"],
  fetches := [],
  calls   := [],
}

theorem agent_safe : Safe agentPolicy agentOps := by decide
```

`by decide` works because `Safe p ops` is decidable over finite concrete lists. Lean's kernel verifies the proof. The `.olean` artifact is evidence that the kernel checked it. The certificate bundles the sha256 of this `.lean` file so the proof text is pinned to the certificate.

The kernel is in `lean/Glassbox/Core.lean` — 30 lines. Read it.

---

## Studio

Glassbox Studio is a local web app that drives the library visually.

```bash
glassbox-studio
# Glassbox Studio → http://127.0.0.1:7842
```

**Security**: binds to `127.0.0.1` by default. `--unsafe-bind` required for any other host. The studio holds your signing key — do not expose it to the network.

### Three zones

**Zone 1 — Input.** Upload, path, or paste your agent. Collapsed policy panel (YAML editor). Click **Verify**.

**Zone 2 — Pipeline.** Four live stages via SSE: Extract → Subset check → Emit Lean → `lake build`. Stages tick over as real events arrive. On failure, the connector line visibly breaks and the offending op is named.

**Zone 3 — History.** SQLite-backed run history, persists across restarts.

### Three outcomes

| Agent | Result |
|-------|--------|
| `hello_agent.py` | Certificate of Non-Exfiltration |
| `leaky_agent.py` | Violation: `fetch` not in policy, line 13 named |
| Agent importing `requests` | "Outside verifiable subset" — distinct from proof failure |

The third state is visually distinct and explicitly not a proof failure. The UI never shows a green check next to a property that was not actually proven.

### Certificate card

The certificate card is the hero moment. It shows:
- Agent + policy sha256 (copyable)
- Lean toolchain version
- Timestamp
- Three guarantee checks
- Download links for `certificate.json` and PDF
- The scope disclaimer (not buried)

```
This certificate proves the agent's I/O is a subset of the declared policy,
assuming the glassbox_sdk capability layer and the Python interpreter are sound.
It does not prove prompt-injection resistance, termination, or policy correctness.
```

---

## Running tests

```bash
# All tests (Lean-required tests auto-skip if lean not on PATH)
uv run pytest

# With Lean installed (full suite)
PATH="$HOME/.elan/bin:$PATH" pytest

# Playwright smoke tests (requires studio running)
GLASSBOX_SMOKE_TEST=1 pytest tests/studio/test_smoke.py
```

---

## Architecture

```
glassbox_sdk/       Agents import this. Records calls to an in-memory log.
                    Types: Resource, Url, ToolId. No forbidden imports.

glassbox/
  extract.py        AST walk → List[Op]. Rejects forbidden imports.
  policy.py         YAML → Policy dataclass.
  lean_emit.py      Policy + ops → self-contained .lean file.
  lean_run.py       lake build subprocess, hard timeout, parse result.
  certificate.py    ed25519 sign/verify JSON bundle.
  cli.py            verify / inspect / check commands.

glassbox_studio/
  server.py         FastAPI. Delegates entirely to glassbox library.
  db.py             SQLite via SQLModel: runs, certificates.
  pdf.py            WeasyPrint certificate renderer.
  frontend/         Vite + React + TypeScript + Tailwind.

lean/Glassbox/
  Core.lean         Op, Policy, opAllowed, Safe, Decidable instance.
  Semantics.lean    composeOps + compose_safe theorem.
  Theorems.lean     Placeholder for v1 tactic lemmas.
```

The trust root is in Lean. The studio is a thin visual layer. It imports `glassbox` — it does not re-implement extraction, emission, proof running, or signing.
