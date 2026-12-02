"""Workbench session panels (W3): working-session memory through agentloom-runtime.

Everything goes through ``agentloom_runtime.session.backend.store``, the proxy
that reaches the local database, or a session service when
``AGENTLOOM_SESSION_URL`` is set. The runtime is imported lazily; without it the
panels say how to install it.

Read-only:

- Only the store's read operations are called. ``resume`` is called with
  ``peek=True``, which skips its one write (the host heartbeat).
- Archive search is lexical: no query embedding is computed here, so no
  embedding API is called.
- A local SQLite store is opened only if its file exists, because opening it
  would create it. With no store, the panels say so.
- Actions (fork, park, checkpoint, replay) are shown as commands to copy.

Scope: the instance's agent (``AGENTLOOM_AGENT_ID``, else the manifest's
``instance.id``) in this checkout's workspace. Sessions, transcripts and search
hits for other agents or workspaces are not shown, even on a shared database.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, is_dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

MAX_TURNS = 200
INSTALL_HINT = "pip install agentloom[runtime]"


class SessionsUnavailable(Exception):
    """No session store can be read here; ``reason`` says why and what to do."""

    def __init__(self, reason: str, kind: str):
        super().__init__(reason)
        self.reason = reason
        self.kind = kind  # runtime_missing | no_store | config


class NotFound(Exception):
    """The session or transcript does not exist, or belongs to another agent or workspace."""


@dataclass(frozen=True)
class Identity:
    agent_id: str
    operator_id: str
    workspace_key: str
    lane: str


def _plain(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


class Sessions:
    """One instance root's view of the session store."""

    def __init__(self, root: Path, manifest_agent: Optional[str]):
        self.root = root.resolve()
        self.manifest_agent = manifest_agent

    # -- the store ----------------------------------------------------------------

    def _store(self):
        try:
            from agentloom_runtime.config import load_env
            from agentloom_runtime.session.backend import store
        except ImportError as exc:
            raise SessionsUnavailable(
                f"agentloom-runtime is not installed ({exc.name}); install it with `{INSTALL_HINT}`",
                "runtime_missing") from exc
        # The runtime resolves the instance (and the default SQLite file) from
        # AGENTLOOM_REPO_ROOT; a workbench process serves one instance, so pin it.
        current = os.environ.get("AGENTLOOM_REPO_ROOT")
        if not current or Path(current).resolve() != self.root:
            os.environ["AGENTLOOM_REPO_ROOT"] = str(self.root)
        load_env(self.root)  # the instance's .env; the real environment wins
        return store

    def describe_store(self) -> dict[str, Any]:
        """Which store would be read, without opening it. Raises ``SessionsUnavailable``."""
        store = self._store()
        if store.mode == "remote":
            url = urlparse(os.environ.get("AGENTLOOM_SESSION_URL", ""))
            return {"mode": "remote", "label": f"session service at {url.scheme}://{url.hostname}"
                    + (f":{url.port}" if url.port else ""), "archive": True}
        from agentloom_runtime.db import get_database_settings

        try:
            settings = get_database_settings()
        except RuntimeError as exc:
            raise SessionsUnavailable(str(exc), "config") from exc
        if settings.driver == "sqlite":
            path = Path(settings.path or "")
            if not path.is_file():
                raise SessionsUnavailable(
                    f"no local session store ({self._rel(path)} does not exist). `agentloom init` creates one; "
                    "or set AGENTLOOM_DB_* (MySQL) or AGENTLOOM_SESSION_URL (a session service) in .env",
                    "no_store")
            return {"mode": "sqlite", "label": f"local SQLite store {self._rel(path)}", "archive": False}
        if not (settings.host and settings.database and settings.user):
            raise SessionsUnavailable(
                "no session store configured: set AGENTLOOM_DB_DRIVER=sqlite (local), AGENTLOOM_DB_* "
                "(MySQL) or AGENTLOOM_SESSION_URL (a session service) in .env", "no_store")
        return {"mode": "mysql", "label": f"MySQL {settings.host}:{settings.port}/{settings.database}",
                "archive": True}

    def _rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def identity(self, store) -> Identity:
        from agentloom_runtime.session.identity import detect_workspace_key, resolve_lane, resolve_operator_id

        agent = (os.environ.get("AGENTLOOM_AGENT_ID") or "").strip() or self.manifest_agent
        if not agent:
            raise SessionsUnavailable("no agent id: set AGENTLOOM_AGENT_ID in .env (or instance.id in the manifest)",
                                      "config")
        workspace = store.resolve_workspace_key(detect_workspace_key(self.root))
        return Identity(agent, resolve_operator_id(), workspace, resolve_lane())

    def _open(self):
        info = self.describe_store()
        store = self._store()
        return store, info, self.identity(store)

    # -- panels --------------------------------------------------------------------

    def overview(self) -> dict[str, Any]:
        store, info, ident = self._open()
        pack = store.resume(ident.agent_id, ident.operator_id, ident.workspace_key, ident.lane, host=None, peek=True)
        sessions = store.search_sessions(agent_id=ident.agent_id, workspace_key=ident.workspace_key, limit=200)
        tree = _only_agent(_plain(store.get_workspace_session_tree(ident.workspace_key)), ident.agent_id)
        return {
            "available": True,
            "store": info,
            "identity": asdict(ident),
            "resume": None if pack is None else {
                "text": store.render_resume_pack(pack),
                "session": _plain(pack.session),
                "checkpoint": _plain(pack.checkpoint),
                "live_hosts": _plain(pack.live_hosts),
                "other_lanes": _plain(pack.other_lanes),
            },
            "sessions": [_plain(s) for s in sessions],
            "tree": tree,
            "commands": {
                "resume": "agentloom-session resume" + _lane_flag(ident.lane),
                "checkpoint": 'agentloom-session checkpoint --next "<the next action>"' + _lane_flag(ident.lane),
                "new_lane": 'agentloom-session open --lane <name> --title "<what this lane is for>"',
                "list": "agentloom-session list",
            },
        }

    def session(self, session_id: str) -> dict[str, Any]:
        store, _, ident = self._open()
        record = store.get_session(session_id)
        if record is None or record.agent_id != ident.agent_id or record.workspace_key != ident.workspace_key:
            raise NotFound(session_id)
        return {
            "session": _plain(record),
            "checkpoints": _plain(store.list_checkpoints(session_id, limit=50)),
            "decisions": _plain(store.list_decisions(session_id, limit=100, include_lineage=True)),
            "lineage": _plain(store.get_session_lineage(session_id)),
            "live_hosts": _plain(store.live_hosts(session_id)),
            "commands": {
                "checkpoint": f'agentloom-session checkpoint --session {session_id} --next "<the next action>"',
                "fork": f"agentloom-session open --fork-from {session_id} --reason subtask_branch",
                "park": f"agentloom-session park --session {session_id}",
                "lineage": f"agentloom-session lineage --session {session_id}",
            },
        }

    def transcripts(self, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        store, _, ident = self._open()
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        total = store.count_transcripts(workspace_key=ident.workspace_key, agent_id=ident.agent_id)
        items = store.list_transcripts(workspace_key=ident.workspace_key, agent_id=ident.agent_id,
                                       limit=limit, offset=offset)
        return {"total": total, "offset": offset, "limit": limit, "items": [_plain(t) for t in items]}

    def transcript(self, transcript_id: str, start: Optional[int] = None, around: Optional[int] = None,
                   count: int = MAX_TURNS) -> dict[str, Any]:
        store, _, ident = self._open()
        record = store.get_transcript_record(transcript_id)
        if (record is None or record.workspace_key != ident.workspace_key
                or (record.agent_id and record.agent_id != ident.agent_id)):
            raise NotFound(transcript_id)
        doc = store.load_transcript(transcript_id=transcript_id)
        if doc is None:
            raise NotFound(transcript_id)
        count = max(1, min(int(count), MAX_TURNS))
        turns = doc.turns
        if around is not None:
            half = count // 2
            window = [t for t in turns if around - half <= t.seq <= around + half]
        elif start is not None:
            window = [t for t in turns if t.seq >= start][:count]
        else:
            window = turns[:count]
        seqs = [t.seq for t in turns]
        return {
            "record": _plain(record),
            "title": doc.title,
            "turn_count": len(turns),
            "first_seq": seqs[0] if seqs else None,
            "last_seq": seqs[-1] if seqs else None,
            "turns": [t.to_dict() for t in window],
            "commands": {"replay": f"agentloom-session replay --ref {record.source_ref}"},
        }

    def search(self, query: str, limit: int = 30) -> dict[str, Any]:
        store, _, ident = self._open()
        hits = store.search_archive(query, workspace_key=ident.workspace_key, agent_id=ident.agent_id,
                                    limit=max(1, min(int(limit), 100)))  # no query_vec: lexical only
        return {"query": query, "hits": [{
            "transcript_id": h.transcript_id, "source_ref": h.source_ref, "source_host": h.source_host,
            "seq": h.seq, "seq_start": h.seq_start, "seq_end": h.seq_end, "captured_at": _plain(h.captured_at),
            "score": round(float(h.score), 4), "snippet": h.snippet, "mode": h.search_mode,
            "replay": f"agentloom-session replay --ref {h.source_ref} --around {h.seq}",
        } for h in hits]}


def _lane_flag(lane: str) -> str:
    return "" if lane in ("", "default") else f" --lane {lane}"


def _only_agent(nodes: list[dict[str, Any]], agent_id: str) -> list[dict[str, Any]]:
    """Keep this agent's sessions; another agent's session drops out with its subtree
    promoted, so a fork of it that belongs to this agent still shows."""
    out: list[dict[str, Any]] = []
    for node in nodes or []:
        children = _only_agent(node.get("children") or [], agent_id)
        if node.get("agent_id") == agent_id:
            out.append({**node, "children": children})
        else:
            out.extend(children)
    return out
