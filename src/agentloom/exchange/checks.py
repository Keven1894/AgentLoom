"""What code can decide about the files that would go up. A model is never asked for these."""

from __future__ import annotations

import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from agentloom.packs import PackError, pack_files
from agentloom.skills import packages

_LINK = re.compile(r"\]\(([^)\s]+)\)")
_ID = re.compile(r"\b(skill|knowledge|behavior):([a-z]+):([a-z0-9]+(?:-[a-z0-9]+)*)\b")
_CJK = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_FENCE = re.compile(r"^```.*?^```", re.S | re.M)
_FENCED_COMMAND = re.compile(r"^(?:\$ )?(agentloom(?:-[a-z]+)?(?: .*)?)$", re.M)
_INLINE_COMMAND = re.compile(r"`(agentloom(?:-[a-z]+)?(?: [^`\n]*)?)`")
_SCRIPT = re.compile(r"`(?:[a-z0-9.]+ )?((?:[\w-]+/)+[\w-]+\.(?:py|sh))\b[^`\n]*`")
_SUBCOMMAND = re.compile(r"^[a-z][a-z-]*$")
COMMANDS = {"agentloom": "agentloom.cli", "agentloom-skills": "agentloom.skills.cli",
            "agentloom-team": "agentloom_runtime.service.team_cli", "agentloom-workflow": "agentloom_runtime.workflow.cli",
            "agentloom-session": "agentloom_runtime.session.cli"}


@dataclass(frozen=True)
class Problem:
    file: str
    text: str     # the words that are wrong; a test for next time is made from them
    message: str

    def __str__(self) -> str:
        return f"{self.file}: {self.message}" + (f" ({self.text!r})" if self.text else "")


def check_files(files: Mapping[str, str], upstream: Path, guard, learned: Sequence[Mapping[str, str]] = ()) -> list[Problem]:
    """Private content, language, links, ids, commands and the lessons of earlier runs."""
    out: list[Problem] = []
    exists = lambda p: p in files or (upstream / p).exists()  # noqa: E731
    pack = next(iter(files)).split("/")[1] if files else ""
    for path, text in files.items():
        out += [Problem(path, leak.shown.rstrip("…"), f"line {leak.line}: {leak.rule}") for leak in guard.scan(text)]
        for m in list(_CJK.finditer(text))[:1]:
            out.append(Problem(path, m.group(0), f"line {text.count(chr(10), 0, m.start()) + 1}: public text is English"))
        for m in _LINK.finditer(text):
            target = m.group(1).partition("#")[0]
            if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target):
                continue
            if not exists(posixpath.normpath(posixpath.join(posixpath.dirname(path), target))):
                out.append(Problem(path, m.group(1), "a link that leads nowhere upstream"))
        for m in _ID.finditer(text):
            kind, role, name = m.groups()
            folder = {"skill": f"skills/{name}/SKILL.md", "knowledge": f"knowledge/{name}.md",
                      "behavior": f"behaviors/{name}.md"}[kind]
            if role != "domain" or not exists(f"domains/{pack}/{folder}"):
                out.append(Problem(path, m.group(0), "an id that does not exist upstream"))
        for m in _SCRIPT.finditer(text):
            if not exists(m.group(1)) and not exists(posixpath.normpath(posixpath.join(posixpath.dirname(path), m.group(1)))):
                out.append(Problem(path, m.group(1), "a script that does not exist upstream"))
        out += _commands(path, text)
    for rule in learned:
        text = files.get(rule["file"])
        if text is not None and (rule["text"] in text) != (rule["kind"] == "present"):
            out.append(Problem(rule["file"], rule["text"] if rule["kind"] == "absent" else "",
                               f"learned earlier: this text must be {rule['kind']}: {rule['text']!r}"))
    return list(dict.fromkeys(out))


def _command_lines(text: str) -> list[str]:
    fenced = {m.group(1).strip() for block in _FENCE.findall(text) for m in _FENCED_COMMAND.finditer(block)}
    return sorted(fenced | {m.group(1).strip() for m in _INLINE_COMMAND.finditer(_FENCE.sub("", text))})


def lost_commands(source: Mapping[str, str], files: Mapping[str, str]) -> list[Problem]:
    """Public commands the source runs and no resulting page names any more. ``source``: pack path -> source text."""
    kept = "\n".join(files.values())
    out = []
    for path, text in source.items():
        for line in _command_lines(text):
            name, *rest = line.split()
            command = " ".join([name, *rest[:1]]) if rest and _SUBCOMMAND.match(rest[0]) else name
            if name in COMMANDS and not re.search(re.escape(command) + r"(?![\w-])", kept):
                if not _commands(path, f"`{command}`"):  # one that does not exist may go
                    out.append(Problem(path, command, "the source runs this public command; it must stay"))
    return list(dict.fromkeys(out))


def _commands(path: str, text: str) -> list[Problem]:
    out = []
    for line in _command_lines(text):
        name, *rest = line.split()
        if name not in COMMANDS:
            if name != "agentloom-runtime":
                out.append(Problem(path, name, "a command that does not exist"))
            continue
        words = []
        for word in rest:
            if not _SUBCOMMAND.match(word):
                break
            words.append(word)
        if words and not _help(name, tuple(words)):
            out.append(Problem(path, " ".join([name, *words]), "a command that does not exist"))
    return out


_known: dict[tuple[str, tuple[str, ...]], bool] = {}


def _help(name: str, words: tuple[str, ...]) -> bool:
    """Do these subcommands exist? ``--help`` runs nothing else. Later words may be arguments, so any prefix that is
    a subcommand counts, but the first word must be one."""
    if (name, words) not in _known:
        done = subprocess.run([sys.executable, "-m", COMMANDS[name], *words[:2], "--help"], capture_output=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=60)
        ok = done.returncode == 0
        if not ok and len(words) > 1:  # the second word may be an argument
            ok = _help(name, words[:1]) and "invalid choice" not in done.stderr
        _known[name, words] = ok
    return _known[name, words]


def check_quiz(quiz: Sequence[Mapping[str, Any]], files: Mapping[str, str]) -> list[Problem]:
    text = "\n".join(files.values())
    return [Problem("quiz", "", p) for p in packages.check_quiz({"checked_by": "code", "questions": list(quiz)}, text)]


def try_install(files: Mapping[str, str], upstream: Path, pack: str) -> tuple[list[Problem], dict[str, str]]:
    """Install the pack in an empty instance and accept its proposals: ``(problems, the files that landed)``."""
    from agentloom import lifecycle

    with tempfile.TemporaryDirectory(prefix="agentloom-exchange-") as raw:
        tree, root = Path(raw) / "co", Path(raw) / "agent"
        shutil.copytree(upstream / "domains" / pack, tree / "domains" / pack)
        for path, text in files.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_text(text, encoding="utf-8")
        try:
            landed = {f.path: f.content for f in pack_files(tree, pack, "agents/skills") if f.source in files}
            lifecycle.init(root, name="Empty", layer0="none", verify=False, packs=(pack,), co_agenticos=tree)
        except (PackError, SystemExit) as exc:
            return [Problem("install", "", str(exc))], {}
        for name in lifecycle.upgrade(root, check=True, co_agenticos=tree, session_store=False).proposals:
            done = lifecycle._run_module(root, "agentloom.kg.accept_proposal", "--root", str(root), "--proposal", name,
                                         capture=True)
            if done.returncode:
                return [Problem("install", "", f"{name} cannot be accepted: {(done.stdout + done.stderr)[-300:]}")], landed
        bad = [f"{name}: {detail}" for name, state, detail in lifecycle.run_checks(root) if state != "ok"]
        return [Problem("install", "", b) for b in bad], landed
