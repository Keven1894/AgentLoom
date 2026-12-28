"""Instance lifecycle: ``agentloom init``, ``upgrade`` and ``doctor``.

Ownership (design note G1/G2 §3.3)
----------------------------------
* **Framework-managed** files are generated from this package's templates (the
  bootstrap source, ``.env.example``, the general skill set) or by
  agentloom-runtime's host-rule projection (the per-editor rule files). Each is
  recorded in the instance manifest's ``managed_files`` with the hash of what was
  written.
* **Instance-owned** files are everything else: graphs, the instance's own skills,
  docs, plans, ``.agentloom/hostrules.json``. The framework creates some of them
  once (``init``) and never writes them again.

The upgrade rule (D5, the package-manager "configuration file" rule)
--------------------------------------------------------------------
For each managed file:

* missing                               → written (``created`` / ``restored``)
* unedited (matches the recorded hash)  → replaced if the framework's version changed (``updated``)
* edited, framework version unchanged   → left alone, base kept (``kept``)
* edited to exactly the new version     → base moves to the new version (``unchanged``)
* edited, and the framework changed too → **not touched**; the new version is written
                                          beside it as ``<file>.agentloom-new`` (``conflict``)
* the instance's own file of that name   → the same (``conflict``); ``resolve --use upstream|mine`` settles it
* a pack's rule that changed upstream    → the same (``review``): a rule never changes without a person's yes

The recorded hash is always the framework's version (the base), never the
instance's edit, so a change upstream is noticed however long ago the file was
edited.

``upgrade --check`` does the same comparison without writing and fails if anything
would change: that is the CI drift check.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from importlib import metadata
from pathlib import Path
from typing import Any, Optional

from agentloom import __version__
from agentloom.instance import (
    CANONICAL_KG_FILES,
    DEFAULT_KG_DIR,
    MANIFEST_RELPATH,
    kg_dir_for,
    kg_files_for,
    load_manifest,
    validate_manifest,
)

TEMPLATES = Path(__file__).resolve().parent / "templates" / "instance"
BOOTSTRAP_PATH = "agents/AGENT_BOOTSTRAP.md"
HOSTRULES_PATH = ".agentloom/hostrules.json"
#: The new-computer preflight (stdlib only, so it runs before `.venv` exists) and the guide it points to.
SETUP_CHECK_SCRIPT = "scripts/check_setup.py"
SETUP_CHECK_DOC = "docs/setup-check.md"
#: Only for an instance in a team: gets this computer its own access from a team server.
ENROLL_SCRIPT = "scripts/enroll_device.py"
CONFLICT_SUFFIX = ".agentloom-new"

#: The general skill set every instance is trained in (no references into this repo).
GENERAL_SKILLS = (
    "skill-code-quality-check.md",
    "skill-git-workflow.md",
    "skill-benchmark-llm-providers.md",
    "skill-share-skill.md",
    "skill-exchange-with-upstream.md",
)

#: Editor -> generated rule file.
HOST_TARGETS: dict[str, dict[str, Any]] = {
    "agents-md": {"path": "AGENTS.md"},
    "claude-code": {"path": "CLAUDE.md"},
    "cursor": {"path": ".cursor/rules/agentloom-bootstrap.mdc",
               "front_matter": {"alwaysApply": True, "description": "AgentLoom session bootstrap"}},
    "cline": {"path": ".clinerules/agentloom-bootstrap.md"},
    "copilot": {"path": ".github/copilot-instructions.md"},
    "windsurf": {"path": ".windsurf/rules/agentloom-bootstrap.md"},
}
DEFAULT_HOSTS = ("agents-md", "claude-code", "cursor")


def content_sha256(text: str) -> str:
    """Hash of a file's text with line endings normalized (a CRLF checkout is not an edit)."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _raw_sha256(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def _same(a: Optional[str], b: Optional[str]) -> bool:
    return a is not None and b is not None and a.replace("\r\n", "\n") == b.replace("\r\n", "\n")


def _runtime_version() -> Optional[str]:
    try:
        return metadata.version("agentloom-runtime")
    except metadata.PackageNotFoundError:
        return None


def runtime_available() -> bool:
    try:
        import agentloom_runtime  # noqa: F401
    except ImportError:
        return False
    return True


# --- what the framework would write -------------------------------------------

@dataclass(frozen=True)
class Expected:
    path: str
    content: str
    generator: str
    rule: bool = False                      # a changed rule waits for a person
    node: Optional[dict[str, Any]] = None   # pack knowledge and rules: the node proposed for the graph


#: Template lines between these markers are kept only for an instance in a team (``manifest.team``).
_TEAM_BLOCK = re.compile(r"^[^\n]*agentloom:team:begin[^\n]*\n(.*?)^[^\n]*agentloom:team:end[^\n]*\n", re.S | re.M)


def _template(name: str, manifest: dict[str, Any]) -> str:
    inst = manifest["instance"]
    team = manifest.get("team") or {}
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    text = _TEAM_BLOCK.sub(lambda m: m.group(1) if team else "", text)
    if team:
        text = text.replace("{owner}", team["owner"]).replace("{service_url}", team.get("service_url") or "https://...")
    text = text.replace("{agentloom_version}", __version__)
    return text.replace("{name}", inst.get("name") or inst["id"]).replace("{id}", inst["id"])


def expected_files(root: Path, manifest: dict[str, Any], *, include_unmanaged: bool,
                   add: frozenset[str] = frozenset()) -> list[Expected]:
    """Everything the framework manages for this instance, in write order.

    ``include_unmanaged`` adds template files the manifest does not list yet
    (``init``); an adopted instance only gets the files it already recorded, so
    ``upgrade`` never pushes new framework files into a repository that did not
    ask for them. ``add`` names the ones it asked for (``upgrade --add``). An
    instance in a team also gets the enrollment script: its instructions, and the
    hints of ``doctor`` and ``kg sync``, tell people to run it.
    """
    recorded = set((manifest.get("managed_files") or {}).keys()) | add
    want = lambda path: include_unmanaged or path in recorded  # noqa: E731

    out: list[Expected] = []
    if want(BOOTSTRAP_PATH):
        out.append(Expected(BOOTSTRAP_PATH, _template("AGENT_BOOTSTRAP.md", manifest), "agentloom:bootstrap"))
    if want(".env.example"):
        out.append(Expected(".env.example", _template("env.example", manifest), "agentloom:env-example"))
    if want(SETUP_CHECK_SCRIPT):  # verbatim: a Python file is not a template (its braces are code)
        out.append(Expected(SETUP_CHECK_SCRIPT, (TEMPLATES / "scripts" / "check_setup.py").read_text(encoding="utf-8"),
                            "agentloom:check-setup"))
    if want(SETUP_CHECK_DOC):
        out.append(Expected(SETUP_CHECK_DOC, _template("docs/setup-check.md", manifest), "agentloom:setup-check"))
    if ENROLL_SCRIPT in recorded or (manifest.get("team") and (include_unmanaged or recorded)):
        out.append(Expected(ENROLL_SCRIPT, (TEMPLATES / "scripts" / "enroll_device.py").read_text(encoding="utf-8"),
                            "agentloom:enroll-device"))
    skills_dir = (manifest.get("skills") or {}).get("dir", "agents/skills")
    for name in GENERAL_SKILLS:
        rel = f"{skills_dir}/builder/{name}"
        if want(rel):
            out.append(Expected(rel, (TEMPLATES / "skills" / "builder" / name).read_text(encoding="utf-8"),
                                f"agentloom:skill/{name}"))
    return out


def available_skills(manifest: dict[str, Any]) -> dict[str, str]:
    """Built-in skills this AgentLoom has and the instance does not: skill name -> instance path."""
    recorded = manifest.get("managed_files") or {}
    skills_dir = (manifest.get("skills") or {}).get("dir", "agents/skills")
    paths = {name.removeprefix("skill-").removesuffix(".md"): f"{skills_dir}/builder/{name}" for name in GENERAL_SKILLS}
    return {name: path for name, path in paths.items() if path not in recorded}


def _graph_nodes(root: Path, manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every node of the domain graphs, by id."""
    out: dict[str, dict[str, Any]] = {}
    files = kg_files_for(manifest)
    for name, key in (("domain-skills", "skills"), ("domain-knowledge", "nodes"), ("domain-behaviors", "behaviors")):
        path = kg_dir_for(root, manifest) / files[name] if files.get(name) else None
        if path and path.is_file():
            out.update({n["id"]: n for n in json.loads(path.read_text(encoding="utf-8")).get(key) or []})
    return out


def _node_path(node: dict[str, Any]) -> str:
    return str(node.get("path") or (node.get("data") or {}).get("path") or "")


def expected_pack_files(root: Path, manifest: dict[str, Any], co_root: Path) -> list[Expected]:
    """Files the instance's packs contribute. A pack the instance installed brings
    every file of its current version, including ones added upstream."""
    from agentloom.packs import pack_files

    skills_dir = (manifest.get("skills") or {}).get("dir", "agents/skills")
    paths = {nid: _node_path(node) for nid, node in _graph_nodes(root, manifest).items() if _node_path(node)}
    return [Expected(f.path, f.content, f"pack:{pack['id']}", rule=f.kind == "behavior", node=f.node)
            for pack in manifest.get("packs") or []
            for f in pack_files(co_root, pack["id"], skills_dir, paths)]


def _propose_pack_nodes(root: Path, manifest: dict[str, Any], expected: list[Expected], version: str,
                        *, write: bool) -> list[str]:
    """Pack knowledge and rules that wait for a person; files the missing proposals when ``write``.

    A proposal somebody rejected leaves its UPDATE_LOG behind, and is not filed again.
    """
    from agentloom.kg import propose_node

    nodes, files = _graph_nodes(root, manifest), kg_files_for(manifest)
    folder = kg_dir_for(root, manifest) / "proposals"
    pending = {p.name.split("-", 2)[-1].removesuffix(".json"): p.name for p in sorted(folder.glob("*.json"))}
    waiting = []
    for exp in expected:
        if exp.node is None or exp.node["id"] in nodes:
            continue
        kind, role, slug = exp.node["id"].split(":")
        if not files.get(f"{role}-{'knowledge' if kind == 'knowledge' else 'behaviors'}"):
            continue  # this instance keeps no such graph: the page alone arrives
        if slug not in pending:
            if not write or any(folder.glob(f"UPDATE_LOG_*_proposal_{slug}.md")):
                continue
            pack = exp.generator.removeprefix("pack:")
            args = ["--root", str(root), "--type", kind, "--slug", slug, "--title", exp.node["title"],
                    "--justification", exp.node["description"], "--path", exp.path, "--author", "agentloom-upgrade",
                    "--source-context", f"co-agenticOS {version}, pack {pack}"]
            if kind == "behavior":
                args += ["--category", exp.node["category"], "--priority", exp.node["priority"], "--enforcement", "soft",
                         "--links-json", json.dumps({"related": exp.node["related"]})]
            with contextlib.redirect_stdout(io.StringIO()):
                if propose_node.main(args) != 0:
                    continue
            pending[slug] = next(p.name for p in sorted(folder.glob(f"*-{slug}.json")))
        waiting.append(pending[slug])
    return waiting


def expected_host_files(root: Path, manifest: dict[str, Any], *, include_unmanaged: bool) -> list[Expected]:
    """Generated rule files, rendered from the bootstrap source as it is *now* on disk."""
    hostrules = root / HOSTRULES_PATH
    if not hostrules.is_file() or not runtime_available():
        return []
    from agentloom_runtime.hostrules import emit

    hm = emit.load_manifest(hostrules, root=root)
    recorded = set((manifest.get("managed_files") or {}).keys())
    return [
        Expected(t.path.replace("\\", "/"), emit.render(hm, t), "agentloom-hostrules")
        for t in hm.targets
        if include_unmanaged or t.path.replace("\\", "/") in recorded
    ]


# --- applying the upgrade rule --------------------------------------------------

@dataclass
class FileAction:
    path: str
    action: str  # created | restored | updated | unchanged | kept | conflict | review | adopted
    note: str = ""


@dataclass
class UpgradeReport:
    actions: list[FileAction] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)
    migrations: str = ""
    packs: str = ""
    pack_error: bool = False  # the pack tree failed its integrity check; nothing was applied
    news: list[str] = field(default_factory=list)       # what this AgentLoom has that the instance does not use yet
    proposals: list[str] = field(default_factory=list)  # pack knowledge and rules waiting for a person

    @property
    def stale(self) -> list[FileAction]:
        return [a for a in self.actions if a.action not in ("unchanged", "kept")]

    @property
    def conflicts(self) -> list[FileAction]:
        """Files a person has to decide about: conflicts, and rules that changed upstream."""
        return [a for a in self.actions if a.action in ("conflict", "review")]


def _classify(path: Path, current: Optional[str], record: Optional[dict[str, Any]], exp: Expected) -> str:
    """What the upgrade rule does with one managed file (see the module docstring).

    Three versions: the base (what the framework last wrote; its hash is recorded), the current
    file, and the framework's new version. ``resolve`` asks the same question, so the two agree
    on what counts as a conflict.
    """
    base = (record or {}).get("sha256")
    if current is None:
        return "restored" if record else "created"
    if record is None:
        return "adopted" if _same(current, exp.content) else "conflict"
    if base in (content_sha256(current), _raw_sha256(path)):  # unedited
        # A manifest written by the first `agentloom adopt` hashed raw bytes; a
        # CRLF checkout of an unedited file still matches that way.
        return "unchanged" if _same(current, exp.content) else ("review" if exp.rule else "updated")
    if content_sha256(exp.content) == base:  # edited; nothing new upstream
        return "kept"
    if _same(current, exp.content):  # edited to exactly the new version
        return "unchanged"
    return "conflict"  # edited, and the framework changed too


def _apply(root: Path, manifest: dict[str, Any], expected: list[Expected], *, check: bool,
           report: UpgradeReport) -> None:
    managed = manifest.setdefault("managed_files", {})
    version = __version__
    for exp in expected:
        path = root / exp.path
        current = _read(path)
        record = managed.get(exp.path)
        new_record = {"owner": "framework", "generator": exp.generator,
                      "sha256": content_sha256(exp.content), "version": version}
        action = _classify(path, current, record, exp)

        report.actions.append(FileAction(exp.path, action))
        if check:
            continue
        if action in ("created", "restored", "updated", "adopted", "unchanged"):
            if action in ("created", "restored", "updated"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(exp.content, encoding="utf-8")
            managed[exp.path] = new_record  # the base is now the framework's current version
        elif action == "kept":
            managed[exp.path] = dict(record)  # the base stays, so a later change upstream is noticed
        else:  # conflict or review: leave the instance's file alone
            side = path.with_name(path.name + CONFLICT_SUFFIX)
            side.write_text(exp.content, encoding="utf-8")
            why = ("you have your own file of this name" if record is None
                   else "a rule changed upstream" if action == "review" else "")
            report.actions[-1].note = "; ".join(filter(None, [why, f"new version written to {side.name}"]))


@dataclass
class ResolveResult:
    path: str
    action: str  # resolved | nothing | refused
    note: str


def _committed(root: Path, rel: str) -> bool:
    """Is this exact content of the file in git, so that replacing it loses nothing?"""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", errors="replace")

    try:
        known = git("ls-files", "--error-unmatch", "--", rel)
        return known.returncode == 0 and git("diff", "--quiet", "HEAD", "--", rel).returncode == 0
    except OSError:
        return False


def resolve(root: Path, path: str, *, confirm: bool = False, use: Optional[str] = None,
            co_agenticos: Optional[str | Path] = None, offline: bool = False) -> ResolveResult:
    """Record that an upgrade conflict on ``path`` has been dealt with (issue #58).

    After the owner merges what they want from ``<file>.agentloom-new`` and deletes it, the manifest still
    holds the old base hash, so ``doctor`` warned and ``upgrade`` rewrote the side file for ever. This moves
    the recorded base to the framework's current version: the file stays as edited (``kept``) until the
    framework changes it again. Only a file that is in conflict can be resolved. While the side file is
    still there the owner must confirm (``confirm=True``), and it is then removed.

    ``use`` decides at once, also for a pack file and for the instance's own file that has the name of an
    upstream one: ``"mine"`` keeps the file as it is, ``"upstream"`` replaces it (only when git has the
    current text, or with ``confirm``). From then on the file is framework-managed.
    """
    if use not in (None, "mine", "upstream"):
        raise SystemExit(f"[agentloom resolve] --use takes upstream or mine, not {use!r}")
    manifest = load_manifest(root)
    if manifest is None:
        raise SystemExit(f"[agentloom resolve] no {MANIFEST_RELPATH} under {root}; run `agentloom adopt` first")
    candidate = Path(path.replace("\\", "/"))
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(root.resolve())
        except ValueError:
            raise SystemExit(f"[agentloom resolve] {path} is outside {root}") from None
    rel = candidate.as_posix()  # Path drops a leading "./"; a leading "." in ".agentloom/..." is kept
    managed = manifest.setdefault("managed_files", {})
    everything = use is not None  # the person named the file: it may be one the manifest does not list yet
    expected = {e.path: e for e in (*expected_files(root, manifest, include_unmanaged=everything),
                                    *expected_host_files(root, manifest, include_unmanaged=everything))}
    exp = expected.get(rel)
    if exp is None and manifest.get("packs"):
        found = _pack_tree(manifest, co_agenticos=co_agenticos, offline=offline)
        if found.path is not None:
            exp = next((e for e in expected_pack_files(root, manifest, found.path) if e.path == rel), None)
        elif str((managed.get(rel) or {}).get("generator", "")).startswith("pack:"):
            raise SystemExit(f"[agentloom resolve] {rel} comes from a pack, which is not available: {found.reason}")
    if exp is None or (rel not in managed and use is None):
        raise SystemExit(f"[agentloom resolve] {rel} is not a framework-managed file in this instance "
                         "(`agentloom doctor` lists the managed files)"
                         + ("; it has the name of an upstream file: say --use upstream or --use mine" if exp else ""))
    target = root / rel
    action = _classify(target, _read(target), managed.get(rel), exp)
    if use == "upstream" and action in ("conflict", "review", "kept"):
        return _take_upstream(root, manifest, exp, confirm=confirm)
    if action == "review" and use is None:
        return ResolveResult(rel, "refused", "a rule changed upstream: read "
                             f"{target.name + CONFLICT_SUFFIX}, then say --use upstream or --use mine")
    if action not in ("conflict", "review"):
        hint = " (run `agentloom upgrade`)" if action in ("updated", "restored", "created") else ""
        return ResolveResult(rel, "nothing", f"not in conflict: {action}{hint}")
    side = target.with_name(target.name + CONFLICT_SUFFIX)
    if side.is_file():
        if not confirm and use is None:
            return ResolveResult(rel, "refused",
                                 f"{side.name} is still there: merge what you want from it and delete it, "
                                 "or pass --yes to record it as reviewed (it is then removed)")
        side.unlink()
    managed[rel] = {"owner": "framework", "generator": exp.generator,
                    "sha256": content_sha256(exp.content), "version": __version__}
    write_manifest(root, manifest)
    return ResolveResult(rel, "resolved", f"recorded against AgentLoom {__version__}; the file stays as you "
                                          "edited it until the framework changes it again")


def _take_upstream(root: Path, manifest: dict[str, Any], exp: Expected, *, confirm: bool) -> ResolveResult:
    target = root / exp.path
    if not confirm and not _committed(root, exp.path):
        return ResolveResult(exp.path, "refused", "your version is not committed in git and would be lost: commit it "
                                                  "first, or pass --yes")
    target.write_text(exp.content, encoding="utf-8")
    target.with_name(target.name + CONFLICT_SUFFIX).unlink(missing_ok=True)
    manifest.setdefault("managed_files", {})[exp.path] = {
        "owner": "framework", "generator": exp.generator, "sha256": content_sha256(exp.content), "version": __version__}
    write_manifest(root, manifest)
    if "/skills/" in f"/{exp.path}":
        _run_module(root, "agentloom.skills", "sync", "--root", str(root), capture=True)
    return ResolveResult(exp.path, "resolved", "now the upstream version; `agentloom upgrade` keeps it current")


def _pack_tree(manifest: dict[str, Any], *, co_agenticos: Optional[str | Path] = None, fetch: bool = True,
               offline: bool = False, trust_new: bool = False, to_version: Optional[str] = None):
    """The co-agenticOS tree for this instance's packs (``packs.Resolution``)."""
    from agentloom.packfetch import PACK_RELEASE
    from agentloom.packs import resolve_co_agenticos

    recorded = next((p for p in manifest.get("packs") or [] if p.get("version")), {})
    tag = to_version or recorded.get("version") or PACK_RELEASE
    return resolve_co_agenticos(co_agenticos, tag=tag, fetch=fetch, offline=offline, trust_new=trust_new,
                                recorded_sha256=recorded.get("tree_sha256") if tag == recorded.get("version") else None)


def framework_news(manifest: dict[str, Any]) -> list[str]:
    """What this AgentLoom already knows and the instance does not use yet. No network; see ``agentloom news``."""
    from agentloom.packfetch import PACK_RELEASE, TAG_RE

    lines = []
    version = next((p["version"] for p in manifest.get("packs") or [] if p.get("version")), "")
    key = lambda tag: tuple(int(x) for x in tag[1:].split("."))  # noqa: E731
    if TAG_RE.match(version) and key(version) < key(PACK_RELEASE):
        lines.append(f"co-agenticOS {PACK_RELEASE} is out, this instance uses {version}: "
                     f"agentloom upgrade --co-agenticos-version {PACK_RELEASE}")
    missing = available_skills(manifest)
    if missing:
        lines.append(f"built-in skill(s) not installed here: {', '.join(missing)}: "
                     "agentloom upgrade --add <name> (or all)")
    return lines


def upgrade(root: Path, *, check: bool = False, include_unmanaged: bool = False,
            co_agenticos: Optional[str | Path] = None, session_store: bool = True, fetch: bool = True,
            offline: bool = False, trust_new: bool = False, to_version: Optional[str] = None,
            add: tuple[str, ...] = (), add_packs: tuple[str, ...] = (), add_files: tuple[str, ...] = ()) -> UpgradeReport:
    """Bring framework-managed files up to this AgentLoom version (see module docstring).

    ``session_store=False`` skips the Layer 0 migration probe, which runs a
    subprocess and opens (for SQLite, creates) the session store; the workbench
    uses it to show managed-file state without touching anything.

    Packs are read from ``co_agenticos`` (or ``$AGENTLOOM_CO_AGENTICOS``), else from the release recorded in the
    manifest: from the cache, else downloaded and verified. ``fetch=False`` (the workbench) and ``offline`` (or
    ``AGENTLOOM_OFFLINE=1``) never download. ``to_version`` moves the instance to another release.

    ``add`` installs built-in skills the instance does not have yet (names, or ``"all"``); ``add_packs`` installs
    more packs. ``add_files`` names other framework files to start managing (``kg join`` adds the enrollment
    script). Nothing new arrives without being named.
    """
    manifest = load_manifest(root)
    if manifest is None:
        raise SystemExit(f"[agentloom] no {MANIFEST_RELPATH} under {root}; run `agentloom adopt` or `agentloom init`")
    offered = available_skills(manifest)
    unknown = [name for name in add if name != "all" and name not in offered]
    if unknown:
        raise SystemExit(f"[agentloom upgrade] --add {', '.join(unknown)}: not a built-in skill this instance lacks "
                         f"(available: {', '.join(offered) or 'none'})")
    wanted = frozenset(offered.values() if "all" in add else (offered[name] for name in add)) | frozenset(add_files)
    new_packs = [p for p in dict.fromkeys(add_packs) if p not in {x["id"] for x in manifest.get("packs") or []}]
    if new_packs:
        manifest.setdefault("packs", []).extend({"id": p, "source": "co-agenticOS"} for p in new_packs)
    pack_ids = [p["id"] for p in manifest.get("packs") or []]
    co_root = None
    resolution = None
    pack_expected: list[Expected] = []
    if pack_ids:
        from agentloom.packs import pack_version

        # Read before anything is written: a pack that cannot be used leaves the instance as it was.
        resolution = _pack_tree(manifest, co_agenticos=co_agenticos, fetch=fetch, offline=offline,
                                trust_new=trust_new, to_version=to_version)
        co_root = resolution.path
        if co_root is not None:
            pack_expected = expected_pack_files(root, manifest, co_root)
        elif new_packs:
            raise SystemExit(f"[agentloom upgrade] --add-pack {', '.join(new_packs)}: {resolution.reason}")
    report = UpgradeReport()
    _apply(root, manifest, expected_files(root, manifest, include_unmanaged=include_unmanaged, add=wanted),
           check=check, report=report)
    if pack_ids:
        if co_root is None:
            report.pack_error = resolution.integrity_failed
            report.packs = f"packs {', '.join(pack_ids)} not checked: {resolution.reason}"
        else:
            _apply(root, manifest, pack_expected, check=check, report=report)
            report.packs = f"packs {', '.join(pack_ids)} checked against co-agenticOS {pack_version(co_root)}"
    # Rule files are rendered after the bootstrap source may have been updated.
    _apply(root, manifest, expected_host_files(root, manifest, include_unmanaged=include_unmanaged),
           check=check, report=report)

    produced = {a.path for a in report.actions}
    unchecked_packs = co_root is None
    report.retired = sorted(
        p for p, rec in (manifest.get("managed_files") or {}).items()
        if p not in produced and not (unchecked_packs and str(rec.get("generator", "")).startswith("pack:"))
    )
    report.migrations = _layer0_migrations(root, check=check) if session_store else ""

    if not check:
        fw = manifest.setdefault("framework", {})
        fw["agentloom"] = __version__
        if co_root is not None:
            from agentloom.packs import pack_version

            for pack in manifest.get("packs") or []:
                pack["version"] = pack_version(co_root)
                if resolution is not None and resolution.tree_sha256:
                    pack["tree_sha256"] = resolution.tree_sha256  # what was verified, checked on every later run
        if _runtime_version():
            fw["agentloom_runtime"] = _runtime_version()
        write_manifest(root, manifest)
        if co_root is not None:
            _propose_pack_nodes(root, manifest, pack_expected, pack_version(co_root), write=True)
        if any(a.path.endswith(".md") and "/skills/" in f"/{a.path}" and a.action != "unchanged"
               for a in report.actions):
            _run_module(root, "agentloom.skills", "sync", "--root", str(root))
    if co_root is not None:
        report.proposals = _propose_pack_nodes(root, manifest, pack_expected, "", write=False)
    report.news = framework_news(manifest)
    return report


def _ask_runtime(root: Path, *args: str) -> Optional[dict[str, Any]]:
    probe = _run_module(root, "agentloom.runtime_readiness", *args, capture=True)
    try:
        data = json.loads(probe.stdout) if probe.returncode == 0 else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _runtime_readiness(root: Path) -> dict[str, Any]:
    if not runtime_available():
        return {}
    return _ask_runtime(root) or {"backend": "unknown", "features": {}, "groups": {}}


def _session_checks(root: Path, readiness: dict[str, Any], *, offline: bool) -> list[tuple[str, str, str]]:
    """The session store and what it can do. A session service is asked: only it knows whether it works."""
    if not readiness:
        return [("session store", "warn", "install agentloom[runtime] to use session memory")]
    if readiness["backend"] != "remote":
        ready = readiness["groups"].get("session") == "ready"
        detail = "local session schema is ready" if ready else "session schema is pending or unverified"
        return [("session store", "ok" if ready else "warn", detail), *_runtime_feature_checks(readiness)]
    if offline:
        return [("session store", "info", "a session service; not asked (--offline)")]
    answer = _ask_runtime(root, "--service")
    if answer is None:
        return [("session store", "warn", "a session service; this Runtime cannot ask it whether it works")]
    url, problem, off = answer["url"], answer["problem"], answer["off"]
    if answer["mode"] == "dormant":
        return [("session store", "info", f"a session service; not asked {off}")]
    if problem:
        return [("session store", "fail", problem if url in problem else f"{url}: {problem}")]
    if off:
        return [("session store", "info", f"{url} answers; this computer saves nothing there now {off}")]
    return [("session store", "ok", f"{url} takes this computer's checkpoints")]


def _layer0_migrations(root: Path, *, check: bool) -> str:
    """Pending session-store migrations. Applied automatically only for a local SQLite store."""
    readiness = _runtime_readiness(root)
    if not readiness:
        return ""
    backend = readiness["backend"]
    if backend != "sqlite":
        return "session store: shared or unverified target; inspect it on the service host before applying migrations"
    state = readiness["groups"].get("session")
    if state == "ready":
        return "session store: up to date"
    if state == "review":
        return "session store: migration history needs review before applying updates"
    if state is None:
        if check or readiness.get("inspection"):
            return "session store: this Runtime cannot inspect the local ledger safely; upgrade the Runtime"
        # An explicit local upgrade has always been allowed to use the old
        # session status command, which may create the local migration ledger.
        legacy = _run_module(root, "agentloom_runtime.session.cli", "init", "--status", capture=True)
        if legacy.returncode != 0:
            return "session store: unable to verify the local migration state"
        if "PENDING" not in legacy.stdout:
            return "session store: up to date"
    if check:
        return "session store: pending session migrations; run `agentloom-session init --group session` locally"
    applied = _run_module(root, "agentloom_runtime.session.cli", "init", capture=True)
    return "session store (local SQLite): " + ("migrated" if applied.returncode == 0 else "migration FAILED")


def _runtime_feature_checks(readiness: dict[str, Any]) -> list[tuple[str, str, str]]:
    if not readiness:
        return []
    checks = []
    backend = readiness["backend"]
    features = readiness["features"]
    groups = readiness["groups"]
    for feature, group in (("guarded checkpoints", "session"), ("explicit archives", "events"),
                           ("catalog releases", "owner")):
        if not features.get(feature):
            state, detail = "warn", "install a Runtime with this capability before using it"
        elif feature == "explicit archives" and backend == "sqlite":
            state, detail = "warn", "archives need a MySQL-backed session service"
        elif feature == "guarded checkpoints":
            if groups.get("session") == "ready":
                state, detail = "ok", "local checkpoint schema and client are ready"
            else:
                state, detail = "warn", "client supports guarded writes; verify the configured store"
        elif groups.get(group) == "ready":
            state, detail = "ok", "local schema is ready; verify deployment configuration before enabling publishing"
        elif groups.get(group) == "pending":
            state, detail = "warn", f"local schema pending; inspect and explicitly install the {group} group"
        else:
            state, detail = "warn", "client capability found; the target migration is unverified"
        checks.append((feature, state, detail))
    return checks


def write_manifest(root: Path, manifest: dict[str, Any]) -> None:
    validate_manifest(manifest, "instance manifest")
    path = root / MANIFEST_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _run_module(root: Path, module: str, *args: str, capture: bool = False, raw: bool = False):
    env = dict(os.environ, AGENTLOOM_REPO_ROOT=str(root), PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, module, *args] if raw else [sys.executable, "-m", module, *args]
    return subprocess.run(cmd, cwd=str(root), env=env, capture_output=capture, text=True,
                          encoding="utf-8", errors="replace")


# --- init -------------------------------------------------------------------------

def _graph(kind: str, role: str, instance_id: str, today: str) -> dict[str, Any]:
    prefix = {"skills": "skill", "knowledge": "knowledge", "behaviors": "behavior"}[kind]
    meta = f"{role}-meta"
    title = f"{role.title()} {kind.title()} Root"
    if kind == "knowledge":
        root = {"id": f"knowledge:{role}:root", "type": "root",
                "data": {"title": title, "description": f"Root of the {role} knowledge tree.", "category": meta},
                "relationships": {"parent": None, "children": []}}
    else:
        root = {"id": f"{prefix}:{role}:root", "type": "root", "name": title,
                "category": meta, "description": f"Root of the {role} {kind} tree."}
    key = {"skills": "skills", "knowledge": "nodes", "behaviors": "behaviors"}[kind]
    return {
        "graphType": kind, "role": f"role-{role}", "project": instance_id, "version": "0.1.0",
        "generatedAt": today,
        "description": f"{instance_id}: {role} {kind} (grows through propose -> review -> accept).",
        key: [root], "metadata": {"last_updated": today, "total_nodes": 1},
    }


def _master(instance_id: str, name: str, kg_dir: str, today: str) -> dict[str, Any]:
    def graphs(role: str) -> list[dict[str, str]]:
        out = []
        for kind, prefix in (("knowledge", "knowledge"), ("skills", "skill"), ("behaviors", "behavior")):
            gid = f"{role}-{kind}"
            out.append({"id": gid, "path": f"{kg_dir}/{CANONICAL_KG_FILES[gid]}",
                        "rootNodeId": f"{prefix}:{role}:root", "description": f"{role} {kind}"})
        return out

    return {
        "graphType": "master", "project": instance_id, "version": "0.1.0", "generatedAt": today,
        "description": f"Master registry for {name}: two roles (builder + domain), each with skills, "
                       "knowledge and behaviors graphs.",
        "rootNodeId": f"agentloom:{instance_id}:root", "rootNodeLabel": name,
        "roles": [
            {"id": "role-builder", "name": "Builder", "description": "How this agent is built and governed.",
             "graphs": graphs("builder")},
            {"id": "role-domain", "name": "Domain", "description": "What this agent knows and does in its field.",
             "graphs": graphs("domain")},
        ],
        "cross_role_connections": [],
    }


@dataclass
class InitReport:
    root: Path
    created: list[str] = field(default_factory=list)
    upgrade: Optional[UpgradeReport] = None
    layer0: list[str] = field(default_factory=list)
    team: list[str] = field(default_factory=list)
    checks: list[tuple[str, str, str]] = field(default_factory=list)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-") or "instance"


def ignore_local_files(root: Path) -> None:
    """Keep what belongs to one computer out of git: the environment, the access, files left for a person to merge."""
    gitignore = root / ".gitignore"
    lines = (_read(gitignore) or "").splitlines()
    missing = [entry for entry in (".venv/", ".env", ".env.enroll-pending", "*.agentloom-new") if entry not in lines]
    if missing:
        gitignore.write_text("\n".join([*lines, *missing]) + "\n", encoding="utf-8")


def init(root: Path, *, name: Optional[str] = None, instance_id: Optional[str] = None,
         domain: Optional[str] = None, hosts: tuple[str, ...] = DEFAULT_HOSTS,
         layer0: str = "local", verify: bool = True, packs: tuple[str, ...] = (),
         co_agenticos: Optional[str | Path] = None, co_agenticos_version: Optional[str] = None,
         offline: bool = False, trust_new: bool = False, team_of: Optional[str] = None,
         service_url: Optional[str] = None) -> InitReport:
    root = root.resolve()
    team_block = None
    if team_of:
        from agentloom.team import team_block as make_team_block

        try:
            team_block = make_team_block(team_of, service_url)
        except Exception as exc:  # noqa: BLE001 - a manifest error, reported before anything is written
            raise SystemExit(f"[agentloom init] --team-of/--service-url: {str(exc).splitlines()[0]}") from None
    elif service_url:
        raise SystemExit("[agentloom init] --service-url needs --team-of <owner instance>")
    if (root / MANIFEST_RELPATH).exists():
        raise SystemExit(f"[agentloom init] {root} already has {MANIFEST_RELPATH}; use `agentloom upgrade`")
    if (root / DEFAULT_KG_DIR).exists():
        raise SystemExit(f"[agentloom init] {root} already has {DEFAULT_KG_DIR}/; use `agentloom adopt`")
    unknown = [h for h in hosts if h not in HOST_TARGETS]
    if unknown:
        raise SystemExit(f"[agentloom init] unknown host(s) {unknown}; choose from {sorted(HOST_TARGETS)}")

    co_root = None
    pack_resolution = None
    if packs:
        from agentloom.packfetch import PACK_RELEASE
        from agentloom.packs import pack_dir, pack_version, resolve_co_agenticos

        # Resolved before anything is written: a failed download leaves no half-made instance.
        pack_resolution = resolve_co_agenticos(co_agenticos, tag=co_agenticos_version or PACK_RELEASE,
                                               offline=offline, trust_new=trust_new)
        co_root = pack_resolution.path
        if co_root is None:
            raise SystemExit(f"[agentloom init] --pack needs a co-agenticOS tree and none could be obtained: "
                             f"{pack_resolution.reason}. Or give --co-agenticos PATH (or AGENTLOOM_CO_AGENTICOS) "
                             "an extracted release")
        for pack_id in packs:
            pack_dir(co_root, pack_id)  # refuse an unknown or unrestructured pack before writing anything

    instance_id = instance_id or _slug(name or root.name)
    name = name or instance_id
    today = date.today().isoformat()
    report = InitReport(root)
    root.mkdir(parents=True, exist_ok=True)

    # Instance-owned seeds, written once.
    kg = root / DEFAULT_KG_DIR
    kg.mkdir(parents=True)
    for role in ("builder", "domain"):
        for kind in ("skills", "knowledge", "behaviors"):
            fname = CANONICAL_KG_FILES[f"{role}-{kind}"]
            (kg / fname).write_text(json.dumps(_graph(kind, role, instance_id, today), indent=2) + "\n",
                                    encoding="utf-8")
            report.created.append(f"{DEFAULT_KG_DIR}/{fname}")
    (kg / CANONICAL_KG_FILES["master"]).write_text(
        json.dumps(_master(instance_id, name, DEFAULT_KG_DIR, today), indent=2) + "\n", encoding="utf-8")
    report.created.append(f"{DEFAULT_KG_DIR}/{CANONICAL_KG_FILES['master']}")
    (kg / "proposals").mkdir()
    (root / "agents" / "skills" / "domain").mkdir(parents=True, exist_ok=True)

    hostrules = {
        "_comment": "Generated by `agentloom init`; yours to edit. Source -> per-editor rule files.",
        "source": BOOTSTRAP_PATH,
        "targets": [dict(HOST_TARGETS[h]) for h in hosts],
    }
    (root / HOSTRULES_PATH).parent.mkdir(parents=True, exist_ok=True)
    (root / HOSTRULES_PATH).write_text(json.dumps(hostrules, indent=2) + "\n", encoding="utf-8")
    report.created.append(HOSTRULES_PATH)

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "instance": {"id": instance_id, "name": name, "lifecycle": "active",
                     **({"domain": domain} if domain else {})},
        "framework": {"agentloom": __version__,
                      **({"agentloom_runtime": _runtime_version()} if _runtime_version() else {})},
        "template": {"name": "agentloom-instance", "version": "1", "provisioned_from": "agentloom init"},
        "hosts": list(hosts),
        "kg": {"dir": DEFAULT_KG_DIR},
        "skills": {"dir": "agents/skills", "folder_is": "role"},
        "managed_files": {},
    }
    if packs:
        manifest["packs"] = [
            {"id": p, "source": "co-agenticOS", "version": pack_version(co_root),
             **({"tree_sha256": pack_resolution.tree_sha256} if pack_resolution and pack_resolution.tree_sha256 else {})}
            for p in packs]
    if team_block:
        manifest["team"] = team_block
    write_manifest(root, manifest)
    report.created.append(str(MANIFEST_RELPATH).replace("\\", "/"))

    ignore_local_files(root)

    # Framework-managed files: the upgrade rule creates them and records their hashes.
    report.upgrade = upgrade(root, include_unmanaged=True, co_agenticos=co_root)
    if not runtime_available():
        report.layer0.append("agentloom-runtime not installed: no editor rule files and no session memory "
                             "(pip install agentloom[runtime])")

    if layer0 == "local" and runtime_available():
        env = root / ".env"
        if not env.exists():
            env.write_text(f"AGENTLOOM_AGENT_ID={instance_id}\nAGENTLOOM_DB_DRIVER=sqlite\n", encoding="utf-8")
            report.layer0.append(".env written: local SQLite session store")
        for args in (("init",),
                     ("checkpoint", "--next", "Fill the domain graphs: propose the first domain knowledge "
                      "node (python -m agentloom.kg.propose_node)", "--no-archive", "--no-vcs"),
                     ("resume",)):
            done = _run_module(root, "agentloom_runtime.session.cli", *args, capture=True)
            report.layer0.append(f"agentloom-session {args[0]}: " + ("ok" if done.returncode == 0
                                 else f"FAILED ({(done.stderr or done.stdout).strip()[-200:]})"))

    if team_block:
        from agentloom.team import access_hint, add_env_keys

        added = add_env_keys(root, team_block.get("service_url"))
        report.team.append(f"partner in the team of {team_block['owner']}"
                           + (f"; .env: added {', '.join(added)}" if added else ""))
        report.team.append(f"next: {access_hint(team_block['owner'])}; then commit, push and `agentloom kg sync`")

    if verify:
        report.checks = run_checks(root)
    return report


# --- checks / doctor -----------------------------------------------------------------

def run_checks(root: Path) -> list[tuple[str, str, str]]:
    """The framework validators, run inside the instance."""
    out = []
    for label, module, args in (
        ("kg schema + integrity", "agentloom.kg.validate_all", ()),
        ("tier-A validators", "agentloom.validators.run_all", ()),
        ("skill contract", "agentloom.skills", ("validate", "--root", str(root))),
    ):
        done = _run_module(root, module, *args, capture=True)
        last = (done.stdout or done.stderr).strip().splitlines()[-1:] or [""]
        out.append((label, "ok" if done.returncode == 0 else "fail", last[0][:140]))
    return out


def doctor(root: Path, co_agenticos: Optional[str | Path] = None, offline: bool = False) -> list[tuple[str, str, str]]:
    checks: list[tuple[str, str, str]] = []
    try:
        manifest = load_manifest(root)
    except Exception as exc:  # noqa: BLE001
        return [("manifest", "fail", str(exc).splitlines()[0])]
    if manifest is None:
        return [("manifest", "fail", f"no {MANIFEST_RELPATH}; run `agentloom adopt` or `agentloom init`")]
    checks.append(("manifest", "ok", f"{manifest['instance']['id']} ({root / MANIFEST_RELPATH})"))

    fw = manifest.get("framework") or {}
    behind = []
    if fw.get("agentloom") and fw["agentloom"] != __version__:
        behind.append(f"agentloom {fw['agentloom']} -> {__version__}")
    if fw.get("agentloom_runtime") and _runtime_version() and fw["agentloom_runtime"] != _runtime_version():
        behind.append(f"agentloom-runtime {fw['agentloom_runtime']} -> {_runtime_version()}")
    checks.append(("framework versions", "warn" if behind else "ok",
                   "; ".join(behind) + " (run `agentloom upgrade`)" if behind else "manifest matches installed"))

    kg_dir = kg_dir_for(root, manifest)
    missing = [f"{n} ({f})" for n, f in kg_files_for(manifest).items() if f and not (kg_dir / f).is_file()]
    checks.append(("graphs", "fail" if missing else "ok",
                   "missing: " + ", ".join(missing) if missing else f"{kg_dir}"))

    report = upgrade(root, check=True, co_agenticos=co_agenticos, offline=offline, session_store=False)
    if report.packs:
        state = "fail" if report.pack_error else ("warn" if "not checked" in report.packs else "ok")
        checks.append(("packs", state, report.packs))
    if report.conflicts:
        checks.append(("managed files", "warn", "edited by the instance and changed upstream: "
                       + ", ".join(a.path for a in report.conflicts)
                       + " (merge the .agentloom-new file, then `agentloom resolve <file>`; "
                         "or decide at once with --use upstream or --use mine)"))
    elif report.stale:
        checks.append(("managed files", "warn", f"{len(report.stale)} to update: "
                       + ", ".join(f"{a.path} ({a.action})" for a in report.stale) + " (run `agentloom upgrade`)"))
    else:
        checks.append(("managed files", "ok", f"{len(report.actions)} current"))
    if report.proposals:
        checks.append(("pack proposals", "warn", f"{len(report.proposals)} waiting for a person "
                       "(python -m agentloom.kg.accept_proposal --proposal <file>): " + ", ".join(report.proposals)))
    for line in report.news:
        checks.append(("news", "info", line))
    checks.extend(_session_checks(root, _runtime_readiness(root), offline=offline))

    from agentloom.team import doctor_checks as team_checks

    checks.extend(team_checks(root, manifest))
    checks.extend(run_checks(root))
    return checks


def join_team(root: Path, owner: str, service_url: Optional[str] = None) -> tuple[UpgradeReport, list[str]]:
    """Make an existing instance a partner: the manifest's ``team`` block, the ``.env`` keys, and
    the framework files that render it (the bootstrap, ``.env.example``, the editor rule files), plus
    ``scripts/enroll_device.py``. Running it again on a partner adds what a newer AgentLoom brings."""
    from agentloom.team import add_env_keys, team_block

    manifest = load_manifest(root)
    if manifest is None:
        raise SystemExit(f"[agentloom kg join] no {MANIFEST_RELPATH} under {root}; run `agentloom adopt` first")
    manifest["team"] = team_block(owner, service_url)
    write_manifest(root, manifest)
    added = add_env_keys(root, service_url)
    ignore_local_files(root)  # AgentLoom before 3.12 did not name the environment, and now the instance goes to more computers
    return upgrade(root, add_files=(ENROLL_SCRIPT,)), added
