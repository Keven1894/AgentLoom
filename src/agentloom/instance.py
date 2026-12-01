"""The instance manifest (``.agentloom/instance.json``) and where an instance's files are.

Every AgentLoom tool reads its coordinates from here, so the framework checks the
instance it is run in, with the graph file names that instance uses.

Instance root
    1. ``$AGENTLOOM_REPO_ROOT``
    2. walk up from the current directory to the first ``.agentloom/instance.json``
    3. walk up from this package to the first ``agents/knowledge-graphs`` (the
       behaviour before the manifest; right for a checkout of AgentLoom itself)

Knowledge graphs
    ``kg.dir`` (default ``agents/knowledge-graphs``) and AgentLoom's canonical file
    names, overridden entry by entry by ``kg.files``; ``null`` means the instance has
    no such graph and the tools skip it. agentloom-runtime reads the same fields.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

MANIFEST_RELPATH = Path(".agentloom") / "instance.json"
SCHEMA_FILE = Path(__file__).resolve().parent / "schemas" / "instance.schema.json"
DEFAULT_KG_DIR = "agents/knowledge-graphs"

#: The canonical layout (``agentloom init`` writes these names).
CANONICAL_KG_FILES: dict[str, str] = {
    "builder-skills": "builder-skills-graph.json",
    "builder-knowledge": "builder-knowledge-graph.json",
    "builder-behaviors": "builder-behaviors-graph.json",
    "domain-skills": "domain-skills-graph.json",
    "domain-knowledge": "domain-knowledge-graph.json",
    "domain-behaviors": "domain-behaviors-graph.json",
    "master": "master-graph.json",
}


class ManifestError(ValueError):
    """The instance manifest exists but is not valid."""


def find_manifest(start: Optional[Path] = None) -> Optional[Path]:
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        path = candidate / MANIFEST_RELPATH
        if path.is_file():
            return path
    return None


def find_root() -> tuple[Path, str]:
    """Return ``(root, how)``; ``how`` is ``env``, ``manifest`` or ``package``."""
    override = os.environ.get("AGENTLOOM_REPO_ROOT", "").strip()
    if override:
        return Path(override).resolve(), "env"
    manifest = find_manifest()
    if manifest is not None:
        return manifest.parent.parent, "manifest"
    here = Path(__file__).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "agents" / "knowledge-graphs").is_dir():
            return candidate, "package"
    return here.parents[2], "package"


def validate_manifest(data: Any, where: str = "instance.json") -> dict[str, Any]:
    """Check a manifest against the JSON Schema; raise ``ManifestError`` listing every problem."""
    import jsonschema

    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(data), key=lambda e: list(e.path))
    if errors:
        lines = [f"  at {'/'.join(str(p) for p in e.path) or '(root)'}: {e.message}" for e in errors]
        raise ManifestError(f"{where} is not a valid instance manifest:\n" + "\n".join(lines))
    return data


def load_manifest(root: Path) -> Optional[dict[str, Any]]:
    path = root / MANIFEST_RELPATH
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ManifestError(f"{path}: not readable JSON ({exc})") from exc
    return validate_manifest(data, str(path))


def kg_dir_for(root: Path, manifest: Optional[dict[str, Any]]) -> Path:
    rel = ((manifest or {}).get("kg") or {}).get("dir") or DEFAULT_KG_DIR
    return (root / rel).resolve()


def kg_files_for(manifest: Optional[dict[str, Any]]) -> dict[str, Optional[str]]:
    files: dict[str, Optional[str]] = dict(CANONICAL_KG_FILES)
    files.update(((manifest or {}).get("kg") or {}).get("files") or {})
    return files


REPO_ROOT, ROOT_SOURCE = find_root()
MANIFEST: Optional[dict[str, Any]] = load_manifest(REPO_ROOT)
KG_DIR = kg_dir_for(REPO_ROOT, MANIFEST)
KG_FILES = kg_files_for(MANIFEST)


def kg_path(name: str) -> Optional[Path]:
    """Path of a logical graph (e.g. ``domain-behaviors``), or ``None`` if this instance has none."""
    fname = KG_FILES.get(name)
    return KG_DIR / fname if fname else None


def kg_paths(*names: str) -> list[Path]:
    """Paths of the named graphs this instance has, in order (absent graphs left out)."""
    return [p for p in (kg_path(n) for n in names) if p is not None]


def _warn_if_checking_elsewhere() -> None:
    """The confusing case: run inside another repository, but checking AgentLoom's own graphs."""
    if ROOT_SOURCE != "package" or os.environ.get("AGENTLOOM_ROOT_NOTE_SHOWN"):
        return
    cwd = Path.cwd().resolve()
    if cwd == REPO_ROOT or REPO_ROOT in cwd.parents:
        return
    print(
        f"[agentloom] note: checking the graphs under {REPO_ROOT} (this package's own checkout), "
        "not the current directory. Add .agentloom/instance.json (`agentloom adopt`) or set "
        "AGENTLOOM_REPO_ROOT to check your repository.",
        file=sys.stderr,
    )
    os.environ["AGENTLOOM_ROOT_NOTE_SHOWN"] = "1"  # subprocesses (run_all) stay quiet


_warn_if_checking_elsewhere()
