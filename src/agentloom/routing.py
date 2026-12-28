"""Pure workspace-to-instance routing and explanation (read-only).

Answers "which governed instance owns this directory (or multi-root workspace), in which
mode, under which domain policy, and why" without loading instance tools, contacting the
network, reading `.env` files, or modifying any repository.
"""

from __future__ import annotations

import os
import re
import subprocess
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

MODES = ("active", "incognito", "dormant")
DOMAIN_POLICIES = ("label", "isolate")
VISIBILITY = ("owner", "shareable")
DEFAULT_REGISTRY = "~/.agentloom/instances.toml"
REGISTRY_ENVS = ("AGENTLOOM_ROUTING_REGISTRY", "LOOM_REGISTRY")

# IDE router target files that must never be committed inside a bound project repository.
ROUTER_TARGETS = (
    "CLAUDE.md",
    "CLAUDE.local.md",
    "AGENTS.md",
    "GEMINI.md",
    ".mcp.json",
    ".cursor/mcp.json",
    ".cursor/rules",
)


class RegistryError(Exception):
    """Raised when a routing registry is missing or invalid."""


def normalize_remote(url: Optional[str]) -> Optional[str]:
    """Return ``host/path`` form of a Git remote without scheme, credentials, port, or ``.git``."""
    if not url:
        return None
    u = url.strip()
    m = re.match(r"^[\w.-]+@([^:/]+):(.+)$", u)
    if m:
        host, path = m.group(1), m.group(2)
    else:
        u = re.sub(r"^[a-zA-Z][\w+.-]*://", "", u)
        u = u.split("@", 1)[1] if "@" in u.split("/", 1)[0] else u
        host, _, path = u.partition("/")
        host = host.split(":", 1)[0]
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return f"{host.lower()}/{path}" if path else host.lower()


def _git(args: list[str], cwd: Path) -> Optional[str]:
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            encoding="utf-8", errors="replace",
            timeout=10,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


@dataclass
class GitInfo:
    top: Optional[str] = None
    remote: Optional[str] = None
    worktree_of: Optional[str] = None


def git_info(path: Path) -> GitInfo:
    top = _git(["rev-parse", "--show-toplevel"], path)
    if not top:
        return GitInfo()
    top_p = Path(top).resolve()
    common = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"], top_p)
    worktree_of = None
    if common and Path(common).resolve() != (top_p / ".git").resolve():
        worktree_of = str(Path(common).resolve().parent)
    remote = normalize_remote(_git(["config", "--get", "remote.origin.url"], top_p))
    return GitInfo(str(top_p), remote, worktree_of)


@dataclass
class Root:
    instance: Optional[str]
    domain: Optional[str]
    mode: str = "active"
    exclude: bool = False
    path: Optional[str] = None
    remote: Optional[str] = None
    sources: list[str] = field(default_factory=list)
    note: str = ""

    def label(self) -> str:
        return self.path or f"remote:{self.remote}"


@dataclass
class Registry:
    path: str
    unbound: str
    instances: dict[str, dict[str, Any]]
    roots: list[Root]


def _expand(p: str) -> str:
    return str(Path(os.path.expandvars(os.path.expanduser(p))))


def default_registry_path() -> str:
    for env_name in REGISTRY_ENVS:
        val = os.environ.get(env_name)
        if val:
            return _expand(val)
    return _expand(DEFAULT_REGISTRY)


def load_registry(path: Optional[str | Path] = None) -> Registry:
    resolved = _expand(str(path)) if path is not None else default_registry_path()
    if not Path(resolved).is_file():
        raise RegistryError(f"routing registry not found: {resolved}")
    with open(resolved, "rb") as fh:
        data = tomllib.load(fh)
    if data.get("version") != 1:
        raise RegistryError("routing registry version must be 1")
    unbound = data.get("defaults", {}).get("unbound", "dormant")
    if unbound not in ("dormant", "incognito"):
        raise RegistryError("defaults.unbound must be dormant or incognito")

    instances: dict[str, dict[str, Any]] = {}
    for name, raw_inst in (data.get("instances") or {}).items():
        inst = dict(raw_inst)
        for key in ("repo", "workspace", "domains"):
            if key not in inst:
                raise RegistryError(f"instance {name}: missing {key}")
        inst["repo"] = _expand(str(inst["repo"]))
        inst.setdefault("domain_policy", "isolate")
        if inst["domain_policy"] not in DOMAIN_POLICIES:
            raise RegistryError(f"instance {name}: domain_policy must be one of {DOMAIN_POLICIES}")
        vis = dict(inst.get("visibility") or {})
        for dom, v in vis.items():
            if dom not in inst["domains"] or v not in VISIBILITY:
                raise RegistryError(
                    f"instance {name}: visibility.{dom} must name a declared domain and be one of {VISIBILITY}"
                )
        inst["visibility"] = vis
        instances[name] = inst

    roots: list[Root] = []
    for i, r in enumerate(data.get("roots") or []):
        if not (r.get("path") or r.get("remote")):
            raise RegistryError(f"roots[{i}]: needs path or remote")
        if not r.get("exclude") and not (r.get("instance") and r.get("domain")):
            raise RegistryError(f"roots[{i}]: needs instance and domain (or exclude = true)")
        mode = r.get("mode", "active")
        if mode not in MODES:
            raise RegistryError(f"roots[{i}]: mode must be one of {MODES}")
        roots.append(
            Root(
                instance=r.get("instance"),
                domain=r.get("domain"),
                mode=mode,
                exclude=bool(r.get("exclude", False)),
                path=_expand(r["path"]) if r.get("path") else None,
                remote=normalize_remote(r.get("remote")),
                sources=list(r.get("sources") or []),
                note=str(r.get("note") or ""),
            )
        )
    return Registry(resolved, unbound, instances, roots)


@dataclass
class Resolution:
    path: str
    mode: str
    instance: Optional[str] = None
    domain: Optional[str] = None
    reason: str = ""
    matched_root: Optional[str] = None
    git_top: Optional[str] = None
    remote: Optional[str] = None
    worktree_of: Optional[str] = None
    visibility: Optional[str] = None
    session_workspace: Optional[str] = None
    cwd_workspace: Optional[str] = None
    sources: list[str] = field(default_factory=list)
    shadowed_roots: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _same(a: Path, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _ancestors(p: Path) -> list[Path]:
    return [p, *p.parents]


def resolve(path: str | Path, reg: Registry) -> Resolution:
    real = Path(_expand(str(path))).resolve()
    if not real.exists():
        raise FileNotFoundError(str(real))
    gi = git_info(real if real.is_dir() else real.parent)
    res = Resolution(
        path=str(real),
        mode=reg.unbound,
        git_top=gi.top,
        remote=gi.remote,
        worktree_of=gi.worktree_of,
        cwd_workspace=gi.remote,
    )

    def conflict(why: str) -> Resolution:
        res.mode, res.instance, res.domain, res.reason = "dormant", None, None, "conflict: " + why
        return res

    path_hits: list[tuple[int, Root]] = []
    for depth, anc in enumerate(_ancestors(real)):
        for r in reg.roots:
            if r.path and _same(anc, r.path):
                path_hits.append((depth, r))
    remote_hits = [r for r in reg.roots if r.remote and not r.path and gi.remote and r.remote == gi.remote]

    def excluded(root: Root) -> Resolution:
        res.mode, res.matched_root = "dormant", root.label()
        res.reason = f"excluded: {root.label()}" + (f" ({root.note})" if root.note else "")
        return res

    best_tied: list[Root] = []
    best = 0
    if path_hits:
        best = min(d for d, _ in path_hits)
        best_tied = [r for d, r in path_hits if d == best]
    for r in best_tied + remote_hits:
        if r.exclude:
            return excluded(r)

    top_depth = next((d for d, a in enumerate(_ancestors(real)) if gi.top and _same(a, gi.top)), None)
    if path_hits and remote_hits and top_depth is not None and best > top_depth:
        res.shadowed_roots = [r.label() for _, r in path_hits]
        path_hits = []

    if path_hits:
        tied = best_tied
        res.shadowed_roots = [r.label() for d, r in path_hits if d != best]
        if len(tied) > 1:
            return conflict(f"{len(tied)} roots registered for the same directory")
        root = tied[0]
        if root.remote and root.remote != gi.remote:
            return conflict(
                f"{root.path} is registered for remote {root.remote}, found {gi.remote or 'no git remote'}"
            )
        for other in remote_hits:
            if (other.instance, other.domain) != (root.instance, root.domain):
                return conflict(
                    f"path root says {root.instance}/{root.domain}, remote root says {other.instance}/{other.domain}"
                )
    elif len({(r.instance, r.domain, r.mode) for r in remote_hits}) > 1:
        return conflict("several remote roots disagree")
    elif remote_hits:
        root = remote_hits[0]
    else:
        res.reason = f"unbound: no registered root covers this path (defaults.unbound = {reg.unbound})"
        return res

    inst = reg.instances.get(root.instance or "")
    if inst is None:
        return conflict(f"root {root.label()} names unknown instance {root.instance}")
    if root.domain not in inst["domains"]:
        return conflict(f"domain {root.domain} is not allowed for instance {root.instance}")

    res.mode, res.instance, res.domain = root.mode, root.instance, root.domain
    res.matched_root, res.sources = root.label(), list(root.sources)
    res.visibility = inst["visibility"].get(root.domain, "shareable")
    res.reason = f"matched {'path' if root.path else 'remote'} root {root.label()}"
    res.session_workspace = inst["workspace"]
    if res.mode != "dormant" and res.cwd_workspace != res.session_workspace:
        res.warnings.append(
            f"session workspace must be pinned: from this directory the runtime would key the "
            f"session to {res.cwd_workspace or 'the directory name'}, not {res.session_workspace}"
        )
    return res


def restrict(mode: str, session_mode: Optional[str]) -> str:
    """Apply a monotonic restriction (a session mode can only narrow the routed mode)."""
    if not session_mode:
        return mode
    if session_mode not in MODES:
        return "dormant"
    return max(mode, session_mode, key=MODES.index)


def resolve_many(paths: list[str | Path], reg: Registry) -> tuple[str, list[Resolution], str]:
    """Resolve one or more workspace roots into an overall mode, per-root results, and reason."""
    if not paths:
        raise ValueError("at least one path is required")
    items = [resolve(p, reg) for p in paths]
    if len(items) == 1:
        return items[0].mode, items, items[0].reason
    if any(r.reason.startswith("conflict") for r in items):
        return "dormant", items, "a workspace root is in conflict"
    instances = {r.instance for r in items}
    if len(instances) > 1:
        return (
            "dormant",
            items,
            "workspace roots belong to different instances (or some are unbound); split the workspace",
        )
    if None in instances:
        for m in ("dormant", "incognito", "active"):
            if m in {r.mode for r in items}:
                return m, items, items[0].reason
    domains = sorted({r.domain for r in items if r.domain is not None})
    why = "all roots resolve to one instance and domain"
    if len(domains) > 1:
        inst_name = items[0].instance
        assert inst_name is not None
        if reg.instances[inst_name]["domain_policy"] != "label":
            return "dormant", items, f"roots span isolated domains {'+'.join(domains)}; split the workspace"
        why = f"one instance; roots span domains {'+'.join(domains)} (labels only, not isolated)"
    modes = {r.mode for r in items}
    for m in ("dormant", "incognito", "active"):
        if m in modes:
            return m, items, why
    return "dormant", items, ""


def tracked_router_targets(res: Resolution, reg: Registry) -> list[str]:
    """List router-managed IDE target files tracked in a bound project repository (read-only)."""
    if not res.git_top or not res.instance:
        return []
    inst_repo = reg.instances[res.instance]["repo"]
    if _same(Path(res.git_top), inst_repo) or (res.worktree_of and _same(Path(res.worktree_of), inst_repo)):
        return []
    out = _git(["ls-files", "--", *ROUTER_TARGETS], Path(res.git_top))
    return sorted(set(out.splitlines())) if out else []


def explain(
    paths: list[str | Path],
    reg: Registry,
    *,
    session_mode: Optional[str] = None,
) -> dict[str, Any]:
    """Return a JSON-serializable routing explanation without mutating any directory."""
    routed_mode, items, reason = resolve_many(paths, reg)
    effective_mode = restrict(routed_mode, session_mode)
    roots_out = []
    for item in items:
        d = asdict(item)
        d["tracked_router_targets"] = tracked_router_targets(item, reg)
        roots_out.append(d)
    return {
        "registry": reg.path,
        "routed_mode": routed_mode,
        "effective_mode": effective_mode,
        "reason": reason,
        "roots": roots_out,
    }


def format_explanation(payload: dict[str, Any]) -> str:
    lines = [
        f"mode: {payload['effective_mode']} (routed: {payload['routed_mode']})",
        f"reason: {payload['reason']}",
    ]
    for r in payload["roots"]:
        who = f"{r['instance']}/{r['domain']}" if r["instance"] else "none"
        lines.append(f"  - {r['path']}: {who} [{r['mode']}] ({r['reason']})")
        if r.get("session_workspace"):
            lines.append(f"    session_workspace: {r['session_workspace']}")
        for w in r.get("warnings") or []:
            lines.append(f"    warning: {w}")
        if r.get("tracked_router_targets"):
            lines.append("    tracked_router_targets: " + ", ".join(r["tracked_router_targets"]))
    return "\n".join(lines)
