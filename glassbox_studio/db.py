"""
db.py — SQLModel models and database setup.

Database lives at ~/.glassbox/studio.db.
Tables: runs, violations, certificates.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlmodel import Field, Session, SQLModel, create_engine, select

DB_PATH = Path.home() / ".glassbox" / "studio.db"


def _engine():  # type: ignore[no-untyped-def]
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{DB_PATH}", echo=False)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class Run(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    agent_name: str
    policy_name: str
    agent_sha256: Optional[str] = None
    policy_sha256: Optional[str] = None
    status: str = "pending"   # pending | running | certified | violated | rejected | timeout | error
    ops_json: Optional[str] = None         # JSON list of extracted ops
    violations_json: Optional[str] = None  # JSON list of violation dicts
    certificate_json: Optional[str] = None # JSON certificate bundle
    lean_version: Optional[str] = None
    error_detail: Optional[str] = None


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------


def create_db() -> None:
    SQLModel.metadata.create_all(_engine())


def get_session() -> Session:
    return Session(_engine())


def create_run(*, agent_name: str, policy_name: str) -> Run:
    run = Run(agent_name=agent_name, policy_name=policy_name)
    with get_session() as session:
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


def update_run(run_id: int, **kwargs: Any) -> None:
    with get_session() as session:
        run = session.get(Run, run_id)
        if run is None:
            return
        for k, v in kwargs.items():
            setattr(run, k, v)
        session.add(run)
        session.commit()


def get_run(run_id: int) -> Run | None:
    with get_session() as session:
        return session.get(Run, run_id)


def list_runs(limit: int = 50) -> list[Run]:
    with get_session() as session:
        stmt = select(Run).order_by(Run.created_at.desc()).limit(limit)  # type: ignore[arg-type]
        return list(session.exec(stmt))


def clear_runs() -> int:
    """Delete all runs. Returns the number of rows deleted."""
    with get_session() as session:
        runs = list(session.exec(select(Run)))
        count = len(runs)
        for run in runs:
            session.delete(run)
        session.commit()
        return count
