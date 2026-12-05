"""``agentloom`` — instance commands.

    agentloom show  [--root DIR]
        Where the tools look: instance root (and how it was found), manifest,
        knowledge-graph directory, and each graph's file (present / missing / absent).

    agentloom adopt [--root DIR] [--id ID] [--name NAME] [--domain DOMAIN] [--write] [--force]
        Describe an existing repository in .agentloom/instance.json. Nothing else is
        changed. Without --write the manifest is only printed.

    agentloom init [DIR] [--name NAME] [--id ID] [--domain DOMAIN] [--hosts a,b] [--layer0 local|none]
        Create a new instance: graphs, the general skill set, the bootstrap source and
        its per-editor rule files, the manifest, and (with agentloom-runtime) a local
        session store with a first checkpoint. Then runs the validators.

    agentloom upgrade [--root DIR] [--check]
        Bring framework-managed files up to this version without touching edited ones
        (an edited file gets the new version beside it as <file>.agentloom-new).
        --check writes nothing and exits 1 if anything would change (CI drift check).

    agentloom doctor [--root DIR]
        Manifest, framework versions, graphs, managed files, session store, validators.

    agentloom cite [--format bibtex|apa|methods] [--root DIR]
        How to cite what this instance uses: AgentLoom, agentloom-runtime and the co-agenticOS
        release of each installed pack, at the versions in use, with their DOIs. bibtex (default)
        prints one entry each; apa prints references; methods prints one sentence for a Methods
        section. Works anywhere, with or without an instance. Notes go to stderr.

    agentloom ui [--root DIR] [--port 8760] [--no-browser]
        The workbench: a local, read-only page for the instance (overview, knowledge
        graph and table, proposals, timeline, skills, plans, evaluations, docs,
        sessions, transcripts).
        Listens on 127.0.0.1 only. Guide: docs/guides/workbench.md.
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
from agentloom.lifecycle import DEFAULT_HOSTS, HOST_TARGETS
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
    from agentloom.lifecycle import content_sha256

    return content_sha256(path.read_text(encoding="utf-8"))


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


def _root(args: argparse.Namespace) -> Path:
    return Path(args.root).resolve() if getattr(args, "root", None) else find_root()[0]


def _print_checks(checks) -> int:
    for name, state, detail in checks:
        mark = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}.get(state, state)
        print(f"[{mark}] {name:<22} {detail}")
    return 1 if any(state == "fail" for _, state, _ in checks) else 0


def cmd_init(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import init

    hosts = tuple(h.strip() for h in args.hosts.split(",") if h.strip())
    packs = tuple(p.strip() for value in args.pack for p in value.split(",") if p.strip())
    report = init(Path(args.dir), name=args.name, instance_id=args.id, domain=args.domain,
                  hosts=hosts, layer0=args.layer0, packs=packs, co_agenticos=args.co_agenticos,
                  co_agenticos_version=args.co_agenticos_version, offline=args.offline,
                  trust_new=args.trust_new_pack_release)
    print(f"[agentloom init] {report.root}")
    for path in report.created:
        print(f"  created  {path}")
    for a in report.upgrade.actions if report.upgrade else []:
        print(f"  {a.action:8} {a.path}  (framework-managed)")
    for line in report.layer0:
        print(f"  layer 0  {line}")
    print()
    return _print_checks(report.checks)


def cmd_upgrade(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import upgrade

    root = _root(args)
    report = upgrade(root, check=args.check, co_agenticos=args.co_agenticos, offline=args.offline,
                     trust_new=args.trust_new_pack_release, to_version=args.co_agenticos_version)
    verb = "would" if args.check else "did"
    for a in report.actions:
        note = f"  ({a.note})" if a.note else ""
        print(f"  {a.action:9} {a.path}{note}")
    for path in report.retired:
        print(f"  retired   {path}  (no longer produced by this version; left in place)")
    if report.migrations:
        print(f"  {report.migrations}")
    if report.packs:
        print(f"  {report.packs}")
    changed = report.stale
    print(f"[agentloom upgrade] {root}: {len(changed)} file(s) {verb} change, "
          f"{len(report.conflicts)} conflict(s)")
    if report.pack_error:
        return 1
    if args.check and changed:
        return 1
    return 1 if report.conflicts else 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import doctor

    return _print_checks(doctor(_root(args), co_agenticos=args.co_agenticos, offline=args.offline))


def cmd_cite(args: argparse.Namespace) -> int:
    from agentloom import cite

    try:
        manifest = load_manifest(_root(args))
    except ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2
    citations = cite.for_instance(manifest)
    print(cite.render(citations, args.format))
    for note in cite.notes(citations):
        print(f"[agentloom cite] note: {note}", file=sys.stderr)
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    from agentloom.workbench import serve

    return serve(_root(args), host=args.host, port=args.port, open_browser=not args.no_browser)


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

    p_init = sub.add_parser("init", help="create a new instance")
    p_init.add_argument("dir", nargs="?", default=".", help="instance directory (default: current)")
    p_init.add_argument("--name")
    p_init.add_argument("--id", help="instance id (default: from the name or folder)")
    p_init.add_argument("--domain")
    p_init.add_argument("--hosts", default=",".join(DEFAULT_HOSTS),
                        help=f"editors to generate rule files for (default: {','.join(DEFAULT_HOSTS)}; "
                             f"choices: {','.join(sorted(HOST_TARGETS))})")
    p_init.add_argument("--layer0", choices=["local", "none"], default="local",
                        help="local: a SQLite session store and a first checkpoint (needs agentloom-runtime)")
    p_init.add_argument("--pack", action="append", default=[],
                        help="co-agenticOS domain pack to install (repeatable), e.g. --pack gis --pack general")
    p_init.add_argument("--co-agenticos", help="co-agenticOS checkout (default: $AGENTLOOM_CO_AGENTICOS; without one, the release is downloaded and verified)")
    p_init.add_argument("--offline", action="store_true",
                     help="never download a co-agenticOS release (also AGENTLOOM_OFFLINE=1)")
    p_init.add_argument("--co-agenticos-version", metavar="vX.Y.Z",
                     help="the co-agenticOS release to fetch when there is no checkout (default: the one this AgentLoom shipped with)")
    p_init.add_argument("--trust-new-pack-release", action="store_true",
                     help="accept a release this AgentLoom has no hash for; its hash is recorded in the manifest")
    p_init.set_defaults(func=cmd_init)

    p_up = sub.add_parser("upgrade", help="update framework-managed files; never overwrites edited ones")
    p_up.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_up.add_argument("--check", action="store_true", help="write nothing; exit 1 if anything would change")
    p_up.add_argument("--co-agenticos", help="co-agenticOS checkout for installed packs "
                      "(default: $AGENTLOOM_CO_AGENTICOS)")
    p_up.add_argument("--offline", action="store_true",
                     help="never download a co-agenticOS release (also AGENTLOOM_OFFLINE=1)")
    p_up.add_argument("--co-agenticos-version", metavar="vX.Y.Z",
                     help="the co-agenticOS release to fetch when there is no checkout (default: the one recorded in the manifest)")
    p_up.add_argument("--trust-new-pack-release", action="store_true",
                     help="accept a release this AgentLoom has no hash for; its hash is recorded in the manifest")
    p_up.set_defaults(func=cmd_upgrade)

    p_doc = sub.add_parser("doctor", help="check the instance")
    p_doc.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_doc.add_argument("--co-agenticos", help="co-agenticOS checkout for installed packs")
    p_doc.add_argument("--offline", action="store_true",
                     help="never download a co-agenticOS release (also AGENTLOOM_OFFLINE=1)")
    p_doc.set_defaults(func=cmd_doctor)

    p_cite = sub.add_parser("cite", help="how to cite AgentLoom and the parts this instance uses (BibTeX, APA, Methods)")
    p_cite.add_argument("--format", choices=["bibtex", "apa", "methods"], default="bibtex",
                        help="bibtex entries (default), APA references, or one Methods sentence")
    p_cite.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_cite.set_defaults(func=cmd_cite)

    p_ui = sub.add_parser("ui", help="open the workbench (local, read-only) in a browser")
    p_ui.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_ui.add_argument("--port", type=int, default=8760)
    p_ui.add_argument("--host", default="127.0.0.1",
                      help="loopback only: 127.0.0.1 (default), localhost or ::1; anything else is refused")
    p_ui.add_argument("--no-browser", action="store_true", help="do not open a browser")
    p_ui.set_defaults(func=cmd_ui)

    args = ap.parse_args(argv)
    from agentloom.packs import PackError

    try:
        return args.func(args)
    except PackError as exc:
        print(f"[agentloom] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
