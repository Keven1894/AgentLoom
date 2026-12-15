"""Workbench session panels (W3 / D5): working-session memory through agentloom-runtime.

Everything goes through ``agentloom_runtime.session.backend.store``, the proxy
that reaches the local database, or a session service when
``AGENTLOOM_SESSION_URL`` is set. The runtime is imported lazily; without it the
panels say how to install it.

Read-only & mode enforcement:

- Only the store's read operations are called. ``resume`` is called with
  ``peek=True``, which skips its one write (the host heartbeat).
- Archive search is lexical: no query embedding is computed here, so no
  embedding API is called.
- A local SQLite store is opened only if its file exists, because opening it
  would create it. With no store, the panels say so.
- Session participation modes (``active`` / ``incognito`` / ``dormant`` via
  ``AGENTLOOM_SESSION_MODE`` and ``AGENTLOOM_SWITCH_FILE``) are enforced before
  touching any store or service. In ``dormant`` mode (including unknown or
  malformed mode settings, which fail closed), zero store opens or remote
  requests are made.
- ``AGENTLOOM_WORKSPACE`` pins the session workspace key when set.
- Cropped views (``view="cropped"``) reuse the same read-only data with private
  host hints, live machine lists, device lane identifiers, internal token IDs,
  and free-text session progress removed.
- Actions (fork, park, checkpoint, replay) are shown as commands to copy.

Scope: the instance's agent (``AGENTLOOM_AGENT_ID``, else the manifest's
``instance.id``) in this checkout's workspace. Sessions, transcripts and search
hits for other agents or workspaces are not shown, even on a shared database.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, is_dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from agentloom import routing as workspace_routing

MAX_TURNS = 200
INSTALL_HINT = "pip install agentloom[runtime]"
VIEWS = ("full", "cropped")
_MODES = ("active", "incognito", "dormant")
_MODE_ENV = "AGENTLOOM_SESSION_MODE"
_SWITCH_ENV = "AGENTLOOM_SWITCH_FILE"
_WORKSPACE_ENV = "AGENTLOOM_WORKSPACE"
_INTERNAL_FIELDS = frozenset({"source_token_id"})
_PRIVATE_HOST_FIELDS = frozenset({"host_hint", "ide_hint", "workspace_path_hint", "source_token_id"})
_CROPPED_CHECKPOINT_OMIT = frozenset({
    "host_hint",
    "ide_hint",
    "workspace_path_hint",
    "source_token_id",
    "next_action",
    "vcs_status_summary",
    "decisions",
    "payload",
    "transcript_citations",
})


class SessionsUnavailable(Exception):
    """No session store can be read here; ``reason`` says why and what to do."""

    def __init__(self, reason: str, kind: str):
        super().__init__(reason)
        self.reason = reason
        self.kind = kind  # runtime_missing | no_store | config | dormant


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
        return {k: _plain(v) for k, v in value.items() if k not in _INTERNAL_FIELDS}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _fallback_switch_state(now: Optional[float] = None) -> Optional[dict[str, Any]]:
    path = Path(os.environ.get(_SWITCH_ENV) or Path.home() / ".agentloom" / "session-switch.json").expanduser()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return {"mode": "dormant", "until": None, "problem": f"{path} is unreadable"}
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        mode = data["mode"]
        until = data.get("until")
        if mode not in _MODES or (until is not None and (isinstance(until, bool) or not isinstance(until, (int, float)))):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return {"mode": "dormant", "until": None, "problem": f"{path} is malformed"}
    if until is not None and (time.time() if now is None else now) >= until:
        return None
    return {"mode": mode, "until": until}


def session_mode_status() -> dict[str, Any]:
    """Read-only snapshot of the effective session participation mode.

    Delegates to ``agentloom_runtime.session.mode`` when available and falls back
    to identical fail-closed semantics on runtimes prior to mode enforcement.
    """
    try:
        from agentloom_runtime.session import mode as rt_mode
    except ImportError:
        rt_mode = None

    if rt_mode is not None:
        current = rt_mode.session_mode()
        source = rt_mode.mode_source()
        notice = rt_mode.notice()
        can_read = rt_mode.can_read()
        session_can_write = rt_mode.can_write()
        workspace_pinned = rt_mode.pinned_workspace()
    else:
        raw_env = os.environ.get(_MODE_ENV)
        env_norm = (raw_env or "active").strip().lower()
        env_mode = env_norm if env_norm in _MODES else "dormant"
        env_problem = (
            f"{_MODE_ENV}={raw_env!r} is not one of {', '.join(_MODES)}; treated as dormant"
            if raw_env and env_norm not in _MODES
            else None
        )
        switch = _fallback_switch_state()
        current = max(env_mode, switch["mode"], key=_MODES.index) if switch else env_mode
        if switch and _MODES.index(switch["mode"]) >= _MODES.index(env_mode) and switch["mode"] != "active":
            if switch.get("problem"):
                source = f"switch file: {switch['problem']}; treated as dormant (remove or fix the switch file)"
            else:
                until = switch.get("until")
                when = ("until " + time.strftime("%Y-%m-%d %H:%M", time.localtime(until))) if until else "until cleared"
                source = f"session switch ({switch['mode']}), {when}"
        else:
            source = env_problem or f"{_MODE_ENV}={env_mode}"
        notice = None if current == "active" else f"[session memory {current}: {source}]"
        can_read = current in ("active", "incognito")
        session_can_write = current == "active"
        workspace_pinned = (os.environ.get(_WORKSPACE_ENV) or "").strip() or None

    return {
        "mode": current,
        "source": source,
        "notice": notice,
        "can_read": can_read,
        "can_write": False,
        "session_can_write": session_can_write,
        "workspace_pinned": workspace_pinned,
    }


def routing_status(root: Path) -> dict[str, Any]:
    """Read-only, cropped workspace-routing explanation for ``root`` only.

    Never lists other instances or unrelated local paths from the registry.
    """
    reg_path = Path(workspace_routing.default_registry_path())
    if not reg_path.is_file():
        return {"configured": False}
    try:
        reg = workspace_routing.load_registry(reg_path)
        res = workspace_routing.resolve(root, reg)
    except workspace_routing.RegistryError as exc:
        return {"configured": True, "mode": "dormant", "error": str(exc)}
    except OSError as exc:
        return {"configured": True, "mode": "dormant", "error": str(exc)}
    return {
        "configured": True,
        "mode": res.mode,
        "instance": res.instance,
        "domain": res.domain,
        "visibility": res.visibility,
        "session_workspace": res.session_workspace,
        "reason": res.reason,
        "warnings": list(res.warnings),
    }


def mask_lane(lane: Optional[str]) -> Optional[str]:
    """Mask private device default lane identifiers in cropped/shareable views."""
    if isinstance(lane, str) and lane.startswith("dev/"):
        return "device-lane"
    return lane


def _crop_session_record(rec: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not isinstance(rec, dict):
        return rec
    out = {k: v for k, v in rec.items() if k not in _PRIVATE_HOST_FIELDS}
    if "lane" in out:
        out["lane"] = mask_lane(out.get("lane"))
    if "operator_id" in out:
        out["operator_id"] = None
    return out


def _crop_checkpoint_record(cp: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not isinstance(cp, dict):
        return cp
    return {k: v for k, v in cp.items() if k not in _CROPPED_CHECKPOINT_OMIT}


def _crop_other_lane(item: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in item.items() if k not in _PRIVATE_HOST_FIELDS}
    if "lane" in out:
        out["lane"] = mask_lane(out.get("lane"))
    return out


def _crop_tree(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for node in nodes or []:
        cleaned = _crop_session_record(node) or {}
        cleaned["children"] = _crop_tree(node.get("children") or [])
        out.append(cleaned)
    return out


def _crop_capabilities(caps: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not isinstance(caps, dict):
        return None
    out = {
        k: caps[k]
        for k in ("default_lane_policy", "required", "protocol", "storage", "enabled")
        if k in caps
    }
    if "default_lane" in caps:
        out["default_lane"] = mask_lane(caps.get("default_lane"))
    return out


def crop_overview(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a privacy-cropped read-only projection of ``Sessions.overview()``.

    Removes live host inventories, host/IDE hints, device lane identifiers,
    operator IDs, and free-text resume/checkpoint summaries so cropped views do
    not disclose private devices or personal working notes.
    """
    ident = dict(payload.get("identity") or {})
    ident["lane"] = mask_lane(ident.get("lane"))
    ident["operator_id"] = None

    resume = payload.get("resume")
    cropped_resume = None
    if isinstance(resume, dict):
        cropped_resume = {
            "text": None,
            "session": _crop_session_record(resume.get("session")),
            "checkpoint": _crop_checkpoint_record(resume.get("checkpoint")),
            "live_hosts": [],
            "other_lanes": [_crop_other_lane(x) for x in (resume.get("other_lanes") or [])],
        }

    lane_flag = _lane_flag(ident.get("lane") or "") if ident.get("lane") != "device-lane" else ""
    return {
        **payload,
        "view": "cropped",
        "cropped": True,
        "identity": ident,
        "capabilities": _crop_capabilities(payload.get("capabilities")),
        "resume": cropped_resume,
        "sessions": [_crop_session_record(s) for s in (payload.get("sessions") or [])],
        "tree": _crop_tree(payload.get("tree") or []),
        "commands": {
            "resume": "agentloom-session resume" + lane_flag,
            "checkpoint": 'agentloom-session checkpoint --next "<the next action>"' + lane_flag,
            "new_lane": 'agentloom-session open --lane <name> --title "<what this lane is for>"',
            "list": "agentloom-session list",
        },
    }


def crop_session(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a privacy-cropped read-only projection of ``Sessions.session()``."""
    lineage = payload.get("lineage") or {}
    decisions = payload.get("decisions") or []
    return {
        **payload,
        "view": "cropped",
        "cropped": True,
        "session": _crop_session_record(payload.get("session")),
        "checkpoints": [_crop_checkpoint_record(c) for c in (payload.get("checkpoints") or [])],
        "decisions": [],
        "decision_count": len(decisions),
        "lineage": {
            "session": _crop_session_record(lineage.get("session")),
            "ancestors": [_crop_session_record(a) for a in (lineage.get("ancestors") or [])],
            "children": [_crop_session_record(c) for c in (lineage.get("children") or [])],
        },
        "live_hosts": [],
    }


class Sessions:
    """One instance root's view of the session store."""

    def __init__(self, root: Path, manifest_agent: Optional[str]):
        self.root = root.resolve()
        self.manifest_agent = manifest_agent

    # -- the store ----------------------------------------------------------------

    def _require_readable_mode(self) -> dict[str, Any]:
        mode = session_mode_status()
        if not mode["can_read"]:
            raise SessionsUnavailable(
                f"session memory is dormant ({mode['source']}): no session store or service request was sent",
                "dormant",
            )
        return mode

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
        self._require_readable_mode()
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
        pinned = session_mode_status().get("workspace_pinned")
        workspace = store.resolve_workspace_key(pinned or detect_workspace_key(self.root))
        return Identity(agent, resolve_operator_id(), workspace, resolve_lane())

    def _capabilities(self, store, ident: Identity) -> Optional[dict[str, Any]]:
        fn = getattr(store, "checkpoint_capabilities", None)
        if not callable(fn):
            return None
        try:
            raw = fn(ident.agent_id)
        except Exception:  # noqa: BLE001 - capability probing is advisory and read-only
            return None
        if not isinstance(raw, dict):
            return None
        allowed = ("default_lane_policy", "required", "protocol", "storage", "enabled", "default_lane")
        return {k: raw[k] for k in allowed if k in raw}

    def _open(self):
        info = self.describe_store()
        store = self._store()
        return store, info, self.identity(store)

    def status(self) -> dict[str, Any]:
        """Read-only mode, routing, store, and capability summary.

        Makes zero store or remote requests when ``dormant`` or when no store exists.
        """
        mode = session_mode_status()
        routing = routing_status(self.root)
        try:
            info = self.describe_store()
        except SessionsUnavailable as exc:
            return {
                "mode": mode,
                "routing": routing,
                "store": {"available": False, "kind": exc.kind, "reason": exc.reason},
                "capabilities": None,
            }
        store = self._store()
        try:
            ident = self.identity(store)
            caps = _crop_capabilities(self._capabilities(store, ident))
        except SessionsUnavailable as exc:
            return {
                "mode": mode,
                "routing": routing,
                "store": {"available": False, "kind": exc.kind, "reason": exc.reason},
                "capabilities": None,
            }
        return {
            "mode": mode,
            "routing": routing,
            "store": {"available": True, **info},
            "capabilities": caps,
        }

    # -- panels --------------------------------------------------------------------

    def overview(self, *, cropped: bool = False) -> dict[str, Any]:
        mode = self._require_readable_mode()
        store, info, ident = self._open()
        pack = store.resume(ident.agent_id, ident.operator_id, ident.workspace_key, ident.lane, host=None, peek=True)
        sessions = store.search_sessions(agent_id=ident.agent_id, workspace_key=ident.workspace_key, limit=200)
        tree = _only_agent(_plain(store.get_workspace_session_tree(ident.workspace_key)), ident.agent_id)
        payload = {
            "available": True,
            "view": "full",
            "cropped": False,
            "mode": mode,
            "routing": routing_status(self.root),
            "store": info,
            "identity": asdict(ident),
            "capabilities": self._capabilities(store, ident),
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
        return crop_overview(payload) if cropped else payload

    def session(self, session_id: str, *, cropped: bool = False) -> dict[str, Any]:
        store, _, ident = self._open()
        record = store.get_session(session_id)
        if record is None or record.agent_id != ident.agent_id or record.workspace_key != ident.workspace_key:
            raise NotFound(session_id)
        decisions = _plain(store.list_decisions(session_id, limit=100, include_lineage=True))
        payload = {
            "view": "full",
            "cropped": False,
            "session": _plain(record),
            "checkpoints": _plain(store.list_checkpoints(session_id, limit=50)),
            "decisions": decisions,
            "decision_count": len(decisions),
            "lineage": _plain(store.get_session_lineage(session_id)),
            "live_hosts": _plain(store.live_hosts(session_id)),
            "commands": {
                "checkpoint": f'agentloom-session checkpoint --session {session_id} --next "<the next action>"',
                "fork": f"agentloom-session open --fork-from {session_id} --reason subtask_branch",
                "park": f"agentloom-session park --session {session_id}",
                "lineage": f"agentloom-session lineage --session {session_id}",
            },
        }
        return crop_session(payload) if cropped else payload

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
