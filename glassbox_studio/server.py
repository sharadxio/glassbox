"""
server.py — Glassbox Studio FastAPI backend.

Security: binds to 127.0.0.1 by default. Requires --unsafe-bind for 0.0.0.0.

All verification logic is delegated to the glassbox library — zero duplication.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import tempfile
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Optional

import uvicorn
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from glassbox.certificate import (
    CertificateInvalid,
    create_certificate,
    verify_certificate,
)
from glassbox.extract import NotInVerifiableSubset, SymbolicArgument, extract_ops
from glassbox.lean_run import (
    LeanFailure,
    LeanNotInstalled,
    LeanSuccess,
    LeanTimeout,
    lean_toolchain_version,
    run_lean_proof,
)
from glassbox.policy import Policy, PolicyParseError, load_policy
from glassbox_studio.db import Run, clear_runs, create_db, create_run, get_run, list_runs, update_run
from glassbox_studio.pdf import render_certificate_pdf, render_violations_pdf

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    create_db()
    yield


app = FastAPI(title="Glassbox Studio", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# SSE event queues per run_id
_queues: dict[int, asyncio.Queue[dict | None]] = {}


# ---------------------------------------------------------------------------
# Default policy
# ---------------------------------------------------------------------------

DEFAULT_POLICY_YAML = """\
name: default-policy
reads:
  - "./data/input.txt"
writes:
  - "./out/result.json"
fetches: []
calls: []
"""

# ---------------------------------------------------------------------------
# API models
# ---------------------------------------------------------------------------


class VerifyRequest(BaseModel):
    agent_source: Optional[str] = None   # paste tab: raw Python source
    agent_path: Optional[str] = None     # path tab: absolute path on disk
    policy_yaml: Optional[str] = None    # inline YAML (defaults to DEFAULT_POLICY_YAML)


# ---------------------------------------------------------------------------
# Verification pipeline (runs in background)
# ---------------------------------------------------------------------------


async def _push(run_id: int, event: dict) -> None:
    q = _queues.get(run_id)
    if q:
        await q.put(event)


async def _push_done(run_id: int) -> None:
    q = _queues.get(run_id)
    if q:
        await q.put(None)   # sentinel


async def _run_verification(
    run_id: int,
    agent_source: str,
    agent_name: str,
    policy_yaml: str,
) -> None:
    import hashlib

    update_run(run_id, status="running")

    async def stage(name: str, status: str, detail: str | None = None, **extra: object) -> None:
        evt: dict = {"type": "stage", "stage": name, "status": status}
        if detail:
            evt["detail"] = detail
        evt.update(extra)
        await _push(run_id, evt)

    # ------------------------------------------------------------------ #
    # Stage 1: Extract I/O surface
    # ------------------------------------------------------------------ #
    await stage("extract", "running")
    try:
        ops = extract_ops(agent_source)
        agent_sha = hashlib.sha256(agent_source.encode()).hexdigest()
        ops_data = [{"kind": o.kind, "target": o.target, "line": o.line} for o in ops]
        update_run(run_id, ops_json=json.dumps(ops_data), agent_sha256=agent_sha)
        await stage("extract", "ok", detail=f"{len(ops)} op(s) found", ops=ops_data)
    except NotInVerifiableSubset as exc:
        violation = {
            "severity": "rejected",
            "summary": "Agent is outside the verifiable subset",
            "location": f"line {exc.line}",
            "reason": (
                f"{exc.reason}. This is a scope limit of v0, not a judgment about the agent. "
                "Only agents using glassbox_sdk for all I/O can be verified."
            ),
        }
        update_run(
            run_id,
            status="rejected",
            violations_json=json.dumps([violation]),
        )
        await stage("extract", "fail", detail=str(exc))
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return
    except SymbolicArgument as exc:
        violation = {
            "severity": "rejected",
            "summary": "Symbolic argument (v0 limitation)",
            "location": f"line {exc.line}",
            "reason": (
                f"{exc.call} called with a non-literal argument. "
                "v0 only supports string-literal arguments to SDK calls."
            ),
        }
        update_run(run_id, status="rejected", violations_json=json.dumps([violation]))
        await stage("extract", "fail", detail=str(exc))
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return
    except SyntaxError as exc:
        violation = {
            "severity": "error",
            "summary": "Python syntax error",
            "location": f"line {exc.lineno}",
            "reason": str(exc),
        }
        update_run(run_id, status="error", violations_json=json.dumps([violation]))
        await stage("extract", "fail", detail=str(exc))
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return

    # ------------------------------------------------------------------ #
    # Stage 2: Subset discipline check (implicit — extraction succeeded)
    # ------------------------------------------------------------------ #
    await stage("subset_check", "ok")

    # ------------------------------------------------------------------ #
    # Stage 3: Parse policy + emit Lean
    # ------------------------------------------------------------------ #
    await stage("emit_lean", "running")
    try:
        import tempfile as _tmp
        with _tmp.NamedTemporaryFile(suffix=".yaml", mode="w", delete=False) as f:
            f.write(policy_yaml)
            policy_path = Path(f.name)
        pol, raw_policy = load_policy(policy_path)
        policy_path.unlink(missing_ok=True)
        policy_sha = hashlib.sha256(raw_policy.encode()).hexdigest()
        update_run(run_id, policy_sha256=policy_sha)
        # Generate the lean text now so the UI can display it immediately
        from glassbox.lean_emit import emit_lean
        lean_preview = emit_lean(ops, pol)
        await stage("emit_lean", "ok", lean_text=lean_preview)
    except PolicyParseError as exc:
        violation = {
            "severity": "error",
            "summary": "Policy parse error",
            "location": "",
            "reason": str(exc),
        }
        update_run(run_id, status="error", violations_json=json.dumps([violation]))
        await stage("emit_lean", "fail", detail=str(exc))
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return

    # ------------------------------------------------------------------ #
    # Stage 4: Run lake build
    # ------------------------------------------------------------------ #
    await stage("lean_proof", "running")

    # Run in thread pool so we don't block the event loop
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None, lambda: run_lean_proof(ops, pol, timeout=120)
    )

    lean_ver = lean_toolchain_version()
    update_run(run_id, lean_version=lean_ver)

    if isinstance(result, LeanNotInstalled):
        violation = {
            "severity": "error",
            "summary": "Lean / lake not installed",
            "location": "",
            "reason": result.hint,
        }
        update_run(run_id, status="error", violations_json=json.dumps([violation]))
        await stage("lean_proof", "fail", detail="Lean not installed")
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return

    if isinstance(result, LeanTimeout):
        violation = {
            "severity": "error",
            "summary": f"Lean proof timed out after {result.timeout_seconds}s",
            "location": "",
            "reason": "lake build exceeded the hard timeout. Try a simpler policy or increase --timeout.",
        }
        update_run(run_id, status="timeout", violations_json=json.dumps([violation]))
        await stage("lean_proof", "fail", detail="timeout")
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return

    if isinstance(result, LeanFailure):
        ce = result.counterexample_op
        if ce:
            summary = f"Op not in policy: {ce.kind}({ce.target!r})"
            location = f"line {ce.line}"
            reason = (
                f"The {ce.kind!r} target {ce.target!r} is not listed in the "
                f"policy's allowed {ce.kind}s."
            )
        else:
            summary = "Lean proof failed to discharge"
            location = ""
            reason = result.message
        violation = {
            "severity": "proof-failed",
            "summary": summary,
            "location": location,
            "reason": reason,
            "lean_stderr": result.stderr[:3000] if result.stderr else "",
        }
        update_run(run_id, status="violated", violations_json=json.dumps([violation]))
        await stage("lean_proof", "fail", detail=summary)
        await _push(run_id, {"type": "violations", "items": [violation]})
        await _push_done(run_id)
        return

    # ------------------------------------------------------------------ #
    # Success: sign certificate
    # ------------------------------------------------------------------ #
    assert isinstance(result, LeanSuccess)
    await stage("lean_proof", "ok", detail=lean_ver)

    bundle = create_certificate(
        agent_sha256=agent_sha,
        policy_sha256=policy_sha,
        lean_file_text=result.lean_file_text,
        lean_version=lean_ver,
        ops_count=len(ops),
    )
    update_run(
        run_id,
        status="certified",
        certificate_json=json.dumps(bundle),
    )
    await _push(run_id, {"type": "certificate", "bundle": bundle})
    await _push_done(run_id)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.post("/api/verify")
async def verify_agent(
    background_tasks: BackgroundTasks,
    request: Request,
) -> dict:
    """Accept agent source + optional policy YAML, enqueue verification."""
    content_type = request.headers.get("content-type", "")

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        agent_source: str | None = None
        agent_name = "uploaded_agent.py"

        upload = form.get("agent_upload")
        if upload and hasattr(upload, "read"):
            data = await upload.read()  # type: ignore[union-attr]
            agent_source = data.decode()
            agent_name = getattr(upload, "filename", "agent.py") or "agent.py"
        elif (path_val := form.get("agent_path")):
            path = Path(str(path_val))
            if not path.exists():
                raise HTTPException(400, f"File not found: {path}")
            agent_source = path.read_text()
            agent_name = path.name
        elif (src_val := form.get("agent_source")):
            agent_source = str(src_val)
            agent_name = str(form.get("agent_name") or "pasted_agent.py")

        policy_yaml = str(form.get("policy_yaml") or DEFAULT_POLICY_YAML)
    else:
        body = await request.json()
        agent_source = body.get("agent_source")
        policy_yaml = body.get("policy_yaml") or DEFAULT_POLICY_YAML
        agent_name = "pasted_agent.py"
        if path_val := body.get("agent_path"):
            path = Path(path_val)
            if not path.exists():
                raise HTTPException(400, f"File not found: {path}")
            agent_source = path.read_text()
            agent_name = path.name

    if not agent_source:
        raise HTTPException(400, "No agent source provided")

    # Parse policy name for DB
    pol_name = "default-policy"
    try:
        import yaml
        parsed = yaml.safe_load(policy_yaml) or {}
        pol_name = parsed.get("name", "policy")
    except Exception:
        pass

    run = create_run(agent_name=agent_name, policy_name=pol_name)
    assert run.id is not None
    run_id = run.id
    _queues[run_id] = asyncio.Queue()

    background_tasks.add_task(
        _run_verification, run_id, agent_source, agent_name, policy_yaml
    )
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: int, request: Request) -> EventSourceResponse:
    """Server-Sent Events stream for a verification run."""
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")

    # If already complete, replay stage events then the final result so the
    # pipeline circles render correctly even when the client connects late.
    if run.status in ("certified", "violated", "rejected", "timeout", "error"):
        async def _replay() -> AsyncIterator[dict]:
            violations = json.loads(run.violations_json or "[]")
            is_rejected    = any(v.get("severity") == "rejected"     for v in violations)
            is_proof_fail  = any(v.get("severity") == "proof-failed" for v in violations)
            ops_data = json.loads(run.ops_json or "[]")

            def _se(stage: str, status: str, **extra: object) -> dict:
                evt: dict = {"type": "stage", "stage": stage, "status": status}
                evt.update(extra)
                return {"data": json.dumps(evt)}

            if run.status == "certified":
                yield _se("extract",      "ok", ops=ops_data)
                yield _se("subset_check", "ok")
                yield _se("emit_lean",    "ok")
                yield _se("lean_proof",   "ok")
            elif is_rejected:
                yield _se("extract", "fail")
            elif is_proof_fail:
                yield _se("extract",      "ok", ops=ops_data)
                yield _se("subset_check", "ok")
                yield _se("emit_lean",    "ok")
                yield _se("lean_proof",   "fail")
            elif violations:
                # subset or policy check failure
                yield _se("extract",      "ok", ops=ops_data)
                yield _se("subset_check", "fail")
            else:
                yield _se("extract", "fail")

            # Final event
            if violations:
                yield {"data": json.dumps({"type": "violations", "items": violations})}
            elif run.certificate_json:
                yield {"data": json.dumps({"type": "certificate", "bundle": json.loads(run.certificate_json)})}

        return EventSourceResponse(_replay())

    # Live stream from queue
    q = _queues.get(run_id)
    if q is None:
        raise HTTPException(404, "No active stream for this run")

    async def _generator() -> AsyncIterator[dict]:
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(q.get(), timeout=1.0)
            except asyncio.TimeoutError:
                yield {"data": json.dumps({"type": "ping"})}
                continue
            if event is None:
                break
            yield {"data": json.dumps(event)}

    return EventSourceResponse(_generator())


@app.get("/api/runs/{run_id}")
async def get_run_detail(run_id: int) -> dict:
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404)
    return _run_to_dict(run)


@app.get("/api/runs")
async def list_runs_endpoint() -> list[dict]:
    return [_run_to_dict(r) for r in list_runs()]


@app.delete("/api/runs")
async def clear_runs_endpoint() -> dict:
    count = clear_runs()
    return {"deleted": count}


@app.get("/api/runs/{run_id}/certificate.json")
async def get_certificate(run_id: int) -> Response:
    run = get_run(run_id)
    if run is None or not run.certificate_json:
        raise HTTPException(404, "No certificate for this run")
    return Response(content=run.certificate_json, media_type="application/json")


@app.get("/api/runs/{run_id}/certificate.pdf")
async def get_certificate_pdf(run_id: int) -> Response:
    run = get_run(run_id)
    if run is None or not run.certificate_json:
        raise HTTPException(404, "No certificate for this run")
    bundle = json.loads(run.certificate_json)
    pdf_bytes = await asyncio.get_event_loop().run_in_executor(
        None, lambda: render_certificate_pdf(bundle)
    )
    return Response(content=pdf_bytes, media_type="application/pdf")


@app.get("/api/runs/{run_id}/report.md")
async def get_report_md(run_id: int) -> Response:
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404)
    violations = json.loads(run.violations_json or "[]")
    lines = [f"# Glassbox Report — {run.agent_name}", f"Policy: {run.policy_name}", ""]
    for v in violations:
        lines.append(f"## {v.get('severity', 'error').upper()}: {v.get('summary', '')}")
        if v.get("location"):
            lines.append(f"**Location:** {v['location']}")
        lines.append(f"**Reason:** {v.get('reason', '')}")
        lines.append("")
    return Response(content="\n".join(lines), media_type="text/markdown")


@app.get("/api/default-policy")
async def get_default_policy() -> dict:
    return {"yaml": DEFAULT_POLICY_YAML}


@app.get("/api/examples/{name}")
async def get_example(name: str) -> dict:
    examples_dir = Path(__file__).parent.parent / "examples"
    allowed = {
        "hello_agent.py", "leaky_agent.py", "policy.yaml",
        "autogpt_agent.py", "langchain_agent.py", "opendevin_agent.py",
        "crewai_agent.py", "openai_agent.py",
        "strict_policy.yaml",
    }
    if name not in allowed or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(404)
    path = examples_dir / name
    if not path.exists():
        raise HTTPException(404)
    return {"name": name, "content": path.read_text()}


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def serve_spa(path: str) -> FileResponse:
        return FileResponse(str(FRONTEND_DIST / "index.html"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_to_dict(run: Run) -> dict:
    return {
        "id": run.id,
        "created_at": run.created_at.isoformat(),
        "agent_name": run.agent_name,
        "policy_name": run.policy_name,
        "agent_sha256": run.agent_sha256,
        "policy_sha256": run.policy_sha256,
        "status": run.status,
        "ops": json.loads(run.ops_json or "[]"),
        "violations": json.loads(run.violations_json or "[]"),
        "certificate": json.loads(run.certificate_json or "null"),
        "lean_version": run.lean_version,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Glassbox Studio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=7842, help="Port")
    parser.add_argument(
        "--unsafe-bind",
        action="store_true",
        help="Allow binding to non-loopback addresses (DANGER: exposes signing key to network)",
    )
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser")
    args = parser.parse_args()

    host = args.host
    if host != "127.0.0.1" and not args.unsafe_bind:
        print(
            "error: refusing to bind to non-loopback address without --unsafe-bind.\n"
            "A studio reachable from the network exposes your signing key to the network.",
            file=sys.stderr,
        )
        sys.exit(1)

    url = f"http://{host}:{args.port}"
    print(f"Glassbox Studio → {url}")
    if not args.no_browser:
        import threading
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    uvicorn.run(app, host=host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
