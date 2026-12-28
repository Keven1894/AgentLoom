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

        --add SKILL installs a built-in skill the instance lacks; --add-pack PACK a domain pack.

    agentloom resolve <file> [--yes] [--use upstream|mine]
        Record that an upgrade conflict on <file> was merged, so doctor and upgrade stop reporting it.
        Refuses while <file>.agentloom-new is still there unless --yes (it is then removed).
        --use decides at once: take the upstream version, or keep yours.

    agentloom news [--offline] [--json]
        What is new upstream: releases of AgentLoom, agentloom-runtime and co-agenticOS, built-in skills
        this instance does not have, files of the same name as an upstream one. Changes nothing.

    agentloom exchange push|publish|pull|apply
        Send a skill up to co-agenticOS, or take upstream changes in: code checks, models of different
        vendors review, a named person approves. Guide: docs/guides/skill-exchange.md.

    agentloom doctor [--root DIR]
        Manifest, framework versions, graphs, managed files, session store, validators.

    agentloom cite [--format bibtex|apa|methods] [--root DIR]
        How to cite what this instance uses: AgentLoom, agentloom-runtime and the co-agenticOS
        release of each installed pack, at the versions in use, with their DOIs. bibtex (default)
        prints one entry each; apa prints references; methods prints one sentence for a Methods
        section. Works anywhere, with or without an instance. Notes go to stderr.

    agentloom init ... --team-of OWNER [--service-url URL]
    agentloom kg join --owner OWNER [--service-url URL]
        A team of instances: this instance becomes a partner in OWNER's team (the manifest's
        ``team`` block, the bootstrap's team section, the .env keys). Guide: docs/guides/team-of-instances.md.

    agentloom kg sync [--dry-run] [--force] [--allow-empty]
        Publish agents/ at HEAD to the owner's team store, with the token in .env. Refused for
        uncommitted or unpushed work and for a clone behind the last sync (exit 3).

    agentloom kg search "<query>" [--top-k N] [--json]
        This instance's knowledge plus what others shared with it; each hit names its instance.

    agentloom kg read ITEM [--from MEMBER] [--kind kg_node|plan_doc] [--json]
        One item with its whole text, from a service with sharing labels (agentloom-runtime 0.13 or later).

    agentloom ui [--root DIR] [--port 8760] [--no-browser]
        The workbench: a local, read-only page for the instance (overview, knowledge
        graph and table, proposals, timeline, skills, plans, evaluations, docs,
        sessions, transcripts).
        Listens on 127.0.0.1 only. Guide: docs/guides/workbench.md.

    agentloom route status [PATH ...] [--registry FILE] [--session-mode MODE] [--json]
        Explain which governed instance, domain, and session mode apply to one or more
        directories without loading instance tools or modifying any repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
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
    if manifest:
        lines.insert(1, f"instance      : {manifest['instance']['id']}")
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
                  trust_new=args.trust_new_pack_release, team_of=args.team_of, service_url=args.service_url)
    print(f"[agentloom init] {report.root}")
    for path in report.created:
        print(f"  created  {path}")
    for a in report.upgrade.actions if report.upgrade else []:
        print(f"  {a.action:8} {a.path}  (framework-managed)")
    for line in report.layer0:
        print(f"  layer 0  {line}")
    for line in report.team:
        print(f"  team     {line}")
    print()
    return _print_checks(report.checks)


def cmd_upgrade(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import upgrade

    root = _root(args)
    report = upgrade(root, check=args.check, co_agenticos=args.co_agenticos, offline=args.offline,
                     trust_new=args.trust_new_pack_release, to_version=args.co_agenticos_version,
                     add=tuple(args.add), add_packs=tuple(args.add_pack))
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
    if report.conflicts:
        print("  next: merge what you want from each <file>.agentloom-new, then `agentloom resolve <file>` "
              "so the conflict is recorded as dealt with; or decide at once with "
              "`agentloom resolve <file> --use upstream` or `--use mine`")
    if report.proposals:
        print(f"  {len(report.proposals)} knowledge or rule proposal(s) from packs wait for a person: "
              "python -m agentloom.kg.accept_proposal --proposal <file>")
        for name in report.proposals:
            print(f"    {name}")
    for line in report.news:
        print(f"  news: {line}")
    if report.pack_error:
        return 1
    if args.check and changed:
        return 1
    return 1 if report.conflicts else 0


def cmd_resolve(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import resolve

    root = _root(args)
    result = resolve(root, args.path, confirm=args.yes, use=args.use, co_agenticos=args.co_agenticos,
                     offline=args.offline)
    print(f"[agentloom resolve] {result.path}: {result.action}; {result.note}")
    return 1 if result.action == "refused" else 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import doctor

    return _print_checks(doctor(_root(args), co_agenticos=args.co_agenticos, offline=args.offline))


def cmd_news(args: argparse.Namespace) -> int:
    from agentloom.news import format_news, news

    root = _root(args)
    data = news(root, offline=args.offline)
    print(json.dumps(data, indent=2) if args.json else f"[agentloom news] {root}\n{format_news(data)}")
    return 0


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


def _team_root(args: argparse.Namespace) -> tuple[Path, Optional[dict[str, Any]]]:
    root = _root(args)
    return root, load_manifest(root)


def cmd_kg_sync(args: argparse.Namespace) -> int:
    from agentloom import team

    root, manifest = _team_root(args)
    try:
        out = team.sync(root, manifest, dry_run=args.dry_run, force=args.force, allow_empty=args.allow_empty)
    except team.TeamError as exc:
        if exc.code == "nothing":  # not a failure: a new instance has not learned anything yet
            print(f"[agentloom kg sync] {exc.message}")
            return 0
        print(f"[agentloom kg sync] refused ({exc.code}): {exc.message}", file=sys.stderr)
        return 3 if exc.code in ("stale", "dirty", "unpushed") else 2
    s = out.summary
    verb = "would write" if not out.committed else "wrote"
    print(f"[agentloom kg sync] {out.instance_id} @ {out.commit[:12]}: {out.chunks} chunk(s); {verb} "
          f"insert {s.get('insert', 0)}, update {s.get('update', 0)}, unchanged {s.get('unchanged', 0)}, "
          f"delete {s.get('delete', 0)}" + ("  (forced)" if out.forced else ""))
    if out.previous and out.previous != out.commit:
        print(f"  previous sync: {out.previous[:12]}")
    return 0


def cmd_kg_search(args: argparse.Namespace) -> int:
    from agentloom import team

    root, manifest = _team_root(args)
    try:
        reply = team.search(root, manifest, args.query, top_k=args.top_k, excerpt_chars=None if args.json else 600)
    except team.TeamError as exc:
        print(f"[agentloom kg search] {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(reply, indent=2, ensure_ascii=False))
        return 0
    results = reply.get("results") or []
    print(f"[agentloom kg search] {len(results)} result(s) ({reply.get('view', '?')} view)")
    for r in results:
        score, item, title = r.get("score"), r.get("node_id"), r.get("topic") or r.get("node_id")
        print(f"\n[{r.get('instance_id')}] {title}" + (f"  ({score:.2f})" if isinstance(score, (int, float)) else "")
              + (f"  {item}" if item and item != title else ""))
        excerpt = " ".join(str(r.get("excerpt") or "").split())
        if excerpt:
            print(f"  {excerpt[:600]}")
        if r.get("whole") is False:  # a service without ``kg/read`` does not say
            print(f"  All of it: agentloom kg read {shlex.quote(str(item))} --from {r.get('instance_id')}"
                  + (f" --kind {r['kind']}" if r.get("kind", "kg_node") != "kg_node" else ""))
    return 0


def cmd_kg_read(args: argparse.Namespace) -> int:
    from agentloom import team

    root, manifest = _team_root(args)
    try:
        reply = team.read(root, manifest, args.item, member=args.member, kind=args.kind)
    except team.TeamError as exc:
        print(f"[agentloom kg read] {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(reply, indent=2, ensure_ascii=False))
        return 0
    print(f"[{reply['instance_id']}] {reply.get('topic') or reply['item_id']}  {reply['item_id']}  "
          f"({', '.join(reply.get('audience') or [])})\n\n{reply['text']}")
    if reply.get("truncated"):
        print("\n[agentloom kg read] only the beginning: the team's store has no more of this page")
    return 0


def cmd_kg_join(args: argparse.Namespace) -> int:
    from agentloom.lifecycle import join_team
    from agentloom.team import URL_ENV, access_hint, env_url_conflict, tracks

    root = _root(args)
    report, added = join_team(root, args.owner, args.service_url)
    overriding = env_url_conflict(root, args.service_url)
    if overriding:
        print(f"  warning   .env sets {URL_ENV}={overriding}, which overrides --service-url {args.service_url} "
              "on this machine; edit or remove it in .env")
    for a in report.actions:
        if a.action != "unchanged":
            print(f"  {a.action:9} {a.path}")
    if added:
        print(f"  .env      added {', '.join(added)}")
    if tracks(root, ".venv"):
        print("  git       has .venv, which does not work on another computer. Take it out of the next commit:\n"
              "            git rm -r -q --cached .venv")
    print(f"[agentloom kg join] {root}: partner in the team of {args.owner}; "
          f"{len(report.conflicts)} conflict(s)")
    print(f"  next: {access_hint(args.owner)}; then commit, push and `agentloom kg sync`")
    return 1 if report.conflicts else 0


def cmd_ui(args: argparse.Namespace) -> int:
    from agentloom.workbench import serve

    return serve(_root(args), host=args.host, port=args.port, open_browser=not args.no_browser)


def cmd_route_status(args: argparse.Namespace) -> int:
    from agentloom import routing

    try:
        reg = routing.load_registry(args.registry)
        paths = args.paths or [str(Path.cwd())]
        payload = routing.explain(paths, reg, session_mode=args.session_mode)
    except (routing.RegistryError, FileNotFoundError, ValueError) as exc:
        print(f"[agentloom route] {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(routing.format_explanation(payload))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    from agentloom.console import use_utf8

    use_utf8()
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
    p_init.add_argument("--team-of", metavar="OWNER",
                        help="make the instance a partner in OWNER's team (agentloom kg sync / search)")
    p_init.add_argument("--service-url", metavar="URL", help="the owner's MCP endpoint, with --team-of")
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
    p_up.add_argument("--add", action="append", default=[], metavar="SKILL",
                      help="also install this built-in skill the instance does not have yet (repeatable, or: all)")
    p_up.add_argument("--add-pack", action="append", default=[], metavar="PACK",
                      help="also install this co-agenticOS domain pack (repeatable)")
    p_up.set_defaults(func=cmd_upgrade)

    p_res = sub.add_parser("resolve", help="record that an upgrade conflict on a managed file has been merged")
    p_res.add_argument("path", help="the managed file, relative to the instance root (e.g. agents/AGENT_BOOTSTRAP.md)")
    p_res.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_res.add_argument("--yes", action="store_true",
                       help="record it as reviewed even though <file>.agentloom-new is still there (it is removed)")
    p_res.add_argument("--use", choices=["upstream", "mine"],
                       help="decide at once: take the upstream version, or keep yours; also for pack files and for "
                            "your own file that has the name of an upstream one")
    p_res.add_argument("--co-agenticos", help="co-agenticOS checkout for installed packs")
    p_res.add_argument("--offline", action="store_true", help="never download a co-agenticOS release")
    p_res.set_defaults(func=cmd_resolve)

    p_news = sub.add_parser("news", help="what is new upstream and not in this instance yet (read-only)")
    p_news.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_news.add_argument("--offline", action="store_true", help="do not ask GitHub for the latest releases")
    p_news.add_argument("--json", action="store_true")
    p_news.set_defaults(func=cmd_news)

    from agentloom.exchange.cli import add_parser as add_exchange

    add_exchange(sub, "instance root (default: as the tools resolve it)")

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

    p_kg = sub.add_parser("kg", help="a team of instances: sync this instance's knowledge, search the team's")
    kg_sub = p_kg.add_subparsers(dest="kg_command", required=True)
    p_sync = kg_sub.add_parser("sync", help="publish agents/ at HEAD to the team store (commit and push first)")
    p_sync.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_sync.add_argument("--dry-run", action="store_true", help="show the diff; write nothing")
    p_sync.add_argument("--force", action="store_true",
                        help="skip the commit, push and stale-clone checks (the service records a forced sync)")
    p_sync.add_argument("--allow-empty", action="store_true",
                        help="mean it when the set is empty: removes this instance's knowledge from the store")
    p_sync.set_defaults(func=cmd_kg_sync)
    p_search = kg_sub.add_parser("search", help="search this instance's and the shared team knowledge")
    p_search.add_argument("query")
    p_search.add_argument("--top-k", type=int, default=5)
    p_search.add_argument("--json", action="store_true", help="print the service's reply as JSON")
    p_search.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_search.set_defaults(func=cmd_kg_search)
    p_read = kg_sub.add_parser("read", help="print one item whole: your own, or one that is shared with you")
    p_read.add_argument("item", help="its id, as `agentloom kg search` and `agentloom-team share list` print it")
    p_read.add_argument("--from", dest="member", metavar="MEMBER", help="whose it is, when several people share one id with you")
    p_read.add_argument("--kind", choices=["kg_node", "plan_doc"], help="plan_doc for a plan document (default: kg_node)")
    p_read.add_argument("--json", action="store_true", help="print the service's reply as JSON")
    p_read.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_read.set_defaults(func=cmd_kg_read)
    p_join = kg_sub.add_parser("join", help="make an existing instance a partner in a team")
    p_join.add_argument("--owner", required=True, help="instance id of the owner that runs the service")
    p_join.add_argument("--service-url", help="the owner's MCP endpoint")
    p_join.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_join.set_defaults(func=cmd_kg_join)

    p_ui = sub.add_parser("ui", help="open the workbench (local, read-only) in a browser")
    p_ui.add_argument("--root", help="instance root (default: as the tools resolve it)")
    p_ui.add_argument("--port", type=int, default=8760)
    p_ui.add_argument("--host", default="127.0.0.1",
                      help="loopback only: 127.0.0.1 (default), localhost or ::1; anything else is refused")
    p_ui.add_argument("--no-browser", action="store_true", help="do not open a browser")
    p_ui.set_defaults(func=cmd_ui)

    p_route = sub.add_parser("route", help="resolve which governed instance and mode cover a workspace (read-only)")
    route_sub = p_route.add_subparsers(dest="route_command", required=True)
    p_rstat = route_sub.add_parser("status", help="explain routing for one or more directories without changing anything")
    p_rstat.add_argument("paths", nargs="*", help="workspace directories to resolve (default: current directory)")
    p_rstat.add_argument("--registry", help="routing registry TOML (default: $AGENTLOOM_ROUTING_REGISTRY or ~/.agentloom/instances.toml)")
    p_rstat.add_argument("--session-mode", choices=["active", "incognito", "dormant"],
                         help="monotonic session-mode restriction to apply")
    p_rstat.add_argument("--json", action="store_true", help="emit JSON explanation")
    p_rstat.set_defaults(func=cmd_route_status)

    args = ap.parse_args(argv)
    from agentloom.packs import PackError

    try:
        return args.func(args)
    except PackError as exc:
        print(f"[agentloom] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
