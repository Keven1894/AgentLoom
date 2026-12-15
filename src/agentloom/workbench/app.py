"""The AgentLoom workbench: a local, read-only view of one instance.

``agentloom ui`` serves it on ``127.0.0.1:8760``. Panels: Overview, Knowledge
graph (graph and table), Proposals, Timeline (W1; the Overview also offers Copy Citation); Skills, Plans, Evaluations and
Docs (W2, ``agentloom.workbench.content``); Sessions and Transcripts (W3,
``agentloom.workbench.sessions``, through agentloom-runtime).

Safety rules (decision W4), each covered by a test:

1. It listens on loopback only; ``agentloom ui`` refuses any other address.
2. A request whose ``Host`` is not ``127.0.0.1``, ``localhost`` or ``[::1]`` (at
   the served port) gets 400, which closes DNS rebinding.
3. No CORS headers, and no ``/docs``, ``/redoc`` or ``/openapi.json``.
   ``/api/*`` also requires the ``X-AgentLoom-Workbench`` header, which a page on
   another site cannot send without a CORS preflight this server never grants,
   so other sites cannot even trigger the on-demand checks.
4. Read-only: every route is GET. Actions are shown as commands to copy.
5. The page loads only its own files (Content-Security-Policy ``'self'``);
   Markdown is rendered through DOMPurify in the browser.
6. Documents are read only through ``content.PathGuard``: relative paths inside
   the configured folders (docs, plans, evaluations, skills) or Markdown at the
   instance root; no ``..``, no hidden paths, no symlink escapes. ``/files/`` serves
   images only, under a CSP that forbids scripts (an SVG cannot run code).
7. Sessions are read through the runtime's read operations only (``resume`` with
   ``peek``), archive search is lexical (no embedding call), a missing SQLite
   store is reported rather than created, and only this instance's agent in this
   workspace is shown (``agentloom.workbench.sessions``).

The instance is resolved when the app is created, not at import, so one process
can serve any instance root.
"""

from __future__ import annotations

import json
import re
from importlib import metadata
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agentloom import __version__
from agentloom.instance import MANIFEST_RELPATH, ManifestError, kg_dir_for, load_manifest
from agentloom.workbench import content
from agentloom.workbench import operational
from agentloom.workbench import sessions as session_panels
from agentloom.workbench.graphs import load_graphs

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_PORT = 8760
LOOPBACK_NAMES = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})
API_HEADER = "X-AgentLoom-Workbench"

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
#: Images inside documents: no scripts, no plugins, no framing, whatever the file holds.
FILE_CSP = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox"


def is_loopback_bind(host: str) -> bool:
    return host.strip().strip("[]").lower() in {"127.0.0.1", "localhost", "::1"}


def host_allowed(host_header: str, port: Optional[int]) -> bool:
    """``Host`` must name this machine (and, when known, the served port)."""
    host = (host_header or "").strip().lower()
    if not host:
        return False
    if host.startswith("["):
        name, _, rest = host.partition("]")
        name, port_text = name + "]", rest[1:] if rest.startswith(":") else ""
    elif host.count(":") == 1:
        name, port_text = host.split(":")
    else:
        name, port_text = host, ""
    if name not in LOOPBACK_NAMES:
        return False
    if port is None or not port_text:
        return True
    return port_text == str(port)


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _installed(dist: str) -> Optional[str]:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


# --- data ---------------------------------------------------------------------------

class Instance:
    """One instance root, read fresh on every request (files change while the UI is open)."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self._docs: Optional[content.DocsIndex] = None
        self._ops: Optional[operational.OperationalClient] = None

    def config(self, manifest: Optional[dict[str, Any]] = None) -> content.WorkbenchConfig:
        if manifest is None:
            manifest, _ = self.manifest()
        return content.WorkbenchConfig.from_manifest(manifest)

    def guard(self) -> content.PathGuard:
        manifest, _ = self.manifest()
        cfg = self.config(manifest)
        skills_dir = ((manifest or {}).get("skills") or {}).get("dir", "agents/skills")
        return content.PathGuard(self.root, [*cfg.docs_dirs, cfg.plans_dir, cfg.evaluations_dir, skills_dir])

    def docs_index(self, rebuild: bool = False) -> dict[str, Any]:
        cfg = self.config()
        if self._docs is None or self._docs.folders != cfg.docs_dirs:
            self._docs = content.DocsIndex(self.root, cfg.docs_dirs)
        snap = self._docs.ensure(rebuild=rebuild)
        snap["governance"] = content.governance_packs(self.root, cfg.docs_dirs)
        return snap

    def sessions(self) -> session_panels.Sessions:
        manifest, _ = self.manifest()
        return session_panels.Sessions(self.root, ((manifest or {}).get("instance") or {}).get("id"))



    def operational(self) -> tuple[Optional[operational.OperationalClient], str]:
        """The client for mode C's operational panels, or ``(None, reason)``."""
        manifest, error = self.manifest()
        if manifest is None:
            self._ops = None
            return None, f"the instance manifest is not valid: {error}" if error else "no instance manifest"
        cfg, reason = operational.OperationalConfig.from_manifest(manifest)
        if cfg is None:
            self._ops = None
            return None, reason
        if self._ops is None or self._ops.config != cfg:
            self._ops = operational.OperationalClient(cfg)
        return self._ops, ""

    def manifest(self) -> tuple[Optional[dict[str, Any]], str]:
        try:
            return load_manifest(self.root), ""
        except ManifestError as exc:
            return None, str(exc).splitlines()[0]

    def proposals_dir(self, manifest: Optional[dict[str, Any]]) -> Path:
        return kg_dir_for(self.root, manifest) / "proposals"

    def overview(self) -> dict[str, Any]:
        manifest, error = self.manifest()
        graphs = load_graphs(self.root, manifest)
        inst = (manifest or {}).get("instance") or {}
        fw = (manifest or {}).get("framework") or {}
        proposals = self.proposals_dir(manifest)
        cfg = self.config(manifest)
        return {
            "root": str(self.root),
            "manifest": {"path": MANIFEST_RELPATH.as_posix(), "present": manifest is not None, "error": error},
            "instance": {"id": inst.get("id"), "name": inst.get("name") or inst.get("id") or self.root.name,
                         "title": cfg.title or inst.get("name") or inst.get("id") or self.root.name},
            "workbench": {**cfg.as_dict(), "configured": bool((manifest or {}).get("workbench"))},
            "framework": {
                "agentloom": {"recorded": fw.get("agentloom"), "installed": __version__},
                "agentloom_runtime": {"recorded": fw.get("agentloom_runtime"),
                                      "installed": _installed("agentloom-runtime")},
            },
            "template": (manifest or {}).get("template"),
            "hosts": (manifest or {}).get("hosts") or [],
            "packs": (manifest or {}).get("packs") or [],
            "kg_dir": _rel(self.root, kg_dir_for(self.root, manifest)),
            "graphs": [g.as_dict(self.root) for g in graphs.graphs],
            "totals": {"nodes": len(graphs.nodes), "edges": len(graphs.edges),
                       "duplicate_ids": len(graphs.duplicate_ids),
                       "pending_proposals": len(list(proposals.glob("*.json"))) if proposals.is_dir() else 0},
            "session_mode": session_panels.session_mode_status(),
            "routing": session_panels.routing_status(self.root),
            "managed_files": self.managed_files(manifest),
        }

    def cite(self) -> dict[str, Any]:
        """How to cite what this instance uses (the same text as ``agentloom cite``)."""
        from agentloom import cite

        manifest, _ = self.manifest()
        return cite.as_dict(cite.for_instance(manifest))

    def managed_files(self, manifest: Optional[dict[str, Any]]) -> dict[str, Any]:
        """The ``agentloom upgrade --check`` result, without touching the session store."""
        if manifest is None:
            return {"available": False, "reason": "no instance manifest; run `agentloom adopt` or `agentloom init`"}
        from agentloom.lifecycle import upgrade

        try:
            report = upgrade(self.root, check=True, session_store=False, fetch=False)
        except Exception as exc:  # noqa: BLE001 - the panel reports it instead of failing
            return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
        return {
            "available": True,
            "files": [{"path": a.path, "action": a.action} for a in report.actions],
            "retired": report.retired,
            "packs": report.packs,
            "stale": len(report.stale),
            "conflicts": len(report.conflicts),
        }

    def checks(self) -> list[dict[str, str]]:
        from agentloom.lifecycle import run_checks

        return [{"check": c, "status": s, "detail": d} for c, s, d in run_checks(self.root)]

    def kg_data(self) -> dict[str, Any]:
        manifest, _ = self.manifest()
        g = load_graphs(self.root, manifest)
        return {"graphs": [x.as_dict(self.root) for x in g.graphs], "nodes": g.nodes, "edges": g.edges,
                "duplicate_ids": g.duplicate_ids}

    def proposals(self) -> list[dict[str, Any]]:
        manifest, _ = self.manifest()
        folder = self.proposals_dir(manifest)
        if not folder.is_dir():
            return []
        logs = {p.name: p for p in folder.glob("UPDATE_LOG_*.md")}
        out = []
        for jf in sorted(folder.glob("*.json")):
            try:
                payload = json.loads(jf.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                payload = {"_error": f"not readable JSON: {exc}"}
            m = re.match(r"^\d{8}-\d{6}-(.+)\.json$", jf.name)
            slug = m.group(1) if m else jf.stem
            log_name = next((n for n in sorted(logs) if n.endswith(f"_proposal_{slug}.md")), None)
            out.append({
                "filename": jf.name,
                "slug": slug,
                "node_id": payload.get("id") if isinstance(payload, dict) else None,
                "node_type": payload.get("type") if isinstance(payload, dict) else None,
                "node": payload,
                "update_log_filename": log_name,
                "update_log_text": logs[log_name].read_text(encoding="utf-8") if log_name else "",
                "commands": {
                    "dry_run": f"python -m agentloom.kg.accept_proposal --proposal {jf.name} --dry-run",
                    "accept": f"python -m agentloom.kg.accept_proposal --proposal {jf.name}",
                    "reject": f'python -m agentloom.kg.accept_proposal --proposal {jf.name} --reject "<reason>"',
                },
            })
        return out

    def timeline(self) -> list[dict[str, Any]]:
        manifest, _ = self.manifest()
        folder = self.proposals_dir(manifest)
        if not folder.is_dir():
            return []
        entries = []
        for md in folder.glob("UPDATE_LOG_*.md"):
            text = md.read_text(encoding="utf-8")
            first = text.splitlines()[0] if text else md.name
            m = re.match(r"^UPDATE_LOG_(\d{8})_([A-Za-z]+)_(.+)\.md$", md.name)
            date = m.group(1) if m else ""
            entries.append({
                "filename": md.name,
                "date": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if date else "",
                "kind": m.group(2) if m else "",
                "slug": m.group(3) if m else md.stem,
                "title": first.lstrip("# ").strip(),
                "text": text,
            })
        entries.sort(key=lambda e: (e["date"], e["filename"]), reverse=True)
        return entries


# --- app ----------------------------------------------------------------------------

def _session_call(fn, *args, **kwargs) -> JSONResponse:
    """Run a session-panel read and map the runtime's refusals to clear answers."""
    try:
        return JSONResponse(fn(*args, **kwargs))
    except session_panels.SessionsUnavailable as exc:
        return JSONResponse({"error": exc.reason, "unavailable": exc.kind}, status_code=409)
    except session_panels.NotFound:
        return JSONResponse({"error": "not found for this agent and workspace"}, status_code=404)
    except Exception as exc:  # noqa: BLE001 - runtime classes are imported lazily, so match by name
        name = type(exc).__name__
        # Over a session service the store's error arrives as RemoteError with its name as the code.
        if name == "ArchiveUnavailableError" or getattr(exc, "code", None) == "ArchiveUnavailableError":
            message = getattr(exc, "message", None) or str(exc)
            return JSONResponse({"error": message, "archive_unavailable": True}, status_code=409)
        if name == "RemoteAuthError":
            return JSONResponse({"error": f"the session service refused this token: {exc}"}, status_code=403)
        if name == "RemoteUnsupported":
            return JSONResponse({"error": str(exc), "remote_unsupported": True}, status_code=501)
        return JSONResponse({"error": f"{name}: {exc}"}, status_code=502)


def create_app(root: Path, port: Optional[int] = DEFAULT_PORT) -> FastAPI:
    """The workbench for the instance at ``root``. ``port`` is checked in the ``Host``
    header; ``None`` accepts any port (tests)."""
    inst = Instance(root)
    app = FastAPI(title="AgentLoom workbench", version=__version__,
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if not host_allowed(request.headers.get("host", ""), port):
            response = JSONResponse({"error": "the workbench only answers requests addressed to localhost"},
                                    status_code=400)
        elif request.method not in ("GET", "HEAD"):
            response = JSONResponse({"error": "the workbench is read-only"}, status_code=405)
        elif request.url.path.startswith("/api/") and request.headers.get(API_HEADER) != "1":
            response = JSONResponse({"error": f"API requests need the {API_HEADER} header"}, status_code=403)
        else:
            try:
                response = await call_next(request)
            except Exception as exc:  # noqa: BLE001 - always answer, as JSON
                response = JSONResponse({"error": f"{type(exc).__name__}: {exc}"}, status_code=500)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "root": str(inst.root), "agentloom": __version__}

    @app.get("/api/overview")
    def overview() -> dict:
        return inst.overview()

    @app.get("/api/cite")
    def cite() -> dict:
        return inst.cite()

    @app.get("/api/checks")
    def checks() -> list[dict[str, str]]:
        return inst.checks()

    @app.get("/api/kg")
    def kg() -> dict:
        return inst.kg_data()

    @app.get("/api/proposals")
    def proposals() -> list[dict[str, Any]]:
        return inst.proposals()

    @app.get("/api/timeline")
    def timeline() -> list[dict[str, Any]]:
        return inst.timeline()

    @app.get("/api/skills")
    def skills() -> dict:
        return content.load_skills(inst.root)

    @app.get("/api/plans")
    def plans() -> dict:
        return content.load_plans(inst.root, inst.config())

    @app.get("/api/evaluations")
    def evaluations() -> dict:
        return content.load_evaluations(inst.root, inst.config())

    @app.get("/api/docs")
    def docs(refresh: bool = False) -> dict:
        return inst.docs_index(rebuild=refresh)

    @app.get("/api/doc")
    def doc(path: str):
        result = content.read_markdown(inst.guard(), path)
        status = result.pop("status", 200)
        return JSONResponse(result, status_code=status)

    @app.get("/files/{path:path}")
    def files(path: str):
        target = inst.guard().resolve(path, content.IMAGE_SUFFIXES)
        if target is None or target.stat().st_size > content.MAX_IMAGE_BYTES:
            return JSONResponse({"error": "not an image in this workbench's folders"}, status_code=404)
        response = FileResponse(str(target))
        response.headers["Content-Security-Policy"] = FILE_CSP
        return response

    @app.get("/api/session-status")
    def session_status():
        return JSONResponse(inst.sessions().status())

    @app.get("/api/revisions/status")
    def revisions_status(view: str = "cropped"):
        if view not in session_panels.VIEWS:
            return JSONResponse({"error": f"view must be one of {', '.join(session_panels.VIEWS)}"}, status_code=400)
        from agentloom.kg import revisions

        cropped = view == "cropped"
        sessions = inst.sessions()
        try:
            sessions.describe_store()
            sess_ov = sessions.overview(cropped=cropped)
        except session_panels.SessionsUnavailable as exc:
            sess_ov = {"available": False, "kind": exc.kind, "reason": exc.reason}
        except Exception as exc:  # noqa: BLE001 - status stays advisory and read-only
            sess_ov = {"available": False, "kind": "error", "reason": f"{type(exc).__name__}: {exc}"}
        return JSONResponse(revisions.memory_status_report(inst.root, session_overview=sess_ov, cropped=cropped))

    @app.get("/api/sessions")
    def sessions_overview(view: str = "full"):
        if view not in session_panels.VIEWS:
            return JSONResponse({"error": f"view must be one of {', '.join(session_panels.VIEWS)}"}, status_code=400)
        sessions = inst.sessions()
        try:
            sessions.describe_store()
        except session_panels.SessionsUnavailable as exc:
            # The panel's normal state on an instance without a store (or in dormant mode), not an error.
            return JSONResponse({"available": False, "reason": exc.reason, "kind": exc.kind})
        return _session_call(sessions.overview, cropped=(view == "cropped"))

    @app.get("/api/sessions/{session_id}")
    def session_detail(session_id: str, view: str = "full"):
        if view not in session_panels.VIEWS:
            return JSONResponse({"error": f"view must be one of {', '.join(session_panels.VIEWS)}"}, status_code=400)
        return _session_call(inst.sessions().session, session_id, cropped=(view == "cropped"))

    @app.get("/api/transcripts")
    def transcripts(offset: int = 0, limit: int = 50):
        return _session_call(inst.sessions().transcripts, offset, limit)

    @app.get("/api/transcripts/{transcript_id}")
    def transcript(transcript_id: str, start: Optional[int] = None, around: Optional[int] = None,
                   count: int = session_panels.MAX_TURNS):
        return _session_call(inst.sessions().transcript, transcript_id, start=start, around=around, count=count)

    @app.get("/api/archive/search")
    def archive_search(q: str, limit: int = 30):
        return _session_call(inst.sessions().search, q, limit)

    # --- mode C: operational panels, read server-side from the instance's MCP service ---

    @app.get("/api/ops")
    def ops_status():
        client, reason = inst.operational()
        return JSONResponse(operational.scrub(operational.status(client, reason), client.token() if client else None))

    @app.get("/api/ops/{panel}")
    def ops_panel(panel: str, id: Optional[str] = None):
        client, reason = inst.operational()
        if client is None:
            return JSONResponse({"error": f"operational panels: {reason}", "state": "unconfigured"}, status_code=404)
        if panel not in operational.PANELS:
            return JSONResponse({"error": f"unknown panel {panel!r}", "state": "unconfigured"}, status_code=404)
        token = client.token()
        try:
            data = operational.serve_panel(client, panel, id)
        except operational.OpError as exc:
            code = {"unconfigured": 404, "no_token": 503, "unavailable": 503, "refused": 403}.get(exc.state, 502)
            return JSONResponse(operational.scrub({"error": exc.message, "state": exc.state}, token), status_code=code)
        return JSONResponse(operational.scrub(data, token))

    @app.get("/")
    def index():
        return FileResponse(str(STATIC_DIR / "index.html"))

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app
