"""Operational panels (mode C): read an instance's MCP service, server-side, read-only.

Configured in ``.agentloom/instance.json``::

    "workbench": {
      "operational": {
        "url": "http://127.0.0.1:8765/mcp",
        "token_env": "MY_AGENT_TOKEN",
        "agent_env": "MY_AGENT_NAME",
        "panels": {
          "messages": {"tool": "messages/list", "args": {"caller": "{agent}", "limit": 50}},
          "message":  {"tool": "messages/get", "args": {"message_id": "{id}", "caller": "{agent}"}},
          "tasks":    {"tool": "tasks/my_tasks", "args": {"user_id": "user-1"}},
          "projects": {"tool": "projects/list"},
          "team":     {"tool": "teams/members/list", "args": {"team_id": "team-1"}}
        }
      }
    }

Rules:

* **The token stays in this process.** It is read from the environment variable named by
  ``token_env`` and sent as ``Authorization: Bearer``. The browser only ever calls the
  workbench's ``/api/ops/*``; no response, error or log line contains the token or the
  service URL (responses are scrubbed of the token as a last guard).
* **Read-only, failing closed.** A panel may call only a tool the service announces with
  ``annotations.readOnlyHint == true`` in ``tools/list``. Any other tool, an unannotated
  tool, or a tool the service does not offer is refused, and nothing is called.
* **Who sees what is the service's decision**, made from the token (an operator token sees
  everything, a worker token its own records).
* Argument values may use ``{agent}`` (from ``agent_env``) and ``{id}`` (the item asked for).

Failures (service down, no token, a tool error) are reported per panel; the rest of the
workbench is unaffected.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

PANELS = ("messages", "message", "tasks", "projects", "team")
LIST_KEYS = ("messages", "issues", "tasks", "projects", "members", "users", "items", "results", "data")
TOOLS_TTL_S = 300.0
MAX_TEXT = 20000
LARGE = 4 * 2**20  # the most that a service from before agentloom-runtime 0.13 takes in one request


class OpError(Exception):
    """A panel cannot be served. ``state``: unconfigured | no_token | unavailable | refused | error."""

    def __init__(self, state: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.state, self.message = state, message
        #: The HTTP status, when the service answered one: 401/403 mean the token, 404 the path.
        self.status = status


@dataclass(frozen=True)
class PanelSpec:
    tool: str
    args: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OperationalConfig:
    url: str
    token_env: str
    agent_env: Optional[str]
    panels: Mapping[str, PanelSpec]
    timeout_s: float = 20.0

    @classmethod
    def from_manifest(cls, manifest: Optional[Mapping[str, Any]]) -> tuple[Optional["OperationalConfig"], str]:
        """``(config, "")``, or ``(None, reason)`` when absent or invalid."""
        raw = ((manifest or {}).get("workbench") or {}).get("operational")
        if not raw:
            return None, "not configured"
        if not isinstance(raw, Mapping):
            return None, "workbench.operational must be an object"
        url, token_env = raw.get("url"), raw.get("token_env")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            return None, "workbench.operational.url must be an http(s) URL"
        if not isinstance(token_env, str) or not token_env.strip():
            return None, "workbench.operational.token_env must name an environment variable"
        panels: dict[str, PanelSpec] = {}
        for name, spec in (raw.get("panels") or {}).items():
            if name not in PANELS:
                return None, f"unknown panel {name!r}; panels are {', '.join(PANELS)}"
            if not isinstance(spec, Mapping) or not isinstance(spec.get("tool"), str):
                return None, f"panel {name!r} needs a tool"
            panels[name] = PanelSpec(spec["tool"], dict(spec.get("args") or {}))
        agent_env = raw.get("agent_env") if isinstance(raw.get("agent_env"), str) else None
        timeout = float(raw.get("timeout_s") or 20.0)
        return cls(url, token_env.strip(), agent_env, panels, timeout), ""


class OperationalClient:
    """A minimal MCP-over-HTTP client for the workbench process."""

    def __init__(self, config: OperationalConfig, environ: Optional[Mapping[str, str]] = None):
        self.config = config
        self._environ = environ if environ is not None else os.environ
        self._tools: Optional[dict[str, dict]] = None
        self._tools_at = 0.0

    def token(self) -> Optional[str]:
        value = (self._environ.get(self.config.token_env) or "").strip()
        return value or None

    def agent(self) -> str:
        return (self._environ.get(self.config.agent_env) or "").strip() if self.config.agent_env else ""

    def _post(self, method: str, params: dict) -> Any:
        token = self.token()
        if not token:
            raise OpError("no_token", f"set {self.config.token_env} in the workbench's environment")
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, ensure_ascii=False
                          ).encode("utf-8", "replace")
        size = f"; the request was {len(body) / 2**20:.1f} MB, which may be more than it takes" if len(body) > LARGE else ""
        request = urllib.request.Request(self.config.url, data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout_s) as resp:
                reply = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise OpError("unavailable" if exc.code >= 500 else "refused",
                          f"the service answered HTTP {exc.code}{size}", status=exc.code) from None
        except (urllib.error.URLError, OSError, ValueError):
            raise OpError("unavailable", f"the service did not answer{size}") from None
        if reply.get("error"):
            raise OpError("error", str((reply["error"] or {}).get("message") or "the service returned an error")[:300])
        return reply.get("result")

    def tools(self, refresh: bool = False) -> dict[str, dict]:
        """Tool name -> annotations, from ``tools/list`` (cached for a few minutes)."""
        if refresh or self._tools is None or time.monotonic() - self._tools_at > TOOLS_TTL_S:
            result = self._post("tools/list", {}) or {}
            self._tools = {t.get("name"): (t.get("annotations") or {}) for t in result.get("tools") or []}
            self._tools_at = time.monotonic()
        return self._tools

    def read_only(self, tool: str) -> tuple[bool, str]:
        annotations = self.tools().get(tool)
        if annotations is None:
            return False, f"the service does not offer {tool}"
        if annotations.get("readOnlyHint") is not True:
            return False, f"{tool} is not announced as read-only by the service"
        return True, ""

    def call(self, tool: str, arguments: dict) -> Any:
        result = self._post("tools/call", {"name": tool, "arguments": arguments}) or {}
        if result.get("isError"):
            raise OpError("error", _text(result)[:300] or f"{tool} failed")
        text = _text(result)
        try:
            return json.loads(text)
        except ValueError:
            return {"text": text}


def _text(result: Mapping[str, Any]) -> str:
    return "".join(c.get("text", "") for c in result.get("content") or [] if isinstance(c, Mapping))


def _fill(args: Mapping[str, Any], agent: str, item_id: Optional[str]) -> dict:
    out = {}
    for key, value in args.items():
        if isinstance(value, str):
            value = value.replace("{agent}", agent).replace("{id}", item_id or "")
        out[key] = value
    return out


def _s(value: Any, limit: int = 300) -> Optional[str]:
    if value is None or value == "":
        return None
    return str(value)[:limit]


def _first(row: Mapping[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        if row.get(key) not in (None, ""):
            return _s(row.get(key))
    return None


def _rows(result: Any) -> list[dict]:
    if isinstance(result, list):
        return [r for r in result if isinstance(r, dict)]
    if not isinstance(result, Mapping):
        return []
    for key in LIST_KEYS:
        if isinstance(result.get(key), list):
            return [r for r in result[key] if isinstance(r, dict)]
    for value in result.values():
        if isinstance(value, list) and all(isinstance(r, dict) for r in value):
            return value
    return []


def normalize_row(row: Mapping[str, Any]) -> dict:
    return {
        "id": _first(row, "id", "message_id", "task_id", "project_id", "user_id"),
        "title": _first(row, "title", "name", "subject", "full_name", "username"),
        "status": _first(row, "status", "role"),
        "date": _first(row, "updated_at", "created_at", "due_date", "joined_at"),
        "from": _first(row, "reporter", "from", "author", "from_user_id"),
        "to": _first(row, "recipient", "to", "assigned_to_user_id", "to_user_id"),
        "project": _first(row, "project_name", "project_id"),
    }


def normalize_message(result: Any) -> dict:
    record = result.get("message") if isinstance(result, Mapping) and isinstance(result.get("message"), Mapping) \
        else (result if isinstance(result, Mapping) else {})
    replies = record.get("replies") or (result.get("replies") if isinstance(result, Mapping) else None) or []
    return {
        **normalize_row(record),
        "text": _s(record.get("description") or record.get("text") or record.get("content"), MAX_TEXT),
        "replies": [{"author": _first(r, "author", "reporter"), "date": _first(r, "created_at", "timestamp"),
                     "text": _s(r.get("note") or r.get("content") or r.get("text"), MAX_TEXT)}
                    for r in replies if isinstance(r, Mapping)],
    }


def serve_panel(client: OperationalClient, name: str, item_id: Optional[str] = None) -> dict:
    """One panel's data. Raises ``OpError`` when it cannot be served."""
    spec = client.config.panels.get(name)
    if spec is None:
        raise OpError("unconfigured", f"the {name} panel is not configured")
    ok, why = client.read_only(spec.tool)
    if not ok:
        raise OpError("refused", why)
    result = client.call(spec.tool, _fill(spec.args, client.agent(), item_id))
    if isinstance(result, Mapping) and result.get("success") is False:
        raise OpError("error", _s(result.get("error")) or f"{spec.tool} failed")
    if name == "message":
        return {"panel": name, "tool": spec.tool, "message": normalize_message(result)}
    rows = [normalize_row(r) for r in _rows(result)]
    return {"panel": name, "tool": spec.tool, "rows": rows, "count": len(rows)}


def status(client: Optional[OperationalClient], reason: str = "") -> dict:
    """What the overview shows: configured, token present, service reachable, each panel's tool."""
    if client is None:
        return {"configured": False, "reason": reason}
    out: dict[str, Any] = {"configured": True, "token": client.token() is not None, "panels": {}}
    try:
        client.tools()
        out["service"] = "ok"
    except OpError as exc:
        out["service"], out["reason"] = exc.state, exc.message
    for name, spec in client.config.panels.items():
        entry = {"tool": spec.tool}
        if out.get("service") == "ok":
            ok, why = client.read_only(spec.tool)
            entry.update({"read_only": ok, **({"reason": why} if why else {})})
        out["panels"][name] = entry
    return out


def scrub(value: Any, secret: Optional[str]) -> Any:
    """Remove the token from anything about to leave the process (a last guard)."""
    if not secret:
        return value
    text = json.dumps(value)
    return json.loads(text.replace(secret, "***")) if secret in text else value
