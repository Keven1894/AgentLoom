"""``agentloom news``: is there anything upstream this instance does not have yet? Code only, nothing is changed.

``upgrade`` compares the instance with the AgentLoom that is *installed*; it cannot know that a newer one exists.
This asks GitHub for the latest release of AgentLoom, agentloom-runtime and co-agenticOS (three small requests to
``api.github.com`` that carry nothing about the instance), and adds what the installed version already knows.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from agentloom import __version__

REPOS = {"agentloom": "Keven1894/AgentLoom", "agentloom-runtime": "Keven1894/agentloom-runtime",
         "co-agenticOS": "Keven1894/co-agenticOS"}
_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True)
class Release:
    name: str
    here: str      # what the instance or this environment uses; "" when it uses none
    latest: str    # "" when it could not be read
    note: str = ""

    @property
    def newer(self) -> bool:
        a, b = _VERSION.match(self.here), _VERSION.match(self.latest)
        return bool(a and b and tuple(map(int, b.groups())) > tuple(map(int, a.groups())))


def fetch_latest(repo: str) -> str:
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": f"agentloom/{__version__}",
                                              "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - fixed https host
        return str(json.loads(response.read(1_000_000)).get("tag_name") or "")


def releases(manifest: Optional[dict[str, Any]], *, offline: bool = False,
             fetch: Callable[[str], str] = fetch_latest) -> list[Release]:
    from agentloom.lifecycle import _runtime_version

    pack = next((p["version"] for p in (manifest or {}).get("packs") or [] if p.get("version")), "")
    here = {"agentloom": f"v{__version__}", "agentloom-runtime": f"v{_runtime_version()}" if _runtime_version() else "",
            "co-agenticOS": pack}
    out = []
    for name, repo in REPOS.items():
        latest, note = "", "not checked (offline)" if offline else ""
        if not offline:
            try:
                latest = fetch(repo)
            except Exception as exc:  # noqa: BLE001 - no network is an answer, not a failure
                note = f"could not check ({type(exc).__name__})"
        out.append(Release(name, here[name], latest, note))
    return out


def news(root: Path, *, offline: bool = False, fetch: Callable[[str], str] = fetch_latest) -> dict[str, Any]:
    from agentloom.instance import load_manifest
    from agentloom.lifecycle import framework_news, upgrade

    manifest = load_manifest(root)
    found = releases(manifest, offline=offline, fetch=fetch)
    out: dict[str, Any] = {
        "releases": [{"name": r.name, "here": r.here, "latest": r.latest, "newer": r.newer, "note": r.note} for r in found],
        "news": [], "same_name": [], "to_update": []}
    if manifest is not None:
        report = upgrade(root, check=True, offline=offline, session_store=False)
        out["news"] = framework_news(manifest)
        out["same_name"] = [a.path for a in report.conflicts]
        out["to_update"] = [a.path for a in report.stale if a not in report.conflicts]
    return out


def format_news(data: dict[str, Any]) -> str:
    lines = []
    for r in data["releases"]:
        state = (f"{r['latest']} is out" if r["newer"] else r["note"] or "current") if r["here"] else "not used here"
        lines.append(f"  {r['name']:<18} {r['here'] or '-':<10} {state}")
    lines += [f"  {line}" for line in data["news"]]
    if data["to_update"]:
        lines.append(f"  {len(data['to_update'])} file(s) would change with the installed version: agentloom upgrade --check")
    for path in data["same_name"]:
        lines.append(f"  {path}: yours and the upstream version differ: agentloom resolve {path} --use upstream|mine")
    return "\n".join(lines)
