"""Skill packages: share one skill between instances, with a receipt and a ledger.

The C1 channel of the knowledge-propagation lifecycle
(``docs/builder/protocols/knowledge-propagation-lifecycle.md``):

* ``export``    the sharing instance writes a package: an Agent Skills folder
                (``<name>/SKILL.md``) plus ``agentloom-package.json``, after the
                package invariants pass (self-contained, no behaviors, no
                credentials, a checked quiz). The export is recorded in its ledger.
* ``install``   the receiving instance installs it, only with a named person's
                acceptance (``accepted_by``); the manifest's ``skill_packages``
                records it and the skill gets a graph node.
* ``receipt``   the receiving agent answers the skill's quiz through its own
                retrieval; the answers are graded exactly and a receipt is written.
* ``ledger``    the sharing instance records the receipt. A share is complete
                only when the ledger row exists and the quiz is passed.

Records are files, reviewable in git (design note G6, K1):

* ``.agentloom/quizzes/<name>.json``          the author's quiz (plain facts)
* ``.agentloom/distribution-ledger.json``     exports and shares (sharing side)
* ``.agentloom/packages/<name>/``             the installed package (receiving side)
* ``.agentloom/receipts/<name>-<version>.json`` receipts (receiving side)

The quiz key travels hashed: each required fact is stored as the SHA-256 of its
normalized tokens, so the receiving agent cannot read the answers from the
package; grading checks every run of the answer's tokens against them.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from agentloom.skills.contract import dump_frontmatter, split_frontmatter

FORMAT = "agentloom-skill-package/1"
RECEIPT_FORMAT = "agentloom-skill-receipt/1"
LEDGER_FORMAT = "agentloom-distribution-ledger/1"
PACKAGE_FILE = "agentloom-package.json"
SKILL_FILE = "SKILL.md"
QUIZ_DIR = Path(".agentloom") / "quizzes"
PACKAGES_DIR = Path(".agentloom") / "packages"
RECEIPTS_DIR = Path(".agentloom") / "receipts"
LEDGER_PATH = Path(".agentloom") / "distribution-ledger.json"
CONFLICT_SUFFIX = ".agentloom-new"

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
KEEP_METADATA = ("id", "category", "status", "audience", "generality", "independence", "portability")
MIN_QUESTIONS, MAX_QUESTIONS, MAX_FACTS = 3, 5, 3

# --- package invariants ----------------------------------------------------------

MACHINE_PATH_RES = [
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][\w.$ ()-]"),             # C:\ or C:/
    re.compile(r"\\\\[\w.$-]+\\[\w.$-]+"),                              # \\server\share
    re.compile(r"(?<![\w./-])/(?:home|Users|mnt|root|srv|opt|var/www)/[\w.-]"),
    re.compile(r"(?<![\w./-])/[a-z]/(?:projects|Users)/"),               # Git Bash drive paths
]
SECRET_RES = [
    re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\bgl(?:pat|dt|rt|ptt)-[A-Za-z0-9_.-]{20,}"),
    re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bxox[abeprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bATATT[A-Za-z0-9_=-]{20,}"),
    re.compile(r"\bals_[A-Za-z0-9_-]{16,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # a signed web token (JWT)
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # an address with a password in it; user:password@ is how a guide writes it
    re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@<>{}$'\"`]*:(?!(?:password|passwd|pass|pw|secret|token|[x.*]+)@)[^\s/@<>{}$'\"`]{3,}@"),
    # also the end of a longer name: DB_PASSWORD, aws_secret_access_key
    re.compile(r"(?i)(?<![A-Za-z0-9])(?:password|passwd|secret|api[_-]?key|access[_-]?key|token)\b['\"]?\s*[:=]\s*"
               r"['\"]?(?![<{$*]|your[-_]|os\.|process\.env|getenv)[^\s'\"<>{}`]{8,}"),
    re.compile(r"(?i)(?:(?:密码|口令|密钥|令牌)\s*(?:[:：=]|是|为)|(?:password|secret|key|token)\s*：)\s*"
               r"['\"“]?(?![<{$*])[^\s'\"<>{}`\u0080-\uffff]{8,}"),
]
BEHAVIOR_RES = [re.compile(r"\bbehavior:[a-z][\w:-]*"), re.compile(r"\]\([^)]*behaviors/[^)]*\)")]
_LINK_RE = re.compile(r"(!?\[[^\]]*\])\(([^)\s]+)\)")
_REF_LINK_RE = re.compile(r"^(\s*\[[^\]]+\]:\s*)(\S+)", re.M)


class PackageError(ValueError):
    """A package cannot be exported, installed or recorded."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def scan_text(text: str) -> list[str]:
    """Problems that make a skill text unshareable: machine paths, behaviors, credentials."""
    problems = []
    for rx in MACHINE_PATH_RES:
        for m in rx.finditer(text):
            problems.append(f"line {_line_of(text, m.start())}: machine path {m.group(0)!r}")
    for rx in BEHAVIOR_RES:
        for m in rx.finditer(text):
            problems.append(f"line {_line_of(text, m.start())}: behavior reference {m.group(0)!r}")
    for rx in SECRET_RES:
        for m in rx.finditer(text):
            shown = m.group(0)[:6 if m.group(0).isascii() else 2]  # the name or the kind, hardly anything of the secret
            problems.append(f"line {_line_of(text, m.start())}: looks like a credential ({shown}…)")
    return problems


def rewrite_links(body: str, skill_path: str, link_base: Optional[str]) -> tuple[str, list[str]]:
    """Make the body self-contained: links leaving the package become public URLs or are refused."""
    problems: list[str] = []

    def target_for(link: str, pos: int) -> Optional[str]:
        if re.match(r"^[a-z][a-z0-9+.-]*:", link) or link.startswith("#"):
            return link
        path, _, anchor = link.partition("#")
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(skill_path), path))
        if not link_base or resolved.startswith(".."):
            problems.append(f"line {_line_of(body, pos)}: link {link!r} leaves the package"
                            + ("" if link_base else " (give --link-base if the source repository is public)"))
            return None
        return f"{link_base.rstrip('/')}/{resolved}" + (f"#{anchor}" if anchor else "")

    def inline(m: re.Match) -> str:
        new = target_for(m.group(2), m.start())
        return f"{m.group(1)}({new})" if new else m.group(0)

    def ref(m: re.Match) -> str:
        new = target_for(m.group(2), m.start())
        return f"{m.group(1)}{new}" if new else m.group(0)

    out = _REF_LINK_RE.sub(ref, _LINK_RE.sub(inline, body))
    return out, problems


# --- quiz ------------------------------------------------------------------------

def tokens(text: str) -> list[str]:
    """Normalized tokens: case, whitespace, punctuation and thousands separators ignored."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower())
    return re.findall(r"[0-9a-z]+(?:[._:/-][0-9a-z]+)*", text)


def fact_digest(fact: str) -> dict:
    toks = tokens(fact)
    return {"tokens": len(toks), "sha256": hashlib.sha256(" ".join(toks).encode()).hexdigest()}


def contains_fact(answer_tokens: list[str], digest: dict) -> bool:
    n = int(digest["tokens"])
    if n <= 0:
        return False
    for i in range(len(answer_tokens) - n + 1):
        if hashlib.sha256(" ".join(answer_tokens[i:i + n]).encode()).hexdigest() == digest["sha256"]:
            return True
    return False


def _contains_plain(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def quiz_path(root: Path, name: str) -> Path:
    return root / QUIZ_DIR / f"{name}.json"


def check_quiz(quiz: Any, skill_text: str) -> list[str]:
    """The author's quiz: 3-5 questions, 1-3 literal facts each, every fact in the skill text."""
    if not isinstance(quiz, dict):
        return ["the quiz must be a JSON object with 'questions' and 'checked_by'"]
    problems = []
    if not str(quiz.get("checked_by") or "").strip():
        problems.append("checked_by is empty: a second agent, who did not see the facts, checks the questions")
    questions = quiz.get("questions")
    if not isinstance(questions, list) or not MIN_QUESTIONS <= len(questions) <= MAX_QUESTIONS:
        return problems + [f"{MIN_QUESTIONS} to {MAX_QUESTIONS} questions are required"]
    skill_tokens = tokens(skill_text)
    for i, q in enumerate(questions, 1):
        if not isinstance(q, dict) or not str(q.get("question") or "").strip():
            problems.append(f"question {i}: no question text")
            continue
        facts = q.get("facts")
        if not isinstance(facts, list) or not 1 <= len(facts) <= MAX_FACTS:
            problems.append(f"question {i}: 1 to {MAX_FACTS} facts are required")
            continue
        q_tokens = tokens(q["question"])
        for fact in facts:
            ft = tokens(str(fact))
            if not ft:
                problems.append(f"question {i}: an empty fact")
            elif not _contains_plain(skill_tokens, ft):
                problems.append(f"question {i}: fact {fact!r} is not in the skill text")
            elif _contains_plain(q_tokens, ft):
                problems.append(f"question {i}: the question gives away its fact {fact!r}")
    return problems


def parse_answers(text: str) -> list[str]:
    """A JSON list (or {"answers": [...]}), or numbered answers ("1. ...", "2) ...")."""
    stripped = text.strip()
    if stripped.startswith(("[", "{")):
        data = json.loads(stripped)
        data = data.get("answers") if isinstance(data, dict) else data
        if not isinstance(data, list):
            raise PackageError("answers JSON must be a list or {\"answers\": [...]}")
        return [str(a) for a in data]
    parts = re.split(r"(?m)^\s*(\d+)[.)]\s+", text)
    answers: dict[int, str] = {}
    for num, chunk in zip(parts[1::2], parts[2::2]):
        answers[int(num)] = chunk.strip()
    return [answers.get(i, "") for i in range(1, max(answers, default=0) + 1)]


# --- records -----------------------------------------------------------------------

def _load_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_ledger(root: Path) -> dict:
    data = _load_json(root / LEDGER_PATH, None) or {"format": LEDGER_FORMAT, "exports": [], "shares": []}
    data.setdefault("exports", [])
    data.setdefault("shares", [])
    return data


def _manifest(root: Path) -> dict:
    from agentloom.instance import load_manifest

    manifest = load_manifest(root)
    if manifest is None:
        raise PackageError(f"no .agentloom/instance.json under {root}: run `agentloom init` or `agentloom adopt`")
    return manifest


def _registry(root: Path):
    from agentloom.skills.config import SkillsConfig
    from agentloom.skills.registry import Registry

    return Registry.load(SkillsConfig.load(root))


def _sync(root: Path) -> list[str]:
    from agentloom.skills import sync as skill_sync

    reg = _registry(root)
    pl = skill_sync.plan(reg)
    skill_sync.apply(reg, pl)
    return pl.lines(root)


# --- export ----------------------------------------------------------------------------

@dataclass
class ExportResult:
    directory: Path
    package: dict
    dropped_metadata: list[str] = field(default_factory=list)


def build_package(root: Path, skill_id: str, version: str, *, link_base: Optional[str] = None
                  ) -> tuple[str, str, dict, list[str]]:
    """``(name, SKILL.md text, package json, dropped metadata keys)``; raises with every problem found."""
    if not VERSION_RE.match(version or ""):
        raise PackageError(f"version {version!r} is not X.Y.Z")
    manifest = _manifest(root)
    reg = _registry(root)
    sf = next((f for f in reg.files if f.id == skill_id), None)
    if sf is None:
        raise PackageError(f"no skill with metadata.id {skill_id!r} under {reg.config.skills_dir}")
    if sf.frontmatter is None or not sf.name or not sf.description:
        raise PackageError(f"{sf.path}: the skill contract's frontmatter is incomplete; run agentloom-skills validate")
    meta = {k: sf.meta[k] for k in KEEP_METADATA if k in sf.meta}
    dropped = sorted(k for k in sf.meta if k not in KEEP_METADATA)
    body, problems = rewrite_links(sf.body, sf.path, link_base)
    text = dump_frontmatter({"name": sf.name, "description": sf.description, "metadata": meta}) + body
    problems += scan_text(text)
    quiz = _load_json(quiz_path(root, sf.name), None)
    if quiz is None:
        problems.append(f"no quiz: write {(QUIZ_DIR / (sf.name + '.json')).as_posix()} (see the share-skill procedure)")
    else:
        problems += [f"quiz: {p}" for p in check_quiz(quiz, sf.description + "\n" + sf.body)]
    if problems:
        raise PackageError("not shareable:\n  " + "\n  ".join(problems))
    package = {
        "format": FORMAT,
        "id": skill_id,
        "name": sf.name,
        "version": version,
        "source": {"instance": manifest["instance"]["id"], "agentloom": _agentloom_version()},
        "exported": _now(),
        "files": {SKILL_FILE: _sha(text)},
        "invariants": {"self_contained": "pass", "no_behaviors": "pass", "no_credentials": "pass",
                       "quiz": "pass", "dropped_metadata": dropped},
        "quiz": {"checked_by": quiz["checked_by"],
                 "questions": [{"question": q["question"], "facts": [fact_digest(str(f)) for f in q["facts"]]}
                               for q in quiz["questions"]]},
    }
    return sf.name, text, package, dropped


def export(root: Path, skill_id: str, version: str, out: Path, *, link_base: Optional[str] = None,
           force: bool = False) -> ExportResult:
    root = Path(root).resolve()
    name, text, package, dropped = build_package(root, skill_id, version, link_base=link_base)
    ledger = load_ledger(root)
    earlier = [e for e in ledger["exports"] if e["id"] == skill_id]
    if any(_version_key(e["version"]) > _version_key(version) for e in earlier):
        raise PackageError(f"{skill_id} was already exported at a higher version")
    same = next((e for e in earlier if e["version"] == version), None)
    if same and same["sha256"] != package["files"][SKILL_FILE] and not force:
        raise PackageError(f"{skill_id} {version} was already exported with different content; raise the version")
    directory = Path(out) / name
    if directory.exists() and any(directory.iterdir()) and not force:
        raise PackageError(f"{directory} is not empty")
    directory.mkdir(parents=True, exist_ok=True)
    (directory / SKILL_FILE).write_text(text, encoding="utf-8")
    _write_json(directory / PACKAGE_FILE, package)
    if not same:
        ledger["exports"].append({"id": skill_id, "version": version, "sha256": package["files"][SKILL_FILE],
                                  "exported": package["exported"]})
        _write_json(root / LEDGER_PATH, ledger)
    return ExportResult(directory, package, dropped)


def _agentloom_version() -> str:
    from agentloom import __version__

    return __version__


# --- install / uninstall ---------------------------------------------------------------

def read_package(directory: Path) -> tuple[dict, str]:
    directory = Path(directory)
    pkg_path, skill_path = directory / PACKAGE_FILE, directory / SKILL_FILE
    if not pkg_path.is_file() or not skill_path.is_file():
        raise PackageError(f"{directory} is not a skill package ({PACKAGE_FILE} and {SKILL_FILE} expected)")
    package = json.loads(pkg_path.read_text(encoding="utf-8"))
    if package.get("format") != FORMAT:
        raise PackageError(f"unknown package format {package.get('format')!r}")
    text = skill_path.read_text(encoding="utf-8")
    if _sha(text) != (package.get("files") or {}).get(SKILL_FILE):
        raise PackageError(f"{SKILL_FILE} does not match the package's hash: it was changed after export")
    if not VERSION_RE.match(str(package.get("version", ""))):
        raise PackageError("the package has no valid version")
    problems = scan_text(text)
    fm, body = split_frontmatter(text)
    _, link_problems = rewrite_links(body, "SKILL.md", None)
    problems += link_problems
    if fm is None or (fm.get("metadata") or {}).get("id") != package.get("id") or fm.get("name") != package.get("name"):
        problems.append("the skill's frontmatter does not match the package (id, name)")
    questions = (package.get("quiz") or {}).get("questions") or []
    if not MIN_QUESTIONS <= len(questions) <= MAX_QUESTIONS:
        problems.append("the package has no valid quiz")
    if problems:
        raise PackageError("the package fails the package invariants:\n  " + "\n  ".join(problems))
    return package, text


@dataclass
class InstallResult:
    action: str           # installed | upgraded | reinstalled | conflict
    path: str
    package: dict
    sync: list[str] = field(default_factory=list)
    note: str = ""


def _entry(manifest: dict, skill_id: str) -> Optional[dict]:
    """The installed package, by the sharer's id or by the id it has in this instance."""
    return next((p for p in manifest.get("skill_packages") or []
                 if skill_id in (p.get("id"), p.get("local_id"))), None)


def local_identity(reg, skill_id: str, name: str, meta: dict) -> tuple[str, str]:
    """``(role, id in this instance)`` for a shared skill.

    Instances name skills differently: one puts the role in the id
    (``skill:builder:x``), another a category (``skill:development:x``). A package
    whose id fits one of this instance's roles keeps it. Otherwise the skill takes
    the role its ``audience`` names (``domain``, or ``builder`` for builder and
    both) and the id ``skill:<role>:<name>``; the sharer's id is kept as
    ``source_id`` and in the manifest, so receipts still match the sharer's ledger.
    """
    role = reg.role_of_id(skill_id)
    if role is not None and role in reg.config.graphs:
        return role, skill_id
    audience = str(meta.get("audience") or "")
    role = "domain" if audience == "domain" else "builder"
    local_id = f"skill:{role}:{name}"
    if role not in reg.config.graphs or not re.match(reg.config.id_regex(role), local_id):
        raise PackageError(f"{skill_id} fits none of this instance's skill roles ({sorted(reg.config.graphs)}), "
                           f"and {local_id} does not fit its id pattern either")
    return role, local_id


def install(root: Path, package_dir: Path, *, accepted_by: str, force: bool = False) -> InstallResult:
    """Install a package. Requires the name of the person who accepts it."""
    from agentloom.lifecycle import write_manifest

    root = Path(root).resolve()
    if not (accepted_by or "").strip():
        raise PackageError("a named person must accept the install: --accepted-by \"<name>\"")
    package, text = read_package(package_dir)
    manifest = _manifest(root)
    reg = _registry(root)
    skill_id, name, version = package["id"], package["name"], package["version"]
    fm, body = split_frontmatter(text)
    meta = dict(fm["metadata"])
    role, local_id = local_identity(reg, skill_id, name, meta)
    folder = role if reg.config.folder_is == "role" else str(meta.get("category") or role)
    rel = f"{reg.config.skills_dir}/{folder}/{name}.md"
    if local_id != skill_id:
        meta["id"] = local_id
        meta["source_id"] = skill_id  # the sharer's id; the ledger and receipts use it
    meta.update({"shared_from": package["source"]["instance"], "package_version": version})
    content = dump_frontmatter({"name": name, "description": fm["description"], "metadata": meta}) + body

    entry = _entry(manifest, skill_id)
    if entry is None:
        clash = [f.path for f in reg.files if f.path != rel and (f.id in (skill_id, local_id) or f.name == name)]
        if (root / rel).exists() or clash:
            raise PackageError(f"this instance already has a skill {name!r} / {skill_id} "
                               f"({', '.join(clash) or rel}) that was not installed from a package")
        action = "installed"
    else:
        if entry.get("path") != rel:
            raise PackageError(f"{skill_id} is installed at {entry.get('path')}; uninstall it first")
        newer = _version_key(version) > _version_key(entry["version"])
        if not newer and not force:
            raise PackageError(f"{skill_id} {entry['version']} is installed; {version} is not newer (--force to reinstall)")
        current = (root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else None
        if current is not None and _sha(current) != entry.get("sha256") and not force:
            side = root / (rel + CONFLICT_SUFFIX)
            side.write_text(content, encoding="utf-8")
            return InstallResult("conflict", rel, package,
                                 note=f"the installed skill was edited here; the new version is in {side.name}. "
                                      "Merge, then reinstall with --force")
        action = "upgraded" if newer else "reinstalled"

    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    store = root / PACKAGES_DIR / name
    if store.exists():
        shutil.rmtree(store)
    store.mkdir(parents=True)
    shutil.copy2(Path(package_dir) / PACKAGE_FILE, store / PACKAGE_FILE)
    shutil.copy2(Path(package_dir) / SKILL_FILE, store / SKILL_FILE)
    record = {"id": skill_id, "version": version, "source": package["source"]["instance"],
              "installed": _now(), "accepted_by": accepted_by.strip(), "path": rel,
              "sha256": _sha(content), "quiz": "pending"}
    if local_id != skill_id:
        record["local_id"] = local_id
    packages = [p for p in manifest.get("skill_packages") or [] if p.get("id") != skill_id]
    manifest["skill_packages"] = packages + [record]
    write_manifest(root, manifest)
    return InstallResult(action, rel, package, sync=_sync(root))


def questions(root: Path, skill_id: str) -> list[str]:
    root = Path(root).resolve()
    entry = _entry(_manifest(root), skill_id)
    if entry is None:
        raise PackageError(f"{skill_id} is not installed from a package")
    name = Path(entry["path"]).stem
    package = _load_json(root / PACKAGES_DIR / name / PACKAGE_FILE, None)
    if package is None:
        raise PackageError(f"the installed package for {skill_id} is missing from {PACKAGES_DIR.as_posix()}")
    return [q["question"] for q in package["quiz"]["questions"]]


def receipt(root: Path, skill_id: str, answers_text: str, *, answered_by: str) -> tuple[Path, dict]:
    """Grade the receiving agent's answers exactly and write the receipt."""
    from agentloom.lifecycle import write_manifest

    root = Path(root).resolve()
    if not (answered_by or "").strip():
        raise PackageError("name the agent that answered: --answered-by \"<agent>\"")
    manifest = _manifest(root)
    entry = _entry(manifest, skill_id)
    if entry is None:
        raise PackageError(f"{skill_id} is not installed from a package")
    name = Path(entry["path"]).stem
    package = _load_json(root / PACKAGES_DIR / name / PACKAGE_FILE, None)
    if package is None or package.get("version") != entry["version"]:
        raise PackageError(f"the installed package for {skill_id} is missing or does not match the manifest")
    answers = parse_answers(answers_text)
    qs = package["quiz"]["questions"]
    results = []
    for i, q in enumerate(qs):
        answer_tokens = tokens(answers[i] if i < len(answers) else "")
        found = [contains_fact(answer_tokens, d) for d in q["facts"]]
        results.append({"question": q["question"], "passed": all(found),
                        "facts_found": sum(found), "facts_required": len(found)})
    passed = all(r["passed"] for r in results)
    path = root / RECEIPTS_DIR / f"{name}-{entry['version']}.json"
    earlier = _load_json(path, {})
    data = {
        "format": RECEIPT_FORMAT, "event": "installed",
        "id": entry["id"], "name": name, "version": entry["version"],
        "package_sha256": package["files"][SKILL_FILE],
        "source": package["source"]["instance"],
        "recipient": manifest["instance"]["id"],
        "accepted_by": entry.get("accepted_by"), "installed": entry.get("installed"),
        "answered_by": answered_by.strip(), "graded": _now(),
        "attempt": int(earlier.get("attempt", 0)) + 1,
        "results": results, "passed": passed,
    }
    _write_json(path, data)
    entry["quiz"] = "passed" if passed else "failed"
    entry["receipt"] = path.relative_to(root).as_posix()
    write_manifest(root, manifest)
    return path, data


def _remove_node(root: Path, skill_id: str) -> None:
    reg = _registry(root)
    key = reg.config.graph_array_key
    for g in reg.graphs:
        items = g.entries(key)
        kept = [n for n in items if not (isinstance(n, dict) and n.get("id") == skill_id)]
        if len(kept) != len(items):
            g.data[key] = kept
            g.path.write_text(json.dumps(g.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def uninstall(root: Path, skill_id: str, *, force: bool = False) -> tuple[Path, dict]:
    from agentloom.lifecycle import write_manifest

    root = Path(root).resolve()
    manifest = _manifest(root)
    entry = _entry(manifest, skill_id)
    if entry is None:
        raise PackageError(f"{skill_id} is not installed from a package")
    target = root / entry["path"]
    if target.is_file() and _sha(target.read_text(encoding="utf-8")) != entry.get("sha256") and not force:
        raise PackageError(f"{entry['path']} was edited here; --force removes it anyway")
    name = target.stem
    package = _load_json(root / PACKAGES_DIR / name / PACKAGE_FILE, {}) or {}
    if target.is_file():
        target.unlink()
    _remove_node(root, entry.get("local_id") or entry["id"])
    shutil.rmtree(root / PACKAGES_DIR / name, ignore_errors=True)
    manifest["skill_packages"] = [p for p in manifest.get("skill_packages") or [] if p.get("id") != entry["id"]]
    write_manifest(root, manifest)
    _sync(root)
    data = {"format": RECEIPT_FORMAT, "event": "uninstalled", "id": entry["id"], "name": name,
            "version": entry["version"], "package_sha256": (package.get("files") or {}).get(SKILL_FILE),
            "source": entry.get("source"), "recipient": manifest["instance"]["id"], "uninstalled": _now()}
    path = root / RECEIPTS_DIR / f"{name}-{entry['version']}-uninstalled.json"
    _write_json(path, data)
    return path, data


# --- the sharing side's ledger -------------------------------------------------------

def ledger_record(root: Path, receipt_data: dict) -> dict:
    """Record a receipt from a recipient. Returns the ledger row."""
    root = Path(root).resolve()
    manifest = _manifest(root)
    if receipt_data.get("format") != RECEIPT_FORMAT:
        raise PackageError("not a skill receipt")
    if receipt_data.get("source") != manifest["instance"]["id"]:
        raise PackageError(f"the receipt is for a package from {receipt_data.get('source')!r}, "
                           f"not this instance ({manifest['instance']['id']!r})")
    ledger = load_ledger(root)
    exported = next((e for e in ledger["exports"] if e["id"] == receipt_data["id"]
                     and e["version"] == receipt_data["version"]), None)
    if exported is None:
        raise PackageError(f"{receipt_data['id']} {receipt_data['version']} was not exported from this instance")
    if receipt_data.get("package_sha256") and receipt_data["package_sha256"] != exported["sha256"]:
        raise PackageError("the receipt's package hash does not match what was exported")
    key = (receipt_data["id"], receipt_data["version"], receipt_data["recipient"])
    row = next((s for s in ledger["shares"] if (s["id"], s["version"], s["recipient"]) == key), None)
    if receipt_data["event"] == "installed":
        fields = {"accepted_by": receipt_data.get("accepted_by"), "installed": receipt_data.get("installed"),
                  "answered_by": receipt_data.get("answered_by"),
                  "quiz": "passed" if receipt_data.get("passed") else "failed",
                  "attempt": receipt_data.get("attempt"), "recorded": _now()}
        if row is None:
            row = {"id": key[0], "version": key[1], "recipient": key[2], **fields, "events": []}
            ledger["shares"].append(row)
        else:
            row.update(fields)
    elif receipt_data["event"] == "uninstalled":
        if row is None:
            row = {"id": key[0], "version": key[1], "recipient": key[2], "events": []}
            ledger["shares"].append(row)
        row.setdefault("events", []).append({"event": "uninstalled", "date": receipt_data.get("uninstalled"),
                                             "recorded": _now()})
    else:
        raise PackageError(f"unknown receipt event {receipt_data.get('event')!r}")
    _write_json(root / LEDGER_PATH, ledger)
    return row


def share_complete(row: dict) -> bool:
    """Invariant 2: a share is complete only when the ledger row exists and the quiz is passed."""
    return row.get("quiz") == "passed"


def ledger_rows(root: Path, *, stale: bool = False) -> list[dict]:
    ledger = load_ledger(Path(root).resolve())
    latest: dict[str, str] = {}
    for e in ledger["exports"]:
        if e["id"] not in latest or _version_key(e["version"]) > _version_key(latest[e["id"]]):
            latest[e["id"]] = e["version"]
    current: dict[tuple[str, str], dict] = {}
    for s in ledger["shares"]:
        k = (s["id"], s["recipient"])
        if k not in current or _version_key(s["version"]) >= _version_key(current[k]["version"]):
            current[k] = s
    rows = []
    for s in current.values():
        removed = any(e.get("event") == "uninstalled" for e in s.get("events") or [])
        row = {**s, "complete": share_complete(s) and not removed, "uninstalled": removed,
               "latest": latest.get(s["id"]),
               "stale": not removed and _version_key(s["version"]) < _version_key(latest.get(s["id"], s["version"]))}
        rows.append(row)
    return [r for r in rows if r["stale"]] if stale else rows
