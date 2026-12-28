"""The two steps after a person's yes: open the pull request (``publish``), or write the changes in (``apply``)."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Sequence

from agentloom.exchange.bundle import Memory
from agentloom.exchange.config import MEMORY_DIR, ExchangeError, load
from agentloom.exchange.push import action_of, load_files, sha_of

REVIEWED = f"{MEMORY_DIR}/reviewed.json"


def _run(command: Sequence[str], cwd: Path) -> str:
    done = subprocess.run(list(command), cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    if done.returncode:
        raise ExchangeError(f"{' '.join(command[:3])} failed: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout.strip()


def _open(root: Path, run_id: str, workflow: str):
    from agentloom_runtime.workflow.cli import open_run

    run = open_run(root, run_id)
    if run.workflow != workflow:
        raise ExchangeError(f"{run_id} is not a run of {workflow}")
    if run.events("done"):
        raise ExchangeError(f"{run_id} was already carried out")
    return run


def fetch_upstream(repo: str, folder: Path) -> Path:
    """A fresh copy of the upstream repository's main branch."""
    _run(["git", "clone", "-q", "--depth", "1", "--branch", "main", f"https://github.com/{repo}.git", str(folder)], folder.parent)
    return folder


def publish(root: Path, run_id: str, *, gh: str = "gh", fetch: Callable[[str, Path], Path] = fetch_upstream) -> str:
    """Open the pull request for an approved push. Merging it and releasing are decisions of their own."""
    from agentloom_runtime.workflow import fingerprint, require_approval

    config = load(root)
    run = _open(root, run_id, "exchange-push")
    files = load_files(run.dir)
    memory = (run.dir / "memory.json").read_text(encoding="utf-8")
    require_approval(run, action_of(run.subject), fingerprint({**files, "memory.json": memory}))
    models = [e["model"] for e in run.events("model_reply")]
    branch = f"exchange/{run_id.removeprefix('exchange-push-').lower()}"
    with tempfile.TemporaryDirectory(prefix="agentloom-publish-") as raw:
        tree = fetch(config.upstream, Path(raw) / "upstream")
        seen = (run.events("upstream") or [{"files": {}}])[-1]["files"]
        moved = [path for path in files if sha_of(tree / path) != seen.get(path)]
        if moved:  # writing them would undo what somebody else merged in the meantime
            raise ExchangeError(f"changed upstream since this run: {', '.join(moved)}. Run push again; replies already "
                                "paid for are reused")
        _run(["git", "switch", "-q", "-c", branch], tree)
        for path, text in files.items():
            target = (tree / path).resolve()
            if tree.resolve() not in target.parents:
                raise ExchangeError(f"{path} is outside the repository")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        _run(["git", "add", "--", *files], tree)
        if not _run(["git", "status", "--porcelain"], tree):
            raise ExchangeError("upstream already has exactly this content")
        title = f"{run.subject}: {'update' if (Memory.load(root, run.subject)).published else 'add'} from an instance"
        _run(["git", "commit", "-q", "-m", title], tree)
        _run(["git", "push", "-q", "origin", branch], tree)
        body = "\n".join([
            "Sent with `agentloom exchange`.", "", *(f"- `{p}`" for p in files), "",
            "Before this pull request: a check for private content, links, ids and commands; an installation in an empty "
            "instance; " + (f"a rewrite and a review by models of different vendors ({', '.join(dict.fromkeys(models))}); "
                            if models else "no model was needed, every block was accepted before; ")
            + "and a named person's approval of exactly this content.", ""])
        url = _run([gh, "pr", "create", "--repo", config.upstream, "--base", "main", "--head", branch, "--title", title,
                    "--body", body], tree)
    path = root / MEMORY_DIR / f"{run.subject}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(memory, encoding="utf-8")
    run.log("done", url=url)
    return url


def reviewed(root: Path) -> dict[str, str]:
    """SHA-256 of upstream texts that need no second review -> the run that saw them, or the bundle we sent."""
    path = root / REVIEWED
    out = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for file in sorted((root / MEMORY_DIR).glob("*.json")):
        if file.name != Path(REVIEWED).name:
            out.update({sha: file.stem for sha in Memory.load(root, file.stem).published.values()})
    return out


def apply(root: Path, run_id: str) -> str:
    """Put an approved pull on a new branch of the instance. Merging it is the person's normal way of working."""
    from agentloom_runtime.workflow import fingerprint, require_approval

    run = _open(root, run_id, "exchange-pull")
    patch = (run.dir / "changes.patch").read_bytes().decode("utf-8")
    require_approval(run, "take in upstream changes", fingerprint({"patch": patch}))
    base = json.loads((run.dir / "base.json").read_text(encoding="utf-8"))["commit"]
    if _run(["git", "rev-parse", "HEAD"], root) != base or _run(["git", "status", "--porcelain", "--untracked-files=no"], root):
        raise ExchangeError("the repository changed since this run (another commit, or files not committed): run pull again; "
                            "what was reviewed is not paid for twice")
    branch = f"exchange/{run_id.removeprefix('exchange-').lower()}"
    _run(["git", "switch", "-q", "-c", branch], root)
    _run(["git", "apply", "--index", "--whitespace=nowarn", str(run.dir / "changes.patch")], root)
    _run(["git", "commit", "-q", "-m", "Take in upstream changes (agentloom exchange pull)"], root)
    run.log("done", branch=branch)
    return branch
