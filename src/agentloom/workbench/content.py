"""Workbench content panels (W2): Skills, Plans, Evaluations and Docs.

Configuration is the optional ``workbench`` key of the instance manifest; every
field has a default that fits an ``agentloom init`` instance::

    "workbench": {"plans_dir": "docs/plan", "evaluations_dir": "docs/evaluations",
                  "docs_dirs": ["docs"], "title": "Envita"}

Files are read only through ``PathGuard``: a path must be relative, without
``..`` or hidden parts, and resolve (after symlinks) inside one of the readable
folders. Nothing here writes.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Optional

MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"})
MAX_MARKDOWN_BYTES = 2_000_000
MAX_IMAGE_BYTES = 20_000_000
MAX_INDEXED_FILES = 20_000
SKIPPED_DIRS = frozenset({"node_modules", "__pycache__", "venv", ".venv", "site-packages"})
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
HEADING_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.M)
STATUS_RE = re.compile(r"^\*{0,2}Status\*{0,2}\s*[:：]\*{0,2}\s*(.+?)\s*$", re.M | re.I)


# --- configuration ----------------------------------------------------------------

@dataclass(frozen=True)
class WorkbenchConfig:
    plans_dir: str = "docs/plan"
    evaluations_dir: str = "docs/evaluations"
    docs_dirs: tuple[str, ...] = ("docs",)
    title: Optional[str] = None

    @classmethod
    def from_manifest(cls, manifest: Optional[dict[str, Any]]) -> "WorkbenchConfig":
        raw = (manifest or {}).get("workbench") or {}
        docs = raw.get("docs_dirs")
        return cls(
            plans_dir=_clean_dir(raw.get("plans_dir"), cls.plans_dir),
            evaluations_dir=_clean_dir(raw.get("evaluations_dir"), cls.evaluations_dir),
            docs_dirs=tuple(_clean_dir(d, "docs") for d in docs) if isinstance(docs, list) and docs else ("docs",),
            title=raw.get("title") if isinstance(raw.get("title"), str) and raw.get("title").strip() else None,
        )

    def as_dict(self) -> dict[str, Any]:
        return {"plans_dir": self.plans_dir, "evaluations_dir": self.evaluations_dir,
                "docs_dirs": list(self.docs_dirs), "title": self.title}


def _clean_dir(value: Any, default: str) -> str:
    if not isinstance(value, str) or not value.strip():
        return default
    return value.strip().replace("\\", "/").strip("/") or default


# --- reading files safely -----------------------------------------------------------

class PathGuard:
    """Resolves instance-relative paths, refusing anything outside the readable folders."""

    def __init__(self, root: Path, folders: list[str], root_markdown: bool = True):
        self.root = root.resolve()
        self.folders = [(self.root / f).resolve() for f in dict.fromkeys(folders) if f]
        self.root_markdown = root_markdown  # README.md, CHANGELOG.md, ... at the instance root

    @staticmethod
    def clean(rel: str) -> Optional[PurePosixPath]:
        rel = (rel or "").replace("\\", "/").strip()
        if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or "\x00" in rel:
            return None
        pure = PurePosixPath(rel)
        if any(part in ("..", ".") or part.startswith(".") for part in pure.parts):
            return None
        return pure

    def resolve(self, rel: str, suffixes: frozenset[str]) -> Optional[Path]:
        pure = self.clean(rel)
        if pure is None or pure.suffix.lower() not in suffixes:
            return None
        path = (self.root / pure).resolve()
        if not path.is_file():
            return None
        if any(path.is_relative_to(folder) for folder in self.folders):
            return path
        if self.root_markdown and path.parent == self.root and path.suffix.lower() in MARKDOWN_SUFFIXES:
            return path
        return None

    def readable(self, rel: str) -> bool:
        return self.resolve(rel, MARKDOWN_SUFFIXES | IMAGE_SUFFIXES) is not None


def read_markdown(guard: PathGuard, rel: str) -> dict[str, Any]:
    path = guard.resolve(rel, MARKDOWN_SUFFIXES)
    if path is None:
        return {"path": rel, "error": "not a readable Markdown file in this workbench's folders", "status": 404}
    size = path.stat().st_size
    if size > MAX_MARKDOWN_BYTES:
        return {"path": rel, "error": f"too large to render here ({size / 1e6:.1f} MB); open it in your editor",
                "status": 413}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {"path": path.relative_to(guard.root).as_posix(), "title": title_of(text, path), "text": text,
            "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime))}


def title_of(text: str, path: Path) -> str:
    m = HEADING_RE.search(text[:20_000])
    return m.group(1).strip() if m else path.stem


def _head(path: Path, size: int = 6000) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(size)
    except OSError:
        return ""


def _walk_markdown(base: Path, root: Path, limit: int) -> tuple[list[str], bool]:
    out: list[str] = []
    if not base.is_dir():
        return out, False
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIPPED_DIRS)
        for name in sorted(filenames):
            if Path(name).suffix.lower() in MARKDOWN_SUFFIXES and not name.startswith("."):
                out.append((Path(dirpath) / name).relative_to(root).as_posix())
                if len(out) >= limit:
                    return out, True
    return out, False


# --- Docs: an index built once in the background ----------------------------------------

@dataclass
class DocsIndex:
    """File names only (no reads): a large ``docs/`` can take seconds to walk on Windows."""

    root: Path
    folders: tuple[str, ...]
    files: list[str] = field(default_factory=list)
    state: str = "empty"  # empty | building | ready
    built_at: str = ""
    seconds: float = 0.0
    truncated: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def snapshot(self) -> dict[str, Any]:
        return {"state": self.state, "built_at": self.built_at, "seconds": round(self.seconds, 1),
                "truncated": self.truncated, "limit": MAX_INDEXED_FILES, "folders": list(self.folders),
                "files": self.files if self.state == "ready" else []}

    def ensure(self, rebuild: bool = False) -> dict[str, Any]:
        with self._lock:
            if self.state == "building" or (self.state == "ready" and not rebuild):
                return self.snapshot()
            self.state = "building"
        threading.Thread(target=self._build, daemon=True).start()
        return self.snapshot()

    def _build(self) -> None:
        start = time.time()
        files: list[str] = []
        truncated = False
        for folder in self.folders:
            found, cut = _walk_markdown(self.root / folder, self.root, MAX_INDEXED_FILES - len(files))
            files.extend(found)
            if cut:
                truncated = True
                break
        with self._lock:
            self.files = sorted(dict.fromkeys(files))
            self.truncated = truncated
            self.seconds = time.time() - start
            self.built_at = time.strftime("%H:%M:%S")
            self.state = "ready"


def governance_packs(root: Path, docs_dirs: tuple[str, ...]) -> list[dict[str, Any]]:
    """``docs/governance/<pack>/`` folders that ``agentloom init --pack`` installs."""
    out = []
    for d in docs_dirs:
        gov = root / d / "governance"
        if not gov.is_dir():
            continue
        for pack in sorted(p for p in gov.iterdir() if p.is_dir() and not p.name.startswith(".")):
            files, _ = _walk_markdown(pack, root, 200)
            out.append({"pack": pack.name, "dir": pack.relative_to(root).as_posix(), "files": files})
    return out


# --- Plans ---------------------------------------------------------------------------

def load_plans(root: Path, cfg: WorkbenchConfig) -> dict[str, Any]:
    base = root / cfg.plans_dir
    registry = base / "plan_registry.json"
    if registry.is_file():
        try:
            data = json.loads(registry.read_text(encoding="utf-8"))
            items = data.get("plans") if isinstance(data, dict) else data
            if isinstance(items, list):
                return {"source": "registry", "registry": registry.relative_to(root).as_posix(),
                        "dir": cfg.plans_dir, "plans": _registry_plans(root, items)}
        except (OSError, ValueError):
            pass  # fall back to the folder
    files, truncated = _walk_markdown(base, root, 5000)
    plans = []
    for rel in files:
        path = root / rel
        head = _head(path)
        inside = PurePosixPath(rel).relative_to(PurePosixPath(cfg.plans_dir)).parts
        status = STATUS_RE.search(head)
        date = DATE_RE.search(path.name)
        plans.append({
            "path": rel, "title": title_of(head, path), "date": date.group(1) if date else "",
            "status": status.group(1).strip("* ") if status else "",
            "lifecycle": inside[0] if len(inside) > 1 else "root", "tags": [], "owner": "", "exists": True,
        })
    plans.sort(key=lambda p: (p["date"], p["path"]), reverse=True)
    return {"source": "folder", "registry": None, "dir": cfg.plans_dir, "plans": plans, "truncated": truncated}


def _registry_plans(root: Path, items: list[Any]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            continue
        rel = item["path"].replace("\\", "/")
        if rel in seen:
            continue
        seen[rel] = {
            "path": rel,
            "title": str(item.get("title") or PurePosixPath(rel).stem),
            "date": str(item.get("date") or ""),
            "status": str(item.get("status") or ""),
            "lifecycle": str(item.get("lifecycle") or ""),
            "tags": [str(t) for t in item.get("tags") or [] if isinstance(t, (str, int))],
            "owner": str(item.get("owner") or ""),
            "exists": (root / rel).is_file(),
        }
    return sorted(seen.values(), key=lambda p: (p["date"], p["path"]), reverse=True)


# --- Evaluations --------------------------------------------------------------------------

def load_evaluations(root: Path, cfg: WorkbenchConfig) -> dict[str, Any]:
    base = root / cfg.evaluations_dir
    readme = base / "README.md"
    files, truncated = _walk_markdown(base, root, 2000)
    reports = []
    for rel in files:
        if rel == readme.relative_to(root).as_posix():
            continue
        path = root / rel
        inside = PurePosixPath(rel).relative_to(PurePosixPath(cfg.evaluations_dir))
        date = DATE_RE.search(rel)
        reports.append({"path": rel, "title": title_of(_head(path), path),
                        "folder": inside.parent.as_posix() if inside.parent.parts else "",
                        "date": date.group(1) if date else ""})
    reports.sort(key=lambda r: (r["date"], r["path"]), reverse=True)
    return {"dir": cfg.evaluations_dir, "exists": base.is_dir(),
            "readme": readme.relative_to(root).as_posix() if readme.is_file() else None,
            "reports": reports, "truncated": truncated}


# --- Skills -------------------------------------------------------------------------------

_PATH_MSG = re.compile(r"^(?P<path>[^\s:][^:]*\.md): ")
_NODE_MSG = re.compile(r"^(?P<role>[\w-]+) :: (?P<id>[^:]+(?::[^:\s]+)*): ")
_POINTER_MSG = re.compile(r"^pointer (?P<ptr>\S+) ")
PACK_KEYS = ("pack_status", "source", "generality", "independence", "portability")


def load_skills(root: Path) -> dict[str, Any]:
    from agentloom.skills.config import SkillsConfig
    from agentloom.skills.registry import Registry
    from agentloom.skills.validate import check

    try:
        cfg = SkillsConfig.load(root)
        reg = Registry.load(cfg)
        findings = check(reg).errors
    except Exception as exc:  # noqa: BLE001 - the panel reports a broken configuration
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}

    by_id = reg.nodes_by_id()
    skills: list[dict[str, Any]] = []
    index_by_path: dict[str, int] = {}
    index_by_id: dict[str, int] = {}
    file_ids: set[str] = set()
    for sf in reg.files:
        nodes = by_id.get(sf.id or "", [])
        # The id pattern names the role; older ids (``skill-119``) fall back to the node's graph.
        role = reg.role_of_id(sf.id) or (nodes[0][0].role if len(nodes) == 1 else None)
        node = nodes[0][1] if len(nodes) == 1 else None
        pointers = [f"{d}/{sf.name}/SKILL.md" for d in cfg.pointer_dirs
                    if sf.name and (root / d / sf.name / "SKILL.md").is_file()]
        meta = sf.meta
        entry = {
            "id": sf.id or "", "name": sf.name or "", "title": sf.title, "description": sf.description or "",
            "path": sf.path, "role": role or "", "category": str(meta.get("category") or ""),
            "status": str(meta.get("status") or ""), "audience": str(meta.get("audience") or ""),
            "host_activation": sf.host_activation, "pointers": pointers,
            "pack": {k: meta[k] for k in PACK_KEYS if k in meta},
            "node": {"graph": nodes[0][0].role, "type": node.get("type")} if node else None,
            "has_file": True, "problems": [],
        }
        index_by_path[sf.path] = len(skills)
        if sf.id:
            index_by_id[sf.id] = len(skills)
            file_ids.add(sf.id)
        skills.append(entry)

    # Skill nodes in the graphs with no contract file (common in instances older than the contract).
    for g, node in reg.nodes():
        nid = str(node.get("id", ""))
        if node.get("type") != "skill" or nid in file_ids or nid in index_by_id:
            continue
        index_by_id[nid] = len(skills)
        if isinstance(node.get("path"), str):
            index_by_path.setdefault(node["path"], len(skills))
        skills.append({
            "id": nid, "name": str(node.get("name") or ""), "title": str(node.get("name") or nid),
            "description": str(node.get("description") or ""), "path": str(node.get("path") or ""),
            "role": g.role, "category": str(node.get("category") or ""), "status": str(node.get("status") or ""),
            "audience": "", "host_activation": False, "pointers": [], "pack": {},
            "node": {"graph": g.role, "type": "skill"}, "has_file": False, "problems": [],
        })

    general: list[dict[str, str]] = []
    counts: dict[str, int] = {}
    for inv, msg in findings:
        counts[inv] = counts.get(inv, 0) + 1
        target = None
        if m := _PATH_MSG.match(msg):
            target = index_by_path.get(m.group("path"))
        elif m := _NODE_MSG.match(msg):
            target = index_by_id.get(m.group("id").strip())
        elif m := _POINTER_MSG.match(msg):
            name = PurePosixPath(m.group("ptr")).parent.name
            target = next((i for i, s in enumerate(skills) if s["name"] == name), None)
        item = {"invariant": inv, "message": msg}
        if target is None:
            general.append(item)
        else:
            skills[target]["problems"].append(item)

    return {
        "available": True,
        "config": {"skills_dir": cfg.skills_dir, "folder_is": cfg.folder_is, "graphs": cfg.graphs,
                   "pointer_dirs": cfg.pointer_dirs, "missing_graphs": reg.missing_graphs},
        "skills": skills,
        "findings": {"total": len(findings), "by_invariant": dict(sorted(counts.items())), "general": general},
        "command": f"python -m agentloom.skills validate --root {root}",
    }
