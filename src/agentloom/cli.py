"""``agentloom`` — instance commands.

    agentloom show  [--root DIR]
        Where the tools look: instance root (and how it was found), manifest,
        knowledge-graph directory, and each graph's file (present / missing / absent).

    agentloom adopt [--root DIR] [--id ID] [--name NAME] [--domain DOMAIN] [--write] [--force]
        Describe an existing repository in .agentloom/instance.json. Nothing else is
        changed. Without --write the manifest is only printed.

``init``, ``upgrade`` and ``doctor`` follow in later releases.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from importlib import metadata
from pathlib import Path
from typing import Any, Optional

from agentloom import __version__
from agentloom.instance import (
    CANONICAL_KG_FILES,
    DEFAULT_KG_DIR,
    MANIFEST_RELPATH,
    ManifestError,
    find_root,
    kg_dir_for,
    kg_files_for,
    load_manifest,
    validate_manifest,
)

#: File names some instances used before the canonical layout (checked in order).
LEGACY_NAMES: dict[str, tuple[str, ...]] = {
    "domain-behaviors": ("domain-behaviors.json",),
}

#: Host rule targets -> host name, for the manifest's ``hosts`` list.
HOST_BY_TARGET = (
    (re.compile(r"^AGENTS\.md$"), "agents-md"),
    (re.compile(r"^CLAUDE\.md$"), "claude-code"),
    (re.compile(r"^\.cursor/"), "cursor"),
    (re.compile(r"^\.clinerules/"), "cline"),
    (re.compile(r"^\.github/copilot-instructions\.md$"), "copilot"),
    (re.compile(r"^\.windsurf/"), "windsurf"),
)

_BACKUP = re.compile(r"(\.bak|backup|\.orig)", re.I)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _env_value(root: Path, key: str) -> Optional[str]:
    env = root / ".env"
    if not env.is_file():
        return None
    for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-") or "instance"


def _version(dist: str) -> Optional[str]:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


def detect_kg_files(kg_dir: Path) -> dict[str, Optional[str]]:
    """Overrides needed for this directory: legacy names, absent graphs, and extra graphs."""
    overrides: dict[str, Optional[str]] = {}
    for name, canonical in CANONICAL_KG_FILES.items():
        if (kg_dir / canonical).is_file():
            continue
        legacy = next((alt for alt in LEGACY_NAMES.get(name, ()) if (kg_dir / alt).is_file()), None)
        overrides[name] = legacy  # None -> the instance has no such graph
    claimed = {f for f in CANONICAL_KG_FILES.values()} | {f for f in overrides.values() if f}
    for path in sorted(kg_dir.glob("*.json")):
        if path.name in claimed or _BACKUP.search(path.name):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(data, dict) and "graphType" in data:
            logical = re.sub(r"(-graph)?\.json$", "", path.name)
            overrides.setdefault(logical, path.name)
    return overrides


def detect_skills(root: Path) -> dict[str, str]:
    skills_dir = root / "agents" / "skills"
    if not skills_dir.is_dir():
        return {}
    folders = {p.name for p in skills_dir.iterdir() if p.is_dir()}
    folder_is = "role" if folders and folders <= {"builder", "domain"} else "category"
    return {"dir": "agents/skills", "folder_is": folder_is}


def detect_hosts_and_managed(root: Path) -> tuple[list[str], dict[str, Any]]:
    manifest = root / ".agentloom" / "hostrules.json"
    if not manifest.is_file():
        return [], {}
    data = json.loads(manifest.read_text(encoding="utf-8"))
    hosts: list[str] = []
    managed: dict[str, Any] = {}
    runtime_version = _version("agentloom-runtime")
    for target in data.get("targets", []):
        rel = str(target.get("path", "")).replace("\\", "/")
        for pattern, host in HOST_BY_TARGET:
            if pattern.search(rel) and host not in hosts:
                hosts.append(host)
        path = root / rel
        if rel and path.is_file():
            record = {"owner": "framework", "generator": "agentloom-hostrules", "sha256": _sha256(path)}
            if runtime_version:
                record["version"] = runtime_version
            managed[rel] = record
    return hosts, managed


def build_manifest(root: Path, *, instance_id: Optional[str], name: Optional[str],
                   domain: Optional[str]) -> dict[str, Any]:
    kg_dir = root / DEFAULT_KG_DIR
    if not kg_dir.is_dir():
        raise SystemExit(f"[agentloom adopt] no {DEFAULT_KG_DIR}/ under {root}; nothing to adopt yet")
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "instance": {
            "id": instance_id or _env_value(root, "AGENTLOOM_AGENT_ID") or _slug(root.name),
            "lifecycle": "active",
        },
        "framework": {"agentloom": __version__},
        "template": {"provisioned_from": "agentloom adopt"},
    }
    if name:
        manifest["instance"]["name"] = name
    if domain:
        manifest["instance"]["domain"] = domain
    runtime = _version("agentloom-runtime")
    if runtime:
        manifest["framework"]["agentloom_runtime"] = runtime
    hosts, managed = detect_hosts_and_managed(root)
    if hosts:
        manifest["hosts"] = hosts
    files = detect_kg_files(kg_dir)
    manifest["kg"] = {"dir": DEFAULT_KG_DIR, **({"files": files} if files else {})}
    skills = detect_skills(root)
    if skills:
        manifest["skills"] = skills
    if managed:
        manifest["managed_files"] = managed
    return validate_manifest(manifest, "generated manifest")


def describe(root: Path, manifest: Optional[dict[str, Any]], how: str) -> str:
    kg_dir = kg_dir_for(root, manifest)
    lines = [
        f"instance root : {root}  (found by: {how})",
        f"manifest      : {root / MANIFEST_RELPATH if manifest else 'none (canonical names assumed)'}",
        f"graphs        : {kg_dir}",
    ]
    for logical, fname in kg_files_for(manifest).items():
        if not fname:
            state = "absent (declared null)"
        else:
            state = ("ok      " if (kg_dir / fname).is_file() else "MISSING ") + fname
        lines.append(f"  {logical:18} {state}")
    return "\n".join(lines)


def cmd_show(args: argparse.Namespace) -> int:
    if args.root:
        root, how = Path(args.root).resolve(), "--root"
    else:
        root, how = find_root()
    try:
        manifest = load_manifest(root)
    except ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(describe(root, manifest, how))
    return 0


def cmd_adopt(args: argparse.Namespace) -> int:
    root = Path(args.root or ".").resolve()
    target = root / MANIFEST_RELPATH
    if target.exists() and not args.force:
        print(f"[agentloom adopt] {target} already exists; use --force to replace it", file=sys.stderr)
        return 2
    manifest = build_manifest(root, instance_id=args.id, name=args.name, domain=args.domain)
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    if not args.write:
        print(text, end="")
        print(f"\n[agentloom adopt] dry run; rerun with --write to create {target}", file=sys.stderr)
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"[agentloom adopt] wrote {target}")
    print(describe(root, manifest, "--root"))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="agentloom", description="AgentLoom instance commands")
    sub = ap.add_subparsers(dest="command", required=True)

    p_show = sub.add_parser("show", help="where the tools look (root, manifest, graphs)")
    p_show.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_show.set_defaults(func=cmd_show)

    p_adopt = sub.add_parser("adopt", help="describe an existing repository in .agentloom/instance.json")
    p_adopt.add_argument("--root", help="repository root (default: current directory)")
    p_adopt.add_argument("--id", help="instance id (default: AGENTLOOM_AGENT_ID from .env, else the folder name)")
    p_adopt.add_argument("--name")
    p_adopt.add_argument("--domain")
    p_adopt.add_argument("--write", action="store_true", help="write the manifest (default: print it)")
    p_adopt.add_argument("--force", action="store_true", help="replace an existing manifest")
    p_adopt.set_defaults(func=cmd_adopt)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
