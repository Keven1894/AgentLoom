#!/usr/bin/env python3
"""Read-only preflight for this AgentLoom instance on this computer.

Run it first on a new machine, or whenever `agentloom-session` or `agentloom` is not found:

    python3 scripts/check_setup.py        (macOS / Linux)
    py -3 scripts/check_setup.py          (Windows)

It uses only the Python standard library, so it works before the instance's `.venv` exists
(the commands `agentloom doctor` and `agentloom-session resume` do not). It changes nothing and
never prints the value of a `.env` key, only its name. Exit code 0: ready to resume.
Exit code 1: something is missing; the message names the step in docs/setup-check.md.

Managed by AgentLoom: `agentloom upgrade` replaces this file while it is unedited.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Mapping, Optional

MIN_PYTHON = (3, 11)
PYTHON = "py -3" if os.name == "nt" else "python3"
SESSION_TOKEN_PREFIX = "als_"

#: One result: (state, label, message). State is ok | info | warn | FAIL.
Result = tuple


def read_manifest(root: Path) -> dict:
    path = root / ".agentloom" / "instance.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def parse_env(path: Path) -> dict:
    """KEY=value lines of a .env file (no expansion, quotes stripped)."""
    found: dict = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return found
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        found[key] = value.strip().strip('"').strip("'")
    return found


def venv_bin(root: Path, name: str, system: Optional[str] = None) -> Path:
    if (system or platform.system()) == "Windows":
        return root / ".venv" / "Scripts" / (name + ".exe")
    return root / ".venv" / "bin" / name


def interpreter_version(root: Path, system: Optional[str] = None) -> tuple:
    """Version of the instance's own `.venv` python when it exists, else of this interpreter.

    The script is meant to run on whatever python the machine has (even an old system one), but
    what matters is the interpreter that will actually run the agent.
    """
    py = venv_bin(root, "python", system)
    if py.is_file():
        probe = subprocess.run([str(py), "-c", "import sys; print(*sys.version_info[:3])"],
                               capture_output=True, encoding="utf-8", errors="replace", check=False)
        parts = probe.stdout.split()
        if probe.returncode == 0 and len(parts) == 3 and all(p.isdigit() for p in parts):
            return tuple(int(p) for p in parts)
    return tuple(sys.version_info[:3])


def check_python(version: tuple, has_uv: bool) -> list:
    shown = "%d.%d.%d" % tuple(version[:3])
    if tuple(version[:2]) >= MIN_PYTHON:
        return [("ok", "python", "%s (>= %d.%d)" % (shown, MIN_PYTHON[0], MIN_PYTHON[1]))]
    if has_uv:
        return [("warn", "python", "%s is older than %d.%d; `uv venv .venv --python 3.12` fetches one"
                 % (shown, MIN_PYTHON[0], MIN_PYTHON[1]))]
    return [("FAIL", "python", "%s is older than %d.%d and uv is not installed; docs/setup-check.md step 1"
             % (shown, MIN_PYTHON[0], MIN_PYTHON[1]))]


def check_packages(root: Path, manifest: dict, system: Optional[str] = None) -> list:
    want = manifest.get("framework") or {}
    py, session, cli = (venv_bin(root, n, system) for n in ("python", "agentloom-session", "agentloom"))
    if not (py.is_file() and session.is_file() and cli.is_file()):
        return [("FAIL", ".venv", "missing, or agentloom[runtime] is not installed in it; "
                 "docs/setup-check.md step 2 (install from the release archive, never `pip install agentloom`)")]
    probe = subprocess.run(
        [str(py), "-c", "from importlib import metadata as m; "
         "print(m.version('agentloom'), m.version('agentloom-runtime'))"],
        capture_output=True, encoding="utf-8", errors="replace", check=False)
    if probe.returncode != 0:
        return [("FAIL", "packages", "agentloom[runtime] is not importable in .venv; docs/setup-check.md step 2")]
    parts = probe.stdout.split()
    have = {"agentloom": parts[0] if parts else "?", "agentloom-runtime": parts[1] if len(parts) > 1 else "?"}
    behind = [
        "%s %s (this instance was last upgraded on %s)" % (pkg, have[pkg], want[key])
        for pkg, key in (("agentloom", "agentloom"), ("agentloom-runtime", "agentloom_runtime"))
        if want.get(key) and have[pkg] != want[key]
    ]
    if behind:
        return [("warn", "packages", "; ".join(behind) + "; docs/setup-check.md step 2")]
    return [("ok", "packages", "agentloom %s, agentloom-runtime %s" % (have["agentloom"], have["agentloom-runtime"]))]


def _local_sqlite(effective: Mapping) -> bool:
    return (effective.get("AGENTLOOM_DB_DRIVER", "").lower() == "sqlite"
            or effective.get("DATABASE_URL", "").startswith("sqlite"))


def check_env(root: Path, manifest: dict, environ: Optional[Mapping] = None) -> list:
    results = _check_env(root, manifest, environ)
    if any(r[0] == "FAIL" for r in results) and (root / "scripts" / "enroll_device.py").is_file():
        results.append(("info", "access", "on a team server that registers computers by email, this writes .env: "
                        "%s scripts/enroll_device.py --device <a short name>" % PYTHON))
    return results


def _check_env(root: Path, manifest: dict, environ: Optional[Mapping] = None) -> list:
    """Which .env keys this instance needs, by what the instance is configured to do. Names only."""
    environ = os.environ if environ is None else environ
    env_path = root / ".env"
    if not env_path.is_file():
        return [("FAIL", ".env", "missing in the repository root; copy .env.example to .env and fill it in, "
                 "or place the .env your administrator sent (docs/setup-check.md step 3)")]
    dotenv = parse_env(env_path)
    # The real environment beats .env: a variable exported in the shell is what the tools see.
    effective = dict(dotenv)
    effective.update({k: v for k, v in environ.items() if (k.startswith("AGENTLOOM_") or k == "DATABASE_URL") and v})

    problems = []
    instance_id = str((manifest.get("instance") or {}).get("id") or "")
    agent = effective.get("AGENTLOOM_AGENT_ID", "")
    if not agent:
        problems.append("AGENTLOOM_AGENT_ID is empty")
    elif instance_id and agent != instance_id:
        problems.append("AGENTLOOM_AGENT_ID is '%s', this instance is '%s'" % (agent, instance_id))

    notes = []
    if effective.get("AGENTLOOM_SESSION_URL"):
        token = effective.get("AGENTLOOM_SESSION_TOKEN", "")
        if not token:
            problems.append("AGENTLOOM_SESSION_TOKEN is empty (a session service is configured)")
        elif not token.startswith(SESSION_TOKEN_PREFIX):
            problems.append("AGENTLOOM_SESSION_TOKEN does not start with '%s'" % SESSION_TOKEN_PREFIX)
        notes.append("session service")
    elif _local_sqlite(effective):
        notes.append("local SQLite session store: this computer's memory stays on this computer "
                     "(use a session service to resume elsewhere)")
    elif effective.get("DATABASE_URL", "").startswith("mysql"):
        notes.append("MySQL session store (DATABASE_URL)")
    elif effective.get("AGENTLOOM_DB_DRIVER", "").lower() == "mysql" or effective.get("AGENTLOOM_DB_HOST"):
        missing = [k for k in ("AGENTLOOM_DB_HOST", "AGENTLOOM_DB_NAME", "AGENTLOOM_DB_USER", "AGENTLOOM_DB_PASSWORD")
                   if not effective.get(k)]
        if missing:
            problems.append("MySQL session store needs " + ", ".join(missing))
        notes.append("MySQL session store")
    else:
        # The runtime defaults to MySQL when nothing is set, and `resume` then crashes.
        problems.append("no session store configured: set AGENTLOOM_DB_DRIVER=sqlite (this computer only), "
                        "AGENTLOOM_SESSION_URL + AGENTLOOM_SESSION_TOKEN (a session service), or AGENTLOOM_DB_* (MySQL)")

    team = manifest.get("team") or {}
    if team:
        if not effective.get("AGENTLOOM_MCP_TOKEN"):
            problems.append("AGENTLOOM_MCP_TOKEN is empty (a partner in the team of %s needs the token it sent)"
                            % team.get("owner", "the owner"))
        if not (effective.get("AGENTLOOM_MCP_URL") or team.get("service_url")):
            problems.append("no team service URL: set AGENTLOOM_MCP_URL or team.service_url in the manifest")
        notes.append("team of %s" % team.get("owner", "?"))

    shadowed = sorted(k for k in environ if k.startswith("AGENTLOOM_") and environ[k]
                      and k in dotenv and environ[k] != dotenv[k])
    out = []
    if problems:
        out.append(("FAIL", ".env", "; ".join(problems)))
    else:
        out.append(("ok", ".env", "present (%s; values not shown)" % "; ".join(notes)))
    if shadowed:
        out.append(("warn", "shell env", "exported in the shell and different from .env: %s "
                    "(the shell wins)" % ", ".join(shadowed)))
    return out


def check_git(root: Path) -> list:
    if not (root / ".git").exists() or not shutil.which("git"):
        return []

    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, encoding="utf-8", errors="replace", check=False)
        return done.stdout.strip() if done.returncode == 0 else ""

    head = git("rev-parse", "--short", "HEAD")
    if not head:
        return []
    dirty = len([line for line in git("status", "--porcelain").splitlines() if line.strip()])
    where = "%s@%s" % (git("rev-parse", "--abbrev-ref", "HEAD") or "?", head)
    if dirty:
        return [("warn", "git", "%s with %d uncommitted change(s)" % (where, dirty))]
    return [("ok", "git", "%s, clean (pull before you start: `git pull --ff-only`)" % where)]


def run(root: Path) -> tuple:
    manifest = read_manifest(root)
    name = str((manifest.get("instance") or {}).get("id") or root.name)
    results = [("info", "host", "%s, %s %s (%s)" % (platform.node() or "?", platform.system(),
                                                    platform.release(), platform.machine()))]
    if not manifest:
        results.append(("FAIL", "manifest", ".agentloom/instance.json not found; run this from the instance's "
                        "repository (or its scripts/ folder)"))
    results += check_python(interpreter_version(root), shutil.which("uv") is not None)
    results += check_packages(root, manifest)
    results += check_env(root, manifest)
    results += check_git(root)
    ok = not any(state == "FAIL" for state, _, _ in results)
    return name, results, ok


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # on Windows a pipe has another encoding, and an assistant reads UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding=stream.encoding if stream.isatty() else "utf-8", errors="replace")
    root = Path(__file__).resolve().parent.parent
    name, results, ok = run(root)
    print("=== AgentLoom setup check: %s ===" % name)
    for state, label, message in results:
        print("[%-4s] %-11s %s" % (state, label, message))
    print("")
    if ok:
        print("READY: run `%s resume`." % venv_bin(root, "agentloom-session").relative_to(root))
        return 0
    print("ACTION NEEDED: follow docs/setup-check.md, then run this check again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
