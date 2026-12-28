"""Read the installed Runtime's capabilities and existing SQLite migration ledger; with ``--service``, ask the
session service whether it takes this computer's work."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from importlib.util import find_spec
from pathlib import Path
from typing import Any


def inspect_runtime() -> dict[str, Any]:
    from agentloom_runtime.config import load_env
    from agentloom_runtime.db import get_database_settings, migrate
    from agentloom_runtime.db.adapter import SQLiteConnectionAdapter
    from agentloom_runtime.session.codec import OPERATIONS

    load_env()
    groups = set(migrate.GROUPS)
    features = {
        "guarded checkpoints": "checkpoint_capabilities" in OPERATIONS,
        "explicit archives": "archive_transcript" in OPERATIONS and "events" in groups,
        "catalog releases": "owner" in groups
        and find_spec("agentloom_runtime.memory.release_publisher") is not None,
    }
    state: dict[str, Any] = {"features": features, "groups": {}, "backend": "remote",
                             "inspection": hasattr(migrate, "inspect_migrations")}
    if os.environ.get("AGENTLOOM_SESSION_URL"):
        return state
    try:
        settings = get_database_settings()
    except (RuntimeError, ValueError):
        state["backend"] = "unknown"
        return state
    state["backend"] = settings.driver
    if settings.driver != "sqlite":
        return state
    path = Path(settings.path)
    local_groups = [group for group in ("session", "events", "owner", "business") if group in groups]
    if not path.is_file():
        state["groups"] = {group: "pending" for group in local_groups}
        return state
    if not state["inspection"]:
        return state
    with SQLiteConnectionAdapter(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for group in local_groups:
            report = migrate.inspect_migrations(conn, group)
            entries = {row.state for row in report.states}
            if entries & {"changed", "missing"} or report.foreign_filenames:
                state["groups"][group] = "review"
            elif "pending" in entries:
                state["groups"][group] = "pending"
            else:
                state["groups"][group] = "ready"
    return state


def inspect_service() -> dict[str, Any]:
    """One call with this computer's access; it changes nothing. ``problem`` is None when checkpoints will work."""
    from agentloom_runtime.config import load_env
    from agentloom_runtime.session.remote import RemoteStore

    load_env()
    store = RemoteStore.from_env()
    try:
        store.require_checkpoint_events(os.environ.get("AGENTLOOM_AGENT_ID", ""))
    except RuntimeError as exc:  # no answer, no access, or a service without guarded checkpoints
        return {"url": store.url, "problem": str(exc)}
    return {"url": store.url, "problem": None}


def main() -> None:
    print(json.dumps(inspect_service() if "--service" in sys.argv[1:] else inspect_runtime()))


if __name__ == "__main__":
    main()
