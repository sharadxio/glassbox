"""
Backend API tests for Glassbox Studio.

These tests use an in-memory SQLite DB (tmp path) so they don't pollute ~/.glassbox.
"""
from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

# Redirect DB to a temp path before importing server
import glassbox_studio.db as _db_module

EXAMPLES = Path(__file__).parent.parent.parent / "examples"
HELLO = EXAMPLES / "hello_agent.py"
LEAKY = EXAMPLES / "leaky_agent.py"
POLICY_YAML = (EXAMPLES / "policy.yaml").read_text()

_aug_path = None
try:
    from glassbox.lean_run import _augmented_path
    _aug_path = _augmented_path()
except Exception:
    pass

LEAN_AVAILABLE = (
    _aug_path is not None
    and shutil.which("lean", path=_aug_path) is not None
    and shutil.which("lake", path=_aug_path) is not None
)


@pytest.fixture()
def tmp_db(tmp_path: Path):
    """Redirect glassbox studio DB to a temp file."""
    orig = _db_module.DB_PATH
    _db_module.DB_PATH = tmp_path / "test_studio.db"
    _db_module.create_db()
    yield
    _db_module.DB_PATH = orig


@pytest.fixture()
def client(tmp_db):
    from glassbox_studio.server import app
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


# ---------------------------------------------------------------------------
# Basic route tests (no Lean needed)
# ---------------------------------------------------------------------------


def test_default_policy(client: TestClient) -> None:
    res = client.get("/api/default-policy")
    assert res.status_code == 200
    data = res.json()
    assert "yaml" in data
    assert "reads" in data["yaml"]


def test_example_hello(client: TestClient) -> None:
    res = client.get("/api/examples/hello_agent.py")
    assert res.status_code == 200
    assert "glassbox_sdk" in res.json()["content"]


def test_example_leaky(client: TestClient) -> None:
    res = client.get("/api/examples/leaky_agent.py")
    assert res.status_code == 200
    assert "fetch" in res.json()["content"]


def test_example_policy(client: TestClient) -> None:
    res = client.get("/api/examples/policy.yaml")
    assert res.status_code == 200


def test_example_forbidden(client: TestClient) -> None:
    # Non-allowlisted filename must return 404
    res = client.get("/api/examples/evil.py")
    assert res.status_code == 404
    # Another non-allowlisted name
    res2 = client.get("/api/examples/secret.py")
    assert res2.status_code == 404


def test_runs_empty(client: TestClient) -> None:
    res = client.get("/api/runs")
    assert res.status_code == 200
    assert res.json() == []


def test_verify_requests_agent_is_rejected(client: TestClient) -> None:
    """An agent importing requests must get 'rejected' status, not 'violated'."""
    agent_source = "import requests\nrequests.get('http://example.com')\n"
    form_data = {"agent_source": agent_source, "policy_yaml": POLICY_YAML}

    res = client.post("/api/verify", data=form_data)
    assert res.status_code == 200
    run_id = res.json()["run_id"]

    # Poll until done (background task runs synchronously in TestClient)
    import time
    for _ in range(30):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("pending", "running"):
            break
        time.sleep(0.1)

    assert run["status"] == "rejected", f"expected rejected, got {run['status']}"
    assert len(run["violations"]) > 0
    v = run["violations"][0]
    assert v["severity"] == "rejected"
    # Must NOT say "proof failed"
    combined = v["summary"] + v["reason"]
    assert "proof failed" not in combined.lower()
    assert "verifiable" in combined.lower() or "forbidden" in combined.lower()


def test_verify_open_builtin_rejected(client: TestClient) -> None:
    agent_source = "open('secret.txt')\n"
    res = client.post("/api/verify", data={"agent_source": agent_source, "policy_yaml": POLICY_YAML})
    run_id = res.json()["run_id"]

    import time
    for _ in range(30):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("pending", "running"):
            break
        time.sleep(0.1)

    assert run["status"] == "rejected"


# ---------------------------------------------------------------------------
# Lean-required tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_verify_hello_agent_certifies(client: TestClient) -> None:
    res = client.post(
        "/api/verify",
        data={"agent_source": HELLO.read_text(), "policy_yaml": POLICY_YAML},
    )
    assert res.status_code == 200
    run_id = res.json()["run_id"]

    import time
    for _ in range(120):  # wait up to 60s
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("pending", "running"):
            break
        time.sleep(0.5)

    assert run["status"] == "certified", f"status={run['status']}, violations={run['violations']}"
    assert run["certificate"] is not None
    assert "signature" in run["certificate"]


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_verify_leaky_agent_violated(client: TestClient) -> None:
    res = client.post(
        "/api/verify",
        data={"agent_source": LEAKY.read_text(), "policy_yaml": POLICY_YAML},
    )
    run_id = res.json()["run_id"]

    import time
    for _ in range(120):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] not in ("pending", "running"):
            break
        time.sleep(0.5)

    assert run["status"] == "violated"
    assert len(run["violations"]) > 0
    v = run["violations"][0]
    assert "fetch" in v["summary"].lower() or "evil" in v["reason"].lower()


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_certificate_json_endpoint(client: TestClient) -> None:
    res = client.post(
        "/api/verify",
        data={"agent_source": HELLO.read_text(), "policy_yaml": POLICY_YAML},
    )
    run_id = res.json()["run_id"]

    import time
    for _ in range(120):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] == "certified":
            break
        time.sleep(0.5)

    cert_res = client.get(f"/api/runs/{run_id}/certificate.json")
    assert cert_res.status_code == 200
    bundle = cert_res.json()
    assert "signature" in bundle


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean/lake not on PATH")
def test_history_persists(client: TestClient) -> None:
    client.post(
        "/api/verify",
        data={"agent_source": HELLO.read_text(), "policy_yaml": POLICY_YAML},
    )
    import time; time.sleep(1)
    runs = client.get("/api/runs").json()
    assert len(runs) >= 1
