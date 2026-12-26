"""``agentloom exchange pull``: from upstream into the instance.

    upgrade in a temporary copy (code) -> same-name files (code; a worker merges only what both sides changed)
      -> reviewer reads what nobody reviewed yet, against the owner's red lines -> the instance's own checks (code)
      -> a summary for the person

The instance itself is not touched. ``apply`` writes the result on a new branch, after a yes. Without model keys
(``--without-models``) everything runs except the reading, and the summary says so.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from agentloom import lifecycle
from agentloom.exchange import prompts
from agentloom.exchange.bundle import Memory, collect
from agentloom.exchange.config import ExchangeError, load
from agentloom.exchange.publish import REVIEWED, _run, reviewed
from agentloom.exchange.summary import pull_summary
from agentloom.instance import load_manifest
from agentloom.packs import pack_files

#: Upstream program files are covered by the release's own tests; the reviewer reads what agents follow.
READABLE = (".md", ".mdc", ".json", ".txt")


@dataclass(frozen=True)
class Change:
    path: str
    before: str
    after: str
    seen: bool


@dataclass
class PullResult:
    run_id: str
    status: str      # nothing | ready | undecided
    changes: list[str] = field(default_factory=list)
    usd: float = 0.0
    open: list[str] = field(default_factory=list)
    summary: Optional[Path] = None


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class _Pull:
    def __init__(self, root: Path, *, use_models: bool, transport=None):
        from agentloom_runtime.workflow import Engine, Guard, Run, load_config, load_terms

        self.root, self.config = root, load(root)
        self.models = load_config(root) if use_models else None
        self.run = Run(root, "exchange-pull", "upstream")
        terms = root / self.config.private_terms if self.config.private_terms else None
        extra = {"transport": transport} if transport else {}
        # Upstream text is public: only shapes of secrets are refused. A merge also holds the owner's text.
        self.outside = Engine(self.models, self.run, Guard(), **extra) if use_models else None
        self.inside = Engine(self.models, self.run, Guard(load_terms(terms) if terms else {}), **extra) if use_models else None
        red = root / self.config.red_lines if self.config.red_lines else None
        self.red_lines = red.read_text(encoding="utf-8") if red else ""
        private = self.inside.guard.scan(self.red_lines, self.config.red_lines) if self.inside else []
        if private:
            raise ExchangeError("the red lines are sent to a model and must hold nothing private: " + "; ".join(map(str, private)))
        self.situation, self.unreviewed = "changed", False
        self.changes: list[Change] = []
        self.undecided_files: list[str] = []
        self.rules: list[str] = []          # new ones: each waits for its own acceptance
        self.changed_rules: list[str] = []  # the yes to the summary is the yes to these
        self.notes: list[Any] = []

    def go(self, **upgrade: Any) -> PullResult:
        if _run(["git", "status", "--porcelain", "--untracked-files=no"], self.root):
            raise ExchangeError("commit your changes first: the pull works on what is committed")
        commit = _run(["git", "rev-parse", "HEAD"], self.root)
        with tempfile.TemporaryDirectory(prefix="agentloom-pull-") as raw:
            copy = Path(raw).resolve() / "copy"
            _run(["git", "clone", "-q", "--no-hardlinks", str(self.root), str(copy)], self.root)
            return self._go(copy, commit, upgrade)

    def _go(self, copy: Path, commit: str, upgrade: dict[str, Any]) -> PullResult:
        still: list[str] = []
        report = lifecycle.upgrade(copy, session_store=False, **upgrade)
        self.run.step("upgrade", used_model=False, actions={a.path: a.action for a in report.stale}, packs=report.packs)
        if report.pack_error or "not checked" in report.packs:
            raise ExchangeError(report.packs)
        known = reviewed(self.root)
        sources = self._sources(copy, upgrade)
        for action in report.conflicts:
            still += self._same_name(copy, action, sources.get(action.path, ""), upgrade)
        lifecycle.upgrade(copy, session_store=False, **upgrade)  # settles the manifest, the graph and the rule files
        self._diff(copy, sources, known)
        if not self.changes:
            self.run.finish("nothing")
            return PullResult(self.run.id, "nothing")
        still += self._read(sources)
        still += self._checks(copy)
        if not self.unreviewed:
            self._remember(copy, sources, known, passed=not still)
        _run(["git", "add", "-A"], copy)
        patch = subprocess.run(["git", "diff", "--cached", "--binary", "HEAD"], cwd=copy, capture_output=True, check=True).stdout
        return self._finish(patch.decode("utf-8"), commit, still)

    def _sources(self, copy: Path, upgrade: dict[str, Any]) -> dict[str, str]:
        """Instance path -> hash of the upstream text it comes from (the pack's file, not our mapped copy)."""
        manifest = load_manifest(copy) or {}
        out = {}
        if manifest.get("packs"):
            tree = lifecycle._pack_tree(manifest, co_agenticos=upgrade.get("co_agenticos"), offline=bool(upgrade.get("offline")))
            nodes = {n: lifecycle._node_path(v) for n, v in lifecycle._graph_nodes(copy, manifest).items() if lifecycle._node_path(v)}
            skills = (manifest.get("skills") or {}).get("dir", "agents/skills")
            for pack in manifest["packs"] if tree.path else []:
                for f in pack_files(tree.path, pack["id"], skills, nodes):
                    out[f.path] = _sha((tree.path / f.source).read_text(encoding="utf-8"))
        return out

    def _same_name(self, copy: Path, action: Any, source: str, upgrade: dict[str, Any]) -> list[str]:
        """Decide one conflict, or leave it to the person."""
        path, where = action.path, {"co_agenticos": upgrade.get("co_agenticos"), "offline": bool(upgrade.get("offline"))}
        target, side = copy / path, copy / (path + lifecycle.CONFLICT_SUFFIX)
        sent = self._sent_up(path, source)
        if sent is False:
            self.undecided_files.append(f"`{path}`: yours changed after it went up; push it again first, or "
                                        f"agentloom resolve {path} --use upstream|mine")
            side.unlink(missing_ok=True)
            return []
        if sent or action.action == "review":
            lifecycle.resolve(copy, path, use="upstream", confirm=True, **where)
            self.run.step("same name", used_model=False, path=path, taken="upstream")
            if action.action == "review":
                self.changed_rules.append(f"`{path}`")
            return []
        if self.inside is None or not path.endswith(".md"):
            self.undecided_files.append(f"`{path}`: agentloom resolve {path} --use upstream|mine")
            side.unlink(missing_ok=True)
            return []
        return self._merge(path, target, side, where, copy)

    def _sent_up(self, path: str, source: str) -> Optional[bool]:
        """Is the upstream text what we made from this very file? ``False``: from an earlier state of it."""
        from agentloom_runtime.workflow import BlockMemory, Guard, load_terms

        for name, bundle in self.config.bundles.items():
            memory = Memory.load(self.root, name)
            if not source or source not in memory.published.values():
                continue
            terms = self.root / self.config.private_terms if self.config.private_terms else None
            swap = Guard(load_terms(terms) if terms else {}).replace_names
            known = BlockMemory(memory.blocks)
            for document in collect(self.root, self.config, bundle, swap):
                if document.source_path == path:
                    return all(known.knows(u.scope, u.text) for u in document.units)
        return None

    def _merge(self, path: str, target: Path, side: Path, where: dict[str, Any], copy: Path) -> list[str]:
        from agentloom_runtime.workflow import FINDINGS_SCHEMA, Blocked, check_findings, work_and_review

        mine, upstream = target.read_text(encoding="utf-8"), side.read_text(encoding="utf-8")

        def work(problems: list[str], _previous: Any) -> str:
            got = self.inside.ask("worker", prompts.MERGER, prompts.merge(path, mine, upstream, problems),
                                  prompts.MERGE_SCHEMA, "merge")
            if got["notes"].strip():
                self.notes.append(f"{path}: {got['notes'].strip()}")
            return got["text"].rstrip("\n") + "\n"

        def check(text: str) -> list[str]:
            front = mine.startswith("---\n")
            return ["the front matter is gone"] if front and not text.startswith("---\n") else []

        def review(text: str):
            raw = self.inside.ask("reviewer", prompts.INCOMING, prompts.incoming(
                self.red_lines, [(path, mine, text)]), FINDINGS_SCHEMA, "review merge")
            return check_findings(raw["findings"], {path: text})

        try:
            outcome = work_and_review(work, check, review, self.models.rework_rounds)
        except Blocked as exc:
            self.undecided_files.append(f"`{path}`: private content, no model may merge it ({exc.leaks[0]}): "
                                        f"agentloom resolve {path} --use upstream|mine")
            side.unlink(missing_ok=True)
            return []
        self.run.step("merge", used_model=True, path=path, status=outcome.status)
        self.notes += outcome.notes + outcome.unconfirmed
        lifecycle.resolve(copy, path, use="mine", **where)
        target.write_text(outcome.value, encoding="utf-8")
        return outcome.open

    def _diff(self, copy: Path, sources: dict[str, str], known: dict[str, str]) -> None:
        _run(["git", "add", "-A"], copy)
        names = _run(["git", "-c", "core.quotepath=off", "diff", "--cached", "--name-only", "--no-renames", "HEAD"], copy).splitlines()
        _run(["git", "reset", "-q"], copy)
        for path in names:
            old = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=copy, capture_output=True)
            before = old.stdout.decode("utf-8", "replace") if old.returncode == 0 else ""
            after = (copy / path).read_text(encoding="utf-8", errors="replace") if (copy / path).is_file() else ""
            self.changes.append(Change(path, before, after, sources.get(path, _sha(after)) in known))
        manifest = load_manifest(copy) or {}
        waiting = sorted((lifecycle.kg_dir_for(copy, manifest) / "proposals").glob("*.json"))
        self.generated = {p for p, record in (manifest.get("managed_files") or {}).items()
                          if record.get("generator") == "agentloom-hostrules"}  # copies of the bootstrap file
        names_now = {c.path for c in self.changes}
        for file in waiting:
            if file.relative_to(copy).as_posix() in names_now:
                self.rules.append(f"`{json.loads(file.read_text(encoding='utf-8')).get('id', file.name)}`: "
                                  f"python -m agentloom.kg.accept_proposal --proposal {file.name}")

    def _to_read(self, sources: dict[str, str]) -> list[Change]:
        """New upstream text nobody reviewed. Graphs, manifests, proposals and rule copies are written by code."""
        written_by_code = ("agents/knowledge-graphs/", ".agentloom/")
        return [c for c in self.changes if not c.seen and c.after and c.path.endswith(READABLE)
                and not c.path.startswith(written_by_code) and c.path not in self.generated]

    def _read(self, sources: dict[str, str]) -> list[str]:
        from agentloom_runtime.workflow import FINDINGS_SCHEMA, Blocked, check_findings

        new = self._to_read(sources)
        if not new:
            self.situation = "unchanged"
            return []
        if self.outside is None:
            self.unreviewed = True
            return []
        try:
            raw = self.outside.ask("reviewer", prompts.INCOMING, prompts.incoming(
                self.red_lines, [(c.path, c.before, c.after) for c in new]), FINDINGS_SCHEMA, "review incoming")
        except Blocked as exc:  # a key or an address inside a public text is itself worth stopping for
            return [f"not read by a model: {leak}" for leak in exc.leaks]
        confirmed, unconfirmed = check_findings(raw["findings"], {c.path: c.after for c in new})
        self.run.step("review", used_model=True, files=[c.path for c in new], confirmed=len(confirmed))
        self.notes += [f for f in confirmed if f.severity != "must_fix"] + unconfirmed
        return [str(f) for f in confirmed if f.severity == "must_fix"]

    def _checks(self, copy: Path) -> list[str]:
        """The framework's validators, then the instance's own checks without keys, network or other files."""
        from agentloom_runtime.workflow.sandbox import SandboxUnavailable, run_isolated

        bad = [f"{name}: {detail}" for name, state, detail in lifecycle.run_checks(copy) if state == "fail"]
        for command in self.config.pull_checks:
            full = [part.replace("{python}", sys.executable) for part in command]
            try:
                done = run_isolated(full, copy)
            except SandboxUnavailable as exc:
                bad.append(f"{' '.join(command)}: not run: {exc}")
                continue
            except subprocess.TimeoutExpired:
                bad.append(f"{' '.join(command)}: too slow")
                continue
            if done.returncode:
                bad.append(f"{' '.join(command)}: {(done.stdout + done.stderr).strip()[-600:]}")
        self.run.step("checks", used_model=False, problems=bad)
        return bad

    def _remember(self, copy: Path, sources: dict[str, str], known: dict[str, str], *, passed: bool) -> None:
        if not passed:
            return
        old = json.loads((copy / REVIEWED).read_text(encoding="utf-8")) if (copy / REVIEWED).is_file() else {}
        new = {sources.get(c.path, _sha(c.after)): self.run.id for c in self._to_read(sources)}
        if new:
            (copy / REVIEWED).parent.mkdir(parents=True, exist_ok=True)
            (copy / REVIEWED).write_text(json.dumps({**old, **new}, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _finish(self, patch: str, commit: str, still: list[str]) -> PullResult:
        from agentloom_runtime.workflow import fingerprint, request_approval

        status = "undecided" if still else "ready"
        self.run.write("changes.patch", patch)
        self.run.write("base.json", json.dumps({"commit": commit, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
        summary = pull_summary(self, status, still)
        path = self.run.write("summary.md", summary)
        request_approval(self.run, "take in upstream changes", fingerprint({"patch": patch}), summary)
        self.run.finish(status, situation=self.situation)
        return PullResult(self.run.id, status, [c.path for c in self.changes], self.run.spent, still, path)


def pull(root: Path, *, use_models: bool = True, transport=None, **upgrade: Any) -> PullResult:
    """``upgrade``: what ``lifecycle.upgrade`` takes (``to_version``, ``add``, ``add_packs``, ``co_agenticos``, ...)."""
    return _Pull(Path(root).resolve(), use_models=use_models, transport=transport).go(**upgrade)
