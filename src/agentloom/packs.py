"""co-agenticOS domain packs in an AgentLoom instance (``agentloom init --pack``).

A pack (co-agenticOS ``domains/<field>/``) carries a field's governance and its
skills. In an instance:

* ``README.md``, ``governance.md`` and ``evaluation/*.md`` land in
  ``docs/governance/<pack>/``;
* each ``skills/<name>/SKILL.md`` is mapped to the AgentLoom skill contract and
  lands in ``<skills dir>/domain/<name>.md``, where ``agentloom-skills sync``
  gives it a node in the domain skills graph;
* each ``knowledge/<name>.md`` and ``behaviors/<name>.md`` lands in
  ``docs/governance/<pack>/knowledge|behaviors/``. Their graph nodes are only
  *proposed*: a person accepts them, as with any other change to a graph.

When the instance already has a node of the same id, the file lands at that
node's path. A same-name skill, page or rule is therefore a conflict on one
file, and ``agentloom resolve <file> --use upstream|mine`` settles it.

All of them are framework-managed (``generator: pack:<id>``): ``agentloom
upgrade`` follows a new pack version without overwriting what the instance
edited. Only restructured packs (with a ``governance.md``) are accepted.

The pack tree is found through ``--co-agenticos PATH`` or the ``AGENTLOOM_CO_AGENTICOS`` environment
variable, else fetched and verified (``agentloom.packfetch``).

Skill mapping (co-agenticOS -> AgentLoom)
-----------------------------------------
* ``name``, ``description`` and the body are kept.
* ``metadata.id = skill:domain:<name>``, ``category = <pack>``, ``audience = domain``.
* ``status``: seed -> draft, in use -> development, established -> production. The
  original value is kept as ``metadata.pack_status``.
* The pack's evidence labels (``generality``, ``independence``, ``portability``) and
  ``source`` (the pack path) are kept as extra metadata.

Relative links are rewritten: to the copied file when the target lands in the
instance too, otherwise to the file in the co-agenticOS repository on GitHub.
"""

from __future__ import annotations

import os
import posixpath
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from agentloom.skills.contract import dump_frontmatter, split_frontmatter

#: Pack folder -> knowledge-graph node type of the pages in it.
DOC_KINDS = {"knowledge": "knowledge", "behaviors": "behavior"}
REPO_URL = "https://github.com/Keven1894/co-agenticOS/blob/main"
STATUS_MAP = {"seed": "draft", "in use": "development", "established": "production"}
_LINK = re.compile(r"\]\(([^)\s]+)\)")


class PackError(ValueError):
    """A pack cannot be used (missing checkout, unknown pack, or not restructured)."""


def find_co_agenticos(explicit: Optional[str | Path] = None) -> Optional[Path]:
    raw = str(explicit) if explicit else os.environ.get("AGENTLOOM_CO_AGENTICOS", "").strip()
    if not raw:
        return None
    root = Path(raw).resolve()
    if not (root / "domains").is_dir():
        raise PackError(f"{root} is not a co-agenticOS checkout (no domains/ folder)")
    return root


@dataclass
class Resolution:
    """Where the co-agenticOS tree came from, or why there is none."""

    path: Optional[Path]
    how: str  # "checkout" | "cache" | "downloaded" | "unavailable"
    tag: Optional[str] = None
    tree_sha256: Optional[str] = None
    reason: str = ""
    integrity_failed: bool = False


def offline_requested(offline: bool = False) -> bool:
    return offline or os.environ.get("AGENTLOOM_OFFLINE", "").strip().lower() in ("1", "true", "yes")


def resolve_co_agenticos(explicit: Optional[str | Path] = None, *, tag: Optional[str] = None,
                         recorded_sha256: Optional[str] = None, fetch: bool = True, offline: bool = False,
                         trust_new: bool = False, log: Optional[Callable[[str], None]] = None) -> Resolution:
    """The co-agenticOS tree to read packs from. First hit wins:

    1. ``explicit`` (``--co-agenticos PATH``), then ``$AGENTLOOM_CO_AGENTICOS``: used exactly as it is;
    2. the cache, for ``tag``, after re-checking its hash;
    3. a download of ``tag`` (announced, verified), unless ``fetch`` is false or downloads are off
       (``offline`` or ``AGENTLOOM_OFFLINE=1``).

    Never raises for a missing tree: ``Resolution.path`` is ``None`` with a ``reason``, so ``doctor`` can
    report it and ``init`` can refuse. A hash mismatch sets ``integrity_failed``: that is never ignored.
    """
    from agentloom import packfetch

    log = log or packfetch.log_to_stderr
    root = find_co_agenticos(explicit)
    if root is not None:
        return Resolution(root, "checkout", tag=pack_version(root))
    if not tag or not packfetch.TAG_RE.match(tag):
        return Resolution(None, "unavailable", reason=(
            f"no co-agenticOS release to fetch (the manifest records {tag!r}); "
            "point --co-agenticos or AGENTLOOM_CO_AGENTICOS at a checkout"))
    expected = packfetch.PACK_HASHES.get(tag) or recorded_sha256
    if expected is None and not trust_new:
        return Resolution(None, "unavailable", tag=tag, reason=(
            f"co-agenticOS {tag} is not a release this AgentLoom knows. Pass --trust-new-pack-release to "
            "accept it on first use (its hash is then recorded in the manifest), or use a checkout"))
    try:
        got = packfetch.obtain(tag, expected, offline=offline_requested(offline) or not fetch, log=log)
    except packfetch.IntegrityError as exc:
        return Resolution(None, "unavailable", tag=tag, reason=str(exc), integrity_failed=True)
    except packfetch.FetchError as exc:
        return Resolution(None, "unavailable", tag=tag, reason=f"could not fetch co-agenticOS {tag}: {exc}")
    return Resolution(got.path, got.how, tag=tag, tree_sha256=got.tree_sha256)


def pack_dir(co_root: Path, pack_id: str) -> Path:
    directory = co_root / "domains" / pack_id
    if not directory.is_dir():
        available = sorted(p.name for p in (co_root / "domains").iterdir() if p.is_dir())
        raise PackError(f"no pack {pack_id!r} in {co_root}; available: {', '.join(available)}")
    if not (directory / "governance.md").is_file():
        raise PackError(f"pack {pack_id!r} has no governance.md: it has not been restructured as a "
                        "domain pack yet, so it cannot be installed")
    return directory


def pack_version(co_root: Path) -> str:
    marker = co_root / ".agentloom-release"  # a tree AgentLoom fetched into its cache names its release
    if marker.is_file():
        return marker.read_text(encoding="utf-8").strip() or "unknown"
    try:
        done = subprocess.run(["git", "-C", str(co_root), "describe", "--tags", "--always"],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=20)
        return done.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _files(directory: Path, pack_id: str, skills_dir: str,
           node_paths: Mapping[str, str]) -> dict[str, str]:
    """Pack file (repo path, POSIX) -> instance path. ``node_paths``: where the instance keeps a node id already."""
    out: dict[str, str] = {}
    base = f"domains/{pack_id}"
    for name in ("README.md", "governance.md"):
        if (directory / name).is_file():
            out[f"{base}/{name}"] = f"docs/governance/{pack_id}/{name}"
    for path in sorted((directory / "evaluation").glob("*.md")):
        out[f"{base}/evaluation/{path.name}"] = f"docs/governance/{pack_id}/evaluation/{path.name}"
    for path in sorted((directory / "skills").glob("*/SKILL.md")):
        name = path.parent.name
        out[f"{base}/skills/{name}/SKILL.md"] = node_paths.get(f"skill:domain:{name}",
                                                              f"{skills_dir}/domain/{name}.md")
    for folder, kind in DOC_KINDS.items():
        for path in sorted((directory / folder).glob("*.md")):
            out[f"{base}/{folder}/{path.name}"] = node_paths.get(
                f"{kind}:domain:{path.stem}", f"docs/governance/{pack_id}/{folder}/{path.name}")
    return out


def _rewrite_links(text: str, repo_path: str, instance_path: str, mapping: dict[str, str]) -> str:
    def fix(match: re.Match) -> str:
        link = match.group(1)
        if re.match(r"^[a-z][a-z0-9+.-]*:", link) or link.startswith("#"):
            return match.group(0)  # absolute URL, mailto:, or in-page anchor
        target, _, anchor = link.partition("#")
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(repo_path), target))
        suffix = f"#{anchor}" if anchor else ""
        if resolved in mapping:
            rel = posixpath.relpath(mapping[resolved], posixpath.dirname(instance_path) or ".")
            return f"]({rel}{suffix})"
        return f"]({REPO_URL}/{resolved}{suffix})"

    return _LINK.sub(fix, text)


def map_skill(text: str, pack_id: str, repo_path: str) -> str:
    fm, body = split_frontmatter(text)
    if fm is None:
        raise PackError(f"{repo_path}: no frontmatter")
    meta = dict(fm.get("metadata") or {})
    status = str(meta.get("status", "seed"))
    mapped: dict[str, Any] = {
        "id": f"skill:domain:{fm['name']}",
        "category": pack_id,
        "status": STATUS_MAP.get(status, "draft"),
        "audience": "domain",
        "pack_status": status,
        "source": f"co-agenticOS/{posixpath.dirname(repo_path)}",
    }
    for key in ("code", "generality", "independence", "portability"):
        if key in meta:
            mapped[key] = meta[key]
    return dump_frontmatter({"name": fm["name"], "description": fm["description"], "metadata": mapped}) + body


@dataclass(frozen=True)
class PackFile:
    path: str     # in the instance
    content: str
    kind: str     # "page" | "skill" | "knowledge" | "behavior"
    node: Optional[dict[str, Any]] = None  # knowledge and behavior: what is proposed for the graph
    source: str = ""                       # path in co-agenticOS


def _node(kind: str, name: str, front: Optional[dict[str, Any]], pack_id: str, path: str, repo_path: str) -> dict[str, Any]:
    if not front or front.get("name") != name or not front.get("title") or not front.get("description"):
        raise PackError(f"{repo_path}: needs front matter with name ({name}), title and description")
    meta = front.get("metadata") or {}
    node = {"id": f"{kind}:domain:{name}", "title": str(front["title"]), "description": str(front["description"]),
            "category": str(meta.get("category") or pack_id), "path": path}
    if kind == "behavior":
        # A pack brings no validator into the instance, so its rules arrive in the tier that needs none.
        node.update(priority=str(meta.get("priority") or "medium"), related=[str(x) for x in meta.get("related") or []])
    return node


def pack_files(co_root: Path, pack_id: str, skills_dir: str,
               node_paths: Optional[Mapping[str, str]] = None) -> list[PackFile]:
    """Every file one pack contributes to the instance."""
    directory = pack_dir(co_root, pack_id)
    mapping = _files(directory, pack_id, skills_dir, node_paths or {})
    out = []
    for repo_path, path in mapping.items():
        text = (co_root / repo_path).read_text(encoding="utf-8")
        folder = repo_path.split("/")[2] if repo_path.count("/") > 2 else ""
        kind, node = "page", None
        if folder == "skills":
            kind, text = "skill", map_skill(text, pack_id, repo_path)
        elif folder in DOC_KINDS:
            kind = DOC_KINDS[folder]
            front, text = split_frontmatter(text)
            node = _node(kind, Path(repo_path).stem, front, pack_id, path, repo_path)
            text = text.lstrip("\n")
        out.append(PackFile(path, _rewrite_links(text, repo_path, path, mapping), kind, node, repo_path))
    return out


def expected_pack_files(co_root: Path, pack_id: str, skills_dir: str) -> list[tuple[str, str]]:
    """``(instance path, content)`` for every file one pack contributes to a new instance."""
    return [(f.path, f.content) for f in pack_files(co_root, pack_id, skills_dir)]
