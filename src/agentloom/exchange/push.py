"""``agentloom exchange push``: from the instance's own skill to files for a co-agenticOS pack.

    collect (code) -> private content (code) -> what is already known (code)
      -> worker rewrites the unknown units -> checks (code) -> reviewer of another vendor -> at most N rounds
      -> reader of a third vendor, when it matters -> a summary for the person

Nothing leaves the computer here except the calls to the models. ``publish`` opens the pull request, after a yes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from agentloom.exchange import prompts
from agentloom.exchange.bundle import Document, Memory, collect, pack_path, render, units_of
from agentloom.exchange.checks import Problem, check_files, check_quiz, lost_commands, try_install
from agentloom.exchange.config import NODE_ID, Bundle, ExchangeConfig, load
from agentloom.exchange.summary import push_summary
from agentloom.skills import packages

FILES = "files"
READ_AGAIN = 2  # the reader gets a second try after the worker made the text or the question clearer


@dataclass
class PushResult:
    run_id: str
    status: str      # nothing | ready | undecided
    situation: str   # first | full review | changed | repair | unchanged
    files: dict[str, str] = field(default_factory=dict)
    usd: float = 0.0
    open: list[str] = field(default_factory=list)
    summary: Optional[Path] = None


def action_of(name: str) -> str:
    return f"open a pull request for {name}"


class _Push:
    def __init__(self, root: Path, name: str, upstream: Path, transport=None):
        from agentloom_runtime.workflow import BlockMemory, Engine, Guard, Run, load_config, load_terms

        self.root, self.upstream = root, upstream
        self.config: ExchangeConfig = load(root)
        self.bundle: Bundle = self.config.bundle(name)
        self.models = load_config(root)
        roles = [r for r in ("worker", "reviewer", "reader") if r in self.models.roles]
        self.models.require_independent(roles)
        self.has_reader = "reader" in roles
        terms = root / self.config.private_terms if self.config.private_terms else None
        self.guard = Guard(load_terms(terms) if terms else {})
        self.memory = Memory.load(root, name)
        self.known = BlockMemory(self.memory.blocks)
        self.run = Run(root, "exchange-push", name)
        self.engine = Engine(self.models, self.run, self.guard, **({"transport": transport} if transport else {}))
        self.documents: list[Document] = []
        self.texts: dict[str, Optional[str]] = {}
        self.quiz: list[dict[str, Any]] = list(self.memory.quiz)
        self.landed: dict[str, str] = {}
        self.wanted: set[str] = set()       # what the worker is asked for now
        self.touched: set[str] = set()      # what changed in this run, for the reviewer and the summary
        self.last: list[Any] = []           # Problem or Finding objects behind the strings of the last round
        self.lessons: list[Any] = []
        self.notes: list[str] = []
        self.want_quiz = False
        self.fresh = False                  # --full: a new opinion, not the recorded one

    # --- steps without a model ------------------------------------------------------------------

    def collect(self) -> None:
        from agentloom_runtime.workflow import Blocked

        self.documents = collect(self.root, self.config, self.bundle, self.guard.replace_names)
        for d in self.documents:  # code writes the front matter, so no model could repair an id that is not upstream
            if "related" in d.front["metadata"]:
                d.front["metadata"]["related"] = [x for x in d.front["metadata"]["related"] if self.is_upstream(x)]
        leaks = [leak for d in self.documents for u in d.units for leak in self.guard.scan(u.text, f"{d.source_path} {u.id}")]
        self.run.step("collect", used_model=False, documents=[d.source_path for d in self.documents], leaks=len(leaks))
        if leaks:
            self.run.finish("blocked")
            raise Blocked(leaks)
        accepted = set(filter(None, self.memory.blocks.values()))
        for uid, u in units_of(self.documents).items():
            if self.known.knows(u.scope, u.text):
                self.texts[uid] = self.known.get(u.scope, u.text)
            elif u.text in accepted:  # the public version came back with a pull: it is already right
                self.texts[uid] = u.text

    def is_upstream(self, node_id: str) -> bool:
        return node_id in self.bundle.nodes or bool(
            NODE_ID.match(node_id) and (self.upstream / pack_path(node_id, self.bundle.pack)).is_file())

    def problems(self) -> list[Problem]:
        units = units_of(self.documents)
        missing = [Problem(u.scope, uid, "no text came back for this unit") for uid, u in units.items() if uid not in self.texts]
        missing += [Problem(d.target_path, u.id, "a title and a description are always needed")
                    for d in self.documents for u in d.units[:2] if not self.texts.get(u.id)]
        if missing:
            return missing
        files = render(self.documents, self.texts)
        source = {d.target_path: "\n\n".join(u.text for u in d.units) for d in self.documents}
        found = (check_files(files, self.upstream, self.guard, self.memory.checks) + lost_commands(source, files)
                 + check_quiz(self.quiz, files))
        if not found:
            found, self.landed = try_install(files, self.upstream, self.bundle.pack)
        self.run.step("checks", used_model=False, problems=[str(p) for p in found])
        return found

    def known_beforehand(self) -> list[Problem]:
        """What code can say before the worker starts: dead links, unknown ids and commands, other languages."""
        texts = {uid: self.texts.get(uid, u.text) for uid, u in units_of(self.documents).items()}
        found = check_files(render(self.documents, texts), self.upstream, self.guard)
        self.run.step("checks of the source", used_model=False, problems=[str(p) for p in found])
        return found

    def units_with(self, items: list[Any]) -> set[str]:
        """The units a problem or a finding is about; the whole page when that cannot be told."""
        out: set[str] = set()
        for item in items:
            if item.file == "quiz":
                continue
            words = " ".join((getattr(item, "quote", "") or getattr(item, "text", "")).split())
            pages = [d for d in self.documents if d.target_path == item.file] or self.documents
            hits = {u.id for d in pages for u in d.units
                    if words and (words == u.id or words in " ".join((self.texts.get(u.id) or "").split()))}
            out |= hits or {u.id for d in pages for u in d.units}
        return out

    # --- steps with a model ---------------------------------------------------------------------

    def work(self, problems: list[str], _previous: Any) -> dict[str, Any]:
        units = units_of(self.documents)
        known = [] if problems else [str(p) for p in self.known_beforehand()]
        if problems:
            self.lessons += self.last
            self.wanted = self.units_with(self.last)
            self.want_quiz = any(getattr(x, "file", "") == "quiz" for x in self.last)
        wanted = [uid for uid in units if uid in self.wanted]
        answer = self.engine.ask("worker", prompts.WORKER, prompts.work(
            [(uid, d.target_path, u.text) for d in self.documents for u in d.units for uid in [u.id]],
            wanted, self.texts, problems, self.want_quiz, known), prompts.WORK_SCHEMA, "rewrite")
        for item in answer["units"]:
            uid = item["id"]
            if uid not in self.wanted:
                continue
            text = {"keep": units[uid].text, "drop": None, "rewrite": item["text"].strip("\n")}[item["action"]]
            if text == "":
                self.texts.pop(uid, None)  # an empty rewrite is no answer
            else:
                self.texts[uid] = text
        if self.want_quiz:
            self.quiz = answer["quiz"]
        if answer["notes"].strip():
            self.notes.append(answer["notes"].strip())
        self.touched |= self.wanted
        self.run.step("rewrite", used_model=True, units=wanted)
        return dict(self.texts)

    def check(self, _value: Any) -> list[str]:
        self.last = self.problems()
        return [str(p) for p in self.last]

    def review(self, _value: Any):
        from agentloom_runtime.workflow import FINDINGS_SCHEMA, check_findings

        files = render(self.documents, self.texts)
        whole = self.situation in ("first", "full review")
        pairs = []
        for d in self.documents:
            units = [u for u in d.units if whole or u.id in self.touched]
            if units:
                result = files[d.target_path] if whole else "\n\n".join(self.texts[u.id] or "(left out)" for u in units)
                pairs.append((d.target_path, "\n\n".join(u.text for u in units), result))
        if not pairs:  # only the quiz changed: nothing that goes public
            self.last = []
            return [], []
        raw = self.engine.ask("reviewer", prompts.REVIEWER, prompts.review(pairs, not whole), FINDINGS_SCHEMA, "review",
                              fresh=self.fresh)
        confirmed, unconfirmed = check_findings(raw["findings"], files)
        self.last = [f for f in confirmed if f.severity == "must_fix"]
        self.run.step("review", used_model=True, whole=whole, confirmed=len(confirmed), unconfirmed=len(unconfirmed))
        return confirmed, unconfirmed

    def read(self) -> list[Problem]:
        """The reader answers the quiz from the installed files. Code grades; what is said in other words goes to the reviewer."""
        questions = [q["question"] for q in self.quiz]
        got = self.engine.ask("reader", prompts.READER, prompts.read(self.landed, questions), prompts.ANSWERS_SCHEMA, "quiz")
        doubtful = []
        for q, answer in zip(self.quiz, got["answers"] + [""] * len(questions)):
            tokens = packages.tokens(answer)
            if not all(packages.contains_fact(tokens, packages.fact_digest(f)) for f in q["facts"]):
                doubtful.append((q["question"], list(q["facts"]), answer))
        grades = []
        if any(answer.strip() for _, _, answer in doubtful):
            grades = self.engine.ask("reviewer", prompts.GRADER, prompts.grade(self.landed, doubtful), prompts.GRADES_SCHEMA,
                                     "grade")["grades"]
        if len(grades) != len(doubtful):  # an incomplete reply decides nothing
            grades = [{"right": False, "why": "not graded"}] * len(doubtful)
        wrong = [Problem("quiz", "", f"a new agent, asked {q!r}, answered {answer!r} (expected: {'; '.join(facts)}; "
                                     f"{g['why']}): make the page or the question clearer")
                 for (q, facts, answer), g in zip(doubtful, grades) if not (g["right"] and answer.strip())]
        self.run.step("read", used_model=True, questions=len(questions), other_words=len(doubtful), wrong=len(wrong))
        return wrong

    # --- the whole --------------------------------------------------------------------------------

    def go(self, full: bool = False) -> PushResult:
        from agentloom_runtime.workflow import work_and_review
        from agentloom_runtime.workflow.memory import needs_full_review

        self.fresh = full
        self.collect()
        units = units_of(self.documents)
        unknown = {uid for uid in units if uid not in self.texts}
        reviewer = self.models.roles["reviewer"]
        why = "asked for" if full else needs_full_review(self.memory.full_review, reviewer=reviewer, rules=prompts.RULES_VERSION)
        found = [] if unknown else self.problems()
        self.situation = ("first" if not self.memory.blocks else "changed" if unknown and not why
                          else "repair" if found else "full review" if why else "unchanged")
        self.run.log("situation", situation=self.situation, why=why, unknown=sorted(unknown), problems=[str(p) for p in found])
        if self.situation == "unchanged":
            return self.finish("ready", [], [])

        self.wanted, self.want_quiz = set(unknown), not self.quiz
        self.last = found
        if found:
            self.lessons += found
            self.wanted = self.units_with(found)
        self.touched = set(self.wanted)
        start = None if self.wanted or found else dict(self.texts)
        self.first_problems = [str(p) for p in found]
        first = [True]

        def work(problems: list[str], previous: Any) -> Any:
            if first[0]:  # what code found before any model was asked is told to the worker at once
                first[0] = False
                problems = problems or self.first_problems
            return self.work(problems, previous)

        outcome = work_and_review(work, self.check, self.review, self.models.rework_rounds, start=start)
        still = list(outcome.open)
        notes = outcome.notes + outcome.unconfirmed
        rule_changed = any(units[uid].scope.startswith("behavior:") for uid in self.touched)
        if outcome.status == "passed" and self.has_reader and (self.situation in ("first", "full review") or rule_changed):
            for attempt in range(READ_AGAIN):
                wrong = self.read()
                still = [str(p) for p in wrong]
                if not wrong or attempt == READ_AGAIN - 1:
                    break
                self.last = wrong
                again = work_and_review(lambda problems, prev: self.work(problems or still, prev), self.check, self.review, 0)
                if again.status != "passed":
                    still = again.open
                    break
        return self.finish("undecided" if still else "ready", still, notes)

    def finish(self, status: str, still: list[str], notes: list[Any]) -> PushResult:
        from agentloom_runtime.workflow import fingerprint, request_approval

        try:
            files = render(self.documents, self.texts)
        except KeyError:  # a unit never got a text: there is nothing to publish
            files = {}
        same = bool(files) and all((self.upstream / p).is_file() and (self.upstream / p).read_text(encoding="utf-8") == t
                                   for p, t in files.items())
        if self.situation == "unchanged" and same:
            self.run.finish("nothing", situation=self.situation)
            return PushResult(self.run.id, "nothing", self.situation, files)
        readme = f"domains/{self.bundle.pack}/README.md"
        if files and (self.upstream / readme).is_file():
            before = (self.upstream / readme).read_text(encoding="utf-8")
            after = add_to_contents(before, files, self.bundle.pack)
            if after != before:
                files[readme] = after
        memory = self.new_memory(files, status)
        for path, text in files.items():
            self.run.write(f"{FILES}/{path}", text)
        self.run.log("upstream", files={path: sha_of(self.upstream / path) for path in files})
        self.run.write("memory.json", memory.dump())
        summary = push_summary(self, status, files, still, notes)
        path = self.run.write("summary.md", summary)
        if files:
            request_approval(self.run, action_of(self.bundle.name), fingerprint({**files, "memory.json": memory.dump()}), summary)
        self.run.finish(status, situation=self.situation)
        return PushResult(self.run.id, status, self.situation, files, self.run.spent, still, path)

    def new_memory(self, files: dict[str, str], status: str) -> Memory:
        """What will be remembered once a person says yes; until then it stays in the run's folder."""
        import hashlib

        units = units_of(self.documents)
        for uid, text in self.texts.items():
            self.known.learn(units[uid].scope, units[uid].text, text)
        self.known.keep_only((u.scope, u.text) for u in units.values())
        checks = list(self.memory.checks)
        for item in self.lessons:
            check = getattr(item, "check", None) or (
                {"kind": "absent", "text": item.text} if self.situation == "repair" and getattr(item, "text", "") else None)
            if not check or check["kind"] == "none" or not check["text"].strip() or item.file not in files:
                continue
            rule = {"file": item.file, "kind": check["kind"], "text": check["text"]}
            if (check["text"] in files[item.file]) == (check["kind"] == "present") and rule not in checks:
                checks.append(rule)
        whole = self.situation in ("first", "full review") and status == "ready"
        review = ({"reviewer": self.models.roles["reviewer"], "rules": prompts.RULES_VERSION, "runs_since": 0} if whole
                  else {**self.memory.full_review, "runs_since": int(self.memory.full_review.get("runs_since", 0)) + 1}
                  if self.memory.full_review else {})
        published = {p: hashlib.sha256(t.encode("utf-8")).hexdigest() for p, t in files.items() if not p.endswith("README.md")}
        return Memory(self.memory.path, self.known.entries, checks, self.quiz, published, review)


def sha_of(path: Path) -> str:
    """SHA-256 of a file, or "" when there is none."""
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def add_to_contents(readme: str, files: dict[str, str], pack: str) -> str:
    """One row in the pack's Contents table for each page that has none."""
    from agentloom.skills.contract import split_frontmatter

    table = re.search(r"^## Contents\n.*?((?:^\|[^\n]*\n)+)", readme, re.S | re.M)
    if not table:
        return readme
    rows = ""
    for path, text in files.items():
        link = path.removeprefix(f"domains/{pack}/")
        if f"]({link})" in readme:
            continue
        front, _ = split_frontmatter(text)
        first = re.split(r"(?<=[.!?])\s", str((front or {}).get("description", "")))[0].replace("|", "\\|")
        rows += f"| [{link.removesuffix('/SKILL.md').removesuffix('.md')}]({link}) | {first} |\n"
    return readme[:table.end(1)] + rows + readme[table.end(1):]


def push(root: Path, name: str, upstream: Path, *, full: bool = False, transport=None) -> PushResult:
    return _Push(Path(root), name, Path(upstream), transport).go(full)


def load_files(run_dir: Path) -> dict[str, str]:
    base = run_dir / FILES
    return {p.relative_to(base).as_posix(): p.read_text(encoding="utf-8") for p in sorted(base.rglob("*")) if p.is_file()}


def saved_memory(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "memory.json").read_text(encoding="utf-8"))
