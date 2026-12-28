"""A team of instances, partner side: ``agentloom kg sync`` / ``agentloom kg search`` / ``agentloom kg join``.

A partner instance publishes its curated knowledge to the owner's service and searches the team's
knowledge through it. The service holds the store; the partner holds a token
(``AGENTLOOM_MCP_TOKEN`` in ``.env``) and no database credential. The service side is
agentloom-runtime's ``service.team_tools`` (``kg/sync``, ``kg/sync_status``, ``kg/search``).

Configured in ``.agentloom/instance.json``::

    "team": {"owner": "envita-builder", "service_url": "https://example.org/mcp"}

``AGENTLOOM_MCP_URL`` (environment or ``.env``) overrides ``service_url`` on one machine.

A sync is refused, before anything is sent, when:

* ``agents/`` has uncommitted changes (the store would hold knowledge no commit has);
* ``HEAD`` is not pushed (another machine could not pull what the store holds);
* the store's last sync was built from a commit this clone does not have, or that is not an
  ancestor of ``HEAD`` (this clone is behind another machine: a sync would erase newer
  knowledge). The service checks the same thing again with ``expected_last_commit``.

``--force`` skips the three checks; the service records a forced sync.

The token is read from the environment or ``.env``, sent only as ``Authorization: Bearer``,
and never printed: every message this module returns names the variable, not its value.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from agentloom.workbench.operational import OperationalClient, OperationalConfig, OpError, scrub

URL_ENV = "AGENTLOOM_MCP_URL"
TOKEN_ENV = "AGENTLOOM_MCP_TOKEN"
ENROLL = "scripts/enroll_device.py --device <a short name>"
#: What a sync publishes; a change here that is not yet synced is what ``doctor`` warns about.
KNOWLEDGE_PATHS = ("agents",)
SYNC_TIMEOUT_S = 300.0


class TeamError(Exception):
    """A team command cannot go ahead. ``code`` names the reason; the message says what to do."""

    def __init__(self, code: str, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.code, self.message = code, message
        #: The HTTP status the service answered, if any (see ``OpError.status``).
        self.status = status


# --- configuration -----------------------------------------------------------------------------


def endpoint_url(url: str) -> str:
    """The MCP endpoint behind a configured service URL.

    The runtime service answers only ``POST /mcp``. A URL with an empty path (``https://team.example.org``,
    as earlier team scripts wrote it in ``.env`` because they appended ``/mcp`` themselves) is completed
    with ``/mcp``; a URL that names a path is used as written.
    """
    parts = urllib.parse.urlsplit(url.strip())
    if parts.path in ("", "/"):
        parts = parts._replace(path="/mcp")
    return urllib.parse.urlunsplit(parts)


def no_endpoint_hint(url: str) -> str:
    """What to tell the person when the service answers 404/405: the address that was tried and the usual one."""
    parts = urllib.parse.urlsplit(url)
    usual = f"{parts.scheme}://{parts.netloc}/mcp"
    if url.rstrip("/") == usual:
        return f"no MCP endpoint at {url}; check the host and port in {URL_ENV} or team.service_url"
    return f"no MCP endpoint at {url}; the service usually answers at {usual}"


def read_env_file(root: Path) -> dict[str, str]:
    """``KEY=value`` lines of ``<root>/.env`` (no expansion, quotes stripped)."""
    path = root / ".env"
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def environment(root: Path, environ: Optional[Mapping[str, str]] = None) -> dict[str, str]:
    """``.env`` under the process environment: a variable set in the shell wins."""
    return {**read_env_file(root), **{k: v for k, v in (os.environ if environ is None else environ).items() if v}}


@dataclass(frozen=True)
class TeamConfig:
    owner: str
    url: Optional[str]
    env: Mapping[str, str]

    @classmethod
    def load(cls, root: Path, manifest: Optional[Mapping[str, Any]],
             environ: Optional[Mapping[str, str]] = None) -> Optional["TeamConfig"]:
        team = (manifest or {}).get("team")
        if not team:
            return None
        env = environment(root, environ)
        return cls(team["owner"], env.get(URL_ENV) or team.get("service_url"), env)

    def has_token(self) -> bool:
        return bool((self.env.get(TOKEN_ENV) or "").strip())

    def client(self, timeout_s: float = SYNC_TIMEOUT_S) -> OperationalClient:
        if not self.url:
            raise TeamError("no_url", f"no service URL: set team.service_url in the manifest or {URL_ENV} in .env")
        if not self.url.startswith(("http://", "https://")):
            raise TeamError("no_url", f"the service URL must be http(s); check {URL_ENV} or team.service_url")
        if not self.has_token():
            raise TeamError("no_token", f"no token: {access_hint(self.owner)}")
        return OperationalClient(OperationalConfig(endpoint_url(self.url), TOKEN_ENV, None, {}, timeout_s),
                                 environ=self.env)


def require(root: Path, manifest: Optional[Mapping[str, Any]],
            environ: Optional[Mapping[str, str]] = None) -> TeamConfig:
    config = TeamConfig.load(root, manifest, environ)
    if config is None:
        raise TeamError("not_in_team", "this instance is not in a team: `agentloom kg join --owner <instance> "
                                       "--service-url <url>` (or `agentloom init --team-of`)")
    return config


def call(client: OperationalClient, tool: str, arguments: dict) -> dict:
    """One tool call. Transport and tool errors become ``TeamError``; the token never appears."""
    try:
        result = client.call(tool, arguments)
    except OpError as exc:
        message = f"{tool}: {exc.message}"
        if exc.status == 401:
            message = ("this computer's access is wrong, stopped or over (HTTP 401). On a team server, register it again: "
                       f"python3 {ENROLL}; otherwise ask for a new {TOKEN_ENV}")
        if exc.status in (404, 405):  # the token is not the problem: say what was tried
            message += f" ({no_endpoint_hint(client.config.url)})"
        raise TeamError(exc.state, str(scrub(message, client.token())), status=exc.status) from None
    return result if isinstance(result, dict) else {"result": result}


# --- git --------------------------------------------------------------------------------------------


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def head(root: Path) -> str:
    done = _git(root, "rev-parse", "HEAD")
    if done.returncode != 0:
        raise TeamError("no_git", "not a Git repository with a commit; a sync names the commit it was built from")
    return done.stdout.strip()


def uncommitted(root: Path, paths: tuple[str, ...] = KNOWLEDGE_PATHS) -> list[str]:
    done = _git(root, "status", "--porcelain", "--", *paths)
    return [line[3:] for line in done.stdout.splitlines() if line.strip()]


def tracks(root: Path, path: str) -> bool:
    return bool(_git(root, "ls-files", "--", path).stdout.strip())


def unpushed_reason(root: Path) -> Optional[str]:
    """Why ``HEAD`` is not on its upstream, or None when it is."""
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0:
        return "the branch has no upstream: push it (git push -u origin <branch>)"
    if _git(root, "merge-base", "--is-ancestor", "HEAD", "@{u}").returncode != 0:
        return f"HEAD is not on {upstream.stdout.strip()}: push first"
    return None


def known_commit(root: Path, sha: str) -> bool:
    return _git(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def is_ancestor(root: Path, older: str, newer: str) -> bool:
    return _git(root, "merge-base", "--is-ancestor", older, newer).returncode == 0


def changed_since(root: Path, sha: str, paths: tuple[str, ...] = KNOWLEDGE_PATHS) -> Optional[bool]:
    """Whether ``paths`` differ between ``sha`` and ``HEAD``; None when ``sha`` is not in this clone."""
    if not known_commit(root, sha):
        return None
    return _git(root, "diff", "--quiet", sha, "HEAD", "--", *paths).returncode != 0


# --- the chunk set ----------------------------------------------------------------------------


def collect_chunks(root: Path) -> list[dict[str, Any]]:
    """This instance's chunks without framework-managed files and ``:root`` nodes, built by
    agentloom-runtime's extractors in a child process (they resolve the root at import time). Text that looks like
    a credential is refused there, so that it is not sent at all."""
    with tempfile.TemporaryDirectory(prefix="agentloom-kg-") as tmp:
        out = Path(tmp) / "chunks.json"
        code = ("import json, sys\n"
                "from agentloom_runtime.kg.team import TeamSyncRefused, collect_partner_chunks\n"
                "try: out = collect_partner_chunks()\n"
                "except TeamSyncRefused as exc: out = {'code': exc.code, 'message': exc.message}\n"
                "json.dump(out, open(sys.argv[1], 'w', encoding='utf-8'))\n")
        env = dict(os.environ, AGENTLOOM_REPO_ROOT=str(root), PYTHONIOENCODING="utf-8")
        done = subprocess.run([sys.executable, "-c", code, str(out)], cwd=str(root), env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["no output"]
            hint = " (needs agentloom-runtime 0.8 or later)" if "collect_partner_chunks" in done.stderr else ""
            raise TeamError("collect", f"could not build the chunk set{hint}: {tail[0][:200]}")
        built = json.loads(out.read_text(encoding="utf-8"))
        if isinstance(built, dict):
            raise TeamError(built["code"], built["message"])
        return built


# --- sync ---------------------------------------------------------------------------------------------


@dataclass
class SyncOutcome:
    instance_id: Optional[str]
    commit: str
    previous: Optional[str]
    summary: dict[str, int]
    committed: bool
    forced: bool
    chunks: int


def check_tree(root: Path, last: Optional[str], commit: str) -> None:
    """The client half of the stale-clone guard, plus "commit and push first"."""
    dirty = uncommitted(root)
    if dirty:
        raise TeamError("dirty", f"{len(dirty)} uncommitted change(s) under agents/ ({', '.join(dirty[:3])}"
                                 f"{', ...' if len(dirty) > 3 else ''}): commit and push, then sync")
    reason = unpushed_reason(root)
    if reason:
        raise TeamError("unpushed", reason)
    if last and last != commit:
        if not known_commit(root, last):
            raise TeamError("stale", f"the team store was last synced from {last[:12]}, which this clone does not "
                                     "have: another machine synced newer work. Pull, then sync")
        if not is_ancestor(root, last, commit):
            raise TeamError("stale", f"HEAD does not contain {last[:12]}, the commit the team store was last synced "
                                     "from: pull and merge, then sync")


def sync(root: Path, manifest: Optional[Mapping[str, Any]], *, dry_run: bool = False, force: bool = False,
         allow_empty: bool = False, environ: Optional[Mapping[str, str]] = None,
         collect: Callable[[Path], list[dict[str, Any]]] = collect_chunks) -> SyncOutcome:
    config = require(root, manifest, environ)
    client = config.client()
    commit = head(root)
    status = call(client, "kg/sync_status", {})
    if status.get("success") is False:
        raise TeamError("refused", str(status.get("error") or "kg/sync_status failed"))
    last = (status.get("state") or {}).get("last_commit")
    if not force:
        check_tree(root, last, commit)
    chunks = collect(root)
    if not chunks and not last and not allow_empty:
        raise TeamError("nothing", "nothing to publish yet: add a skill or a knowledge page under agents/ first "
                                   "(what the framework brings is not sent)")
    reply = call(client, "kg/sync", {"chunks": chunks, "commit_sha": commit, "expected_last_commit": last,
                                     "force": force, "dry_run": dry_run, "allow_empty": allow_empty})
    if not reply.get("success"):
        raise TeamError(str(reply.get("code") or "refused"), str(reply.get("error") or "kg/sync was refused"))
    return SyncOutcome(reply.get("instance_id"), commit, last, dict(reply.get("summary") or {}),
                       bool(reply.get("committed")), bool(reply.get("forced")), len(chunks))


def search(root: Path, manifest: Optional[Mapping[str, Any]], query: str, *, top_k: int = 5,
           excerpt_chars: Optional[int] = None, environ: Optional[Mapping[str, str]] = None) -> dict:
    config = require(root, manifest, environ)
    reply = call(config.client(timeout_s=60.0), "kg/search", {
        "query": query, "top_k": top_k, **({"max_content_chars": excerpt_chars} if excerpt_chars else {})})
    if reply.get("success") is False:
        raise TeamError("refused", str(reply.get("error") or "kg/search failed"))
    return reply


def read(root: Path, manifest: Optional[Mapping[str, Any]], item: str, *, member: Optional[str] = None,
         kind: Optional[str] = None, environ: Optional[Mapping[str, str]] = None) -> dict:
    """One item with its whole text: this instance's own, or one that is shared with it."""
    config = require(root, manifest, environ)
    which = {"item": item, **({"from": member} if member else {}), **({"kind": kind} if kind else {})}
    try:
        reply = call(config.client(timeout_s=60.0), "kg/read", which)
    except TeamError as exc:
        if "unknown tool" in exc.message.lower():
            raise TeamError("no_such_tool", f"the service of {config.owner} does not send whole items: that takes "
                                            "agentloom-runtime 0.13 or later, and sharing labels") from None
        raise
    if reply.get("success") is False:
        raise TeamError(str(reply.get("code") or "refused"), str(reply.get("error") or "kg/read failed"))
    return reply


def has_own_knowledge(root: Path) -> bool:
    try:
        return bool(collect_chunks(root))
    except TeamError:
        return True  # it cannot be built, so there is something to look at


# --- doctor ------------------------------------------------------------------------------------


def _token_hint(exc: TeamError) -> str:
    """Blame the token only when the evidence points at it: HTTP 401/403, or a service-level refusal.

    Any other HTTP status (404: wrong path, 5xx: service down) says nothing about the token.
    """
    if exc.status is not None:
        return f" (is {TOKEN_ENV} current?)" if exc.status == 403 else ""  # a 401 says so itself
    return {"refused": f" (is {TOKEN_ENV} current?)", "error": " (does the token have scope kg:sync?)"}.get(exc.code, "")


def doctor_checks(root: Path, manifest: Optional[Mapping[str, Any]],
                  environ: Optional[Mapping[str, str]] = None) -> list[tuple[str, str, str]]:
    """Team endpoint, token and sync freshness. Empty for an instance that is not in a team."""
    config = TeamConfig.load(root, manifest, environ)
    if config is None:
        return []
    try:
        client = config.client(timeout_s=20.0)
    except TeamError as exc:
        return [("team service", "fail", exc.message)]
    try:
        status = call(client, "kg/sync_status", {})
    except TeamError as exc:
        return [("team service", "fail", f"{config.owner}: {exc.message}{_token_hint(exc)}")]
    checks = [("team service", "ok", f"{config.owner}: reachable, token accepted for kg:sync "
                                     f"(as {status.get('instance_id')})")]
    last = (status.get("state") or {}).get("last_commit")
    dirty = uncommitted(root)
    if not last:
        checks.append(("team sync", "warn", "never synced: commit, push, `agentloom kg sync`") if has_own_knowledge(root)
                      else ("team sync", "info", "nothing of its own to publish yet"))
    else:
        changed = changed_since(root, last)
        if changed is None:
            checks.append(("team sync", "warn", f"last synced from {last[:12]}, not in this clone: pull"))
        elif changed:
            checks.append(("team sync", "warn", f"agents/ changed since the last sync ({last[:12]}): "
                                                "push, then `agentloom kg sync`"))
        else:
            checks.append(("team sync", "ok", f"agents/ unchanged since the last sync ({last[:12]})"))
    if dirty:
        checks.append(("team sync", "warn", f"{len(dirty)} uncommitted change(s) under agents/ not yet in the "
                                            "team store"))
    return checks


# --- joining ---------------------------------------------------------------------------------------


def access_hint(owner: str) -> str:
    """How this computer gets its token: both kinds of service."""
    return (f"get this computer's access with `python3 {ENROLL}` "
            f"(or, if {owner} sent you a token, put it after {TOKEN_ENV}= in .env)")


def team_block(owner: str, service_url: Optional[str]) -> dict[str, str]:
    from agentloom.instance import validate_manifest

    block = {"owner": owner, **({"service_url": service_url} if service_url else {})}
    validate_manifest({"schema_version": 1, "instance": {"id": "x"}, "team": block}, "team block")
    return block


def env_url_conflict(root: Path, service_url: Optional[str]) -> Optional[str]:
    """The ``.env`` value of ``AGENTLOOM_MCP_URL`` when it points somewhere other than ``service_url``.

    ``.env`` overrides the manifest on one machine, so a join with ``--service-url`` that disagrees with an
    existing ``.env`` value would not take effect there. Compared as endpoints, so ``https://x`` and
    ``https://x/mcp`` agree.
    """
    if not service_url:
        return None
    current = read_env_file(root).get(URL_ENV)
    if current and endpoint_url(current) != endpoint_url(service_url):
        return current
    return None


def add_env_keys(root: Path, service_url: Optional[str]) -> list[str]:
    """Add the team keys to ``.env`` when missing (the token stays empty for the person to fill)."""
    env = root / ".env"
    present = read_env_file(root)
    lines = []
    if URL_ENV not in present and service_url:
        lines.append(f"{URL_ENV}={service_url}")
    if TOKEN_ENV not in present:
        lines.append(f"{TOKEN_ENV}=")
    if lines:
        text = env.read_text(encoding="utf-8") if env.is_file() else ""
        if text and not text.endswith("\n"):
            text += "\n"
        env.write_text(text + "# Team of instances (agentloom kg sync / search); the token comes from the owner\n"
                       + "\n".join(lines) + "\n", encoding="utf-8")
    return [line.split("=", 1)[0] for line in lines]


__all__ = [
    "KNOWLEDGE_PATHS", "TOKEN_ENV", "URL_ENV", "SyncOutcome", "TeamConfig", "TeamError", "access_hint", "add_env_keys",
    "check_tree", "collect_chunks", "doctor_checks", "environment", "read_env_file", "require", "search", "sync",
    "team_block",
]
