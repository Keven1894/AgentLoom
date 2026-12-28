"""Chapter 8 of the manual, run as it is written: Ana and Ben join a team on this system and work together for a day.

    python tests/from_zero/join.py                                              Linux, macOS (bash), Windows (PowerShell)
    python tests/from_zero/join.py --runtime rt.tar.gz --agentloom al.tar.gz    with packages that are not released yet

It runs the chapter's own code blocks, marked `<!-- join:... -->` and `<!-- second:... -->`, and changes only the addresses
and names in them. The team server runs in this process on a SQLite file, without its web server and its mail: a code is
taken from where it would have been mailed. Every program is started the way an assistant starts it, with pipes and nobody
to type, and the texts are in several languages, because that is where systems differ.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO, WINDOWS = Path(__file__).resolve().parents[2], os.name == "nt"
NEXT, LATER = "把新价目表发给 Ben → 再确认", "Prüfen: 周末价 ≠ 平日价"
TITLE, BODY, ANSWER = "Précio — 价目表", "Kannst du Samstag? ✓ 可以吗？", "可以 👍"
PAGE = "# 价目表\n\n上门维修一次 120 美元。A weekend visit costs 180 dollars.\n"
TEAM = """[team]
id = "acme"
name = "Acme Services"
contact = "ana"
[server]
domain = "team.example.com"
[mail]
account = "robot@example.com"
server = "smtp.example.com"
port = 587
[[member]]
id = "ana"
name = "Ana Example"
email = "ana@example.com"
[[member]]
id = "ben"
name = "Ben Example"
email = "ben@example.com"
"""


def team_server(folder: Path, box: list):
    """The two services that hold a team's data, behind one address, as on a real server. Returns the address, and a
    function that takes the server off the network and puts it back."""
    os.environ.update(AGENTLOOM_DB_DRIVER="sqlite", AGENTLOOM_DB_PATH=str(folder / "server.db"), AGENTLOOM_ENV_FILE=os.devnull)
    from agentloom_runtime.db import connect
    from agentloom_runtime.db.migrate import apply_migrations
    from agentloom_runtime.service.mcp_http import serve
    from agentloom_runtime.session import service as sessions
    from agentloom_runtime.session.tokens import MemoryAuditSink, MemoryTokenStore
    from agentloom_runtime.teamserver.app import Team
    from agentloom_runtime.teamserver.config import Live, TeamConfig

    conn = connect()
    for group in ("core", "session", "service", "team", "events", "business", "server"):
        apply_migrations(group, conn=conn)
    conn.close()
    (folder / "team.toml").write_text(TEAM, encoding="utf-8")
    tokens, everyone = MemoryTokenStore(), frozenset("*")
    team = Team(Live(folder / "team.toml"), send=lambda *mail: box.append(mail), session_tokens=tokens)
    parts = {"mcp": serve(team.service, port=0), "session": sessions.serve(sessions.SessionService(
        tokens, MemoryAuditSink(), guarded_agents=everyone, device_lane_agents=everyone, private_sessions=True), port=0)}

    class Front(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            name = self.path.split("/")[1]
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            inner = http.client.HTTPConnection("127.0.0.1", parts[name].server_address[1], timeout=60)
            inner.request("POST", self.path.removeprefix("/session"), body, {
                k: v for k, v in self.headers.items() if k.lower() in ("authorization", "content-type", "accept")})
            reply = inner.getresponse()
            data = reply.read()
            self.send_response(reply.status)
            self.send_header("Content-Type", reply.headers["Content-Type"])
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    fronts = [ThreadingHTTPServer(("127.0.0.1", 0), Front)]
    where = fronts[0].server_address

    def reachable(yes: bool) -> None:
        if yes:
            fronts.append(ThreadingHTTPServer(where, Front))
            threading.Thread(target=fronts[-1].serve_forever, daemon=True).start()
        else:
            fronts[-1].shutdown()
            fronts[-1].server_close()

    for server in (*parts.values(), fronts[0]):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    TeamConfig.url = property(lambda self: "http://%s:%s" % where)
    return "http://%s:%s" % where, reachable


class Computer:
    """One person's computer: runs the chapter's blocks, and the commands of an assistant's day."""

    def __init__(self, name: str, home: Path, swap: dict, env: dict, box: list):
        self.name, self.folder, self.swap, self.box = name, home / f"{name}-agent", swap, box
        self.env = env | {"HOME": str(home), "USERPROFILE": str(home)}  # nothing of this computer's owner is read or written
        home.mkdir()

    def run(self, *command: str, given: str = "", errors: str = "strict", **more: str) -> str:
        done = subprocess.run(command, cwd=self.folder if self.folder.is_dir() else self.folder.parent, env={**self.env, **more},
                              capture_output=True, timeout=600,
                              **({"input": given.encode("utf-8")} if given else {"stdin": subprocess.DEVNULL}))
        if done.returncode:
            raise SystemExit("FAILED for {}, exit {}: {}\n{}\n{}".format(self.name, done.returncode, " ".join(command)[-900:], *(
                s.decode("utf-8", "replace")[-3000:] for s in (done.stdout, done.stderr))))
        return done.stdout.decode("utf-8", errors).replace("\r\n", "\n")

    def shell(self, code: str) -> str:
        if not WINDOWS:
            return self.run("bash", "-euo", "pipefail", "-c", code)
        # PowerShell 5.1, which every Windows has. It goes on after a program that failed, so ask after each line.
        lines = [f"{line}\nif ($LASTEXITCODE) {{ exit $LASTEXITCODE }}" for line in code.splitlines()]
        return self.run("powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                        "\n".join(["$ErrorActionPreference = 'Stop'", *lines]), errors="replace")

    def follow(self, section: str) -> None:
        """The chapter's blocks for this system, in order. Nobody can type, so the registration asks for a second command."""
        text = (REPO / "docs/manual/08-working-as-a-team.md").read_text(encoding="utf-8")
        blocks = re.findall(rf"<!-- {section}:{'windows' if WINDOWS else 'posix'} -->\n```\w+\n(.*?)\n```", text, re.S)
        assert blocks, f"no blocks {section} for this system in chapter 8"
        for line in "\n".join(blocks).splitlines():
            for old, new in self.swap.items():
                line = line.replace(old, new)
            before, _, folder = line.partition(f"cd {self.name}-agent")
            out = self.shell(line)
            if "enroll_device" in line:
                then = re.search(r"^  (.*--code) <8 digits>$", out, re.M).group(1)
                out = self.shell(f"{then} {self.code()}")
                assert f"for {self.name} for 180 days" in out, out
            if "check_setup" in line:
                assert "READY" in out, out

    def code(self) -> str:
        mails = [text for to, _, text in self.box if to == f"{self.name}@example.com"]
        return re.findall(r"^ +(\d{8})$", "\n".join(mails), re.M)[-1]

    def ours(self, program: str, *arguments: str, **more: str) -> str:
        where = self.folder / ".venv" / ("Scripts" if WINDOWS else "bin") / (program + (".exe" if WINDOWS else ""))
        return self.run(str(where), *arguments, **more)


def day(ana: Computer, ben: Computer, reachable) -> None:
    """What the chapter's tables promise, in the order of a day."""
    ana.ours("agentloom-session", "checkpoint", "--next", NEXT)
    assert NEXT in ana.ours("agentloom-session", "resume")
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "session_get_checkpoint", "arguments": {}}}
    answer = json.loads(ana.ours("agentloom-session-mcp", given=json.dumps(ask) + "\n").splitlines()[-1])
    assert NEXT in answer["result"]["content"][0]["text"], answer  # how an editor asks for the same

    (ana.folder / "docs/notes").mkdir(parents=True)
    (ana.folder / "docs/notes/price-list.md").write_text(PAGE, encoding="utf-8")
    ana.ours("python", "-m", "agentloom.kg.propose_node", "--root", ".", "--type", "knowledge", "--slug", "price-list", "--title", TITLE,
             "--justification", "上门维修多少钱", "--path", "docs/notes/price-list.md", "--author", "ana", "--source-context", "a test")
    for person, expected in ((ana, 6), (ben, 5)):  # Ana's page, and the working rules that `--pack general` proposes
        waiting = sorted((person.folder / "agents/knowledge-graphs/proposals").glob("*.json"))
        assert len(waiting) == expected, waiting
        for proposal in waiting:
            person.ours("python", "-m", "agentloom.kg.accept_proposal", "--proposal", proposal.name)
        person.run("git", "add", "-A")
        person.run("git", "commit", "-qm", "价目表")
        person.run("git", "push", "-q")
        person.ours("agentloom", "kg", "sync")

    item, find = "knowledge:domain:price-list", ("agentloom", "kg", "search", "上门维修多少钱")
    give = ("agentloom-team", "share", "give", item, "--to", "person:ben")
    assert "120" in ana.ours(*find) and "120" not in ben.ours(*find)
    ana.ours(*give)
    assert "120" not in ben.ours(*find)  # shown to Ana only
    ana.ours(*give, "--yes")
    assert "120" in ben.ours(*find) and "上门维修一次 120 美元" in ben.ours("agentloom", "kg", "read", item, "--from", "ana")

    ana.ours("agentloom-team", "send", "--to", "ben", "--title", TITLE, "--body", BODY)
    news = ben.ours("agentloom-team", "check")
    assert TITLE in news and BODY in news, news
    ben.ours("agentloom-team", *re.search(r"^  agentloom-team (seen .+)$", news, re.M).group(1).split())
    assert "0 new message(s)" in ben.ours("agentloom-team", "check")
    message = re.search(r"^\[WAITING ON YOU\] .* \| (\S+) \| last", news, re.M).group(1)
    ben.ours("agentloom-team", "reply", message, "--body", ANSWER, "--status", "resolved")
    assert ANSWER in ana.ours("agentloom-team", "check")

    ana.ours("agentloom-team", "share", "private", item)
    assert "120" not in ben.ours(*find)
    for person in (ana, ben):
        report = person.ours("agentloom", "doctor")
        assert not re.search(r"^\[(FAIL|warn)", report, re.M), report
        assert "takes this computer's checkpoints" in person.ours("agentloom-session", "doctor")  # the rule files name it

    reachable(False)
    assert "spooled locally" in ana.ours("agentloom-session", "checkpoint", "--next", LATER)
    reachable(True)
    assert "saved" in ana.ours("agentloom-session", "spool", "flush")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runtime", help="an archive of agentloom-runtime, instead of the release that AgentLoom names")
    ap.add_argument("--agentloom", help="an archive of AgentLoom (default: what is committed in this checkout)")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    started = time.monotonic()

    def say(what: str) -> None:
        print(f"[{time.monotonic() - started:4.0f} s] {what}", flush=True)

    with tempfile.TemporaryDirectory(prefix="join-", ignore_cleanup_errors=True) as temporary:
        folder, box = Path(temporary).resolve(), []
        # names without a dash: pip keeps what it builds from a file named like "name-version" and would use an old build again
        package, runtime = folder / "agentloom.tar.gz", folder / "runtime.tar.gz"
        if a.agentloom:
            shutil.copyfile(a.agentloom, package)
        else:
            subprocess.run(["git", "-C", str(REPO), "archive", "--prefix=agentloom/", "-o", str(package), "HEAD"], check=True)
        if a.runtime:
            shutil.copyfile(a.runtime, runtime)
        install = (f'"agentloom-runtime @ {runtime.as_uri()}" "agentloom @ {package.as_uri()}"' if a.runtime else
                   f'"agentloom[runtime] @ {package.as_uri()}"')
        chapter = (REPO / "docs/manual/08-working-as-a-team.md").read_text(encoding="utf-8")
        released = re.search(r'"agentloom\[runtime\] @ [^"]+"', chapter).group(0)
        (folder / "gitconfig").write_text("[user]\n\tname = Example\n\temail = someone@example.com\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENTLOOM_", "PYTHON", "GIT_")) and k != "DATABASE_URL"}
        downloads = subprocess.run([sys.executable, "-m", "pip", "cache", "dir"], capture_output=True, text=True).stdout.strip()
        env |= {"GIT_CONFIG_GLOBAL": str(folder / "gitconfig"), "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_CACHE_DIR": downloads}
        address, reachable = team_server(folder, box)
        say(f"the team server answers at {address}")

        def computer(name: str, home: str, **more: str) -> Computer:
            repository = str(folder / f"{name}.git")
            return Computer(name, folder / home, {
                "ana-": f"{name}-", "--name ana": f"--name {name}", "https://team.example.com": address, released: install,
                "<address of your empty private repository>": repository, "<address of your private repository>": repository}, env | more, box)

        # Git for Windows turns line ends into its own when it takes files out: Ana's second computer does so on every system
        ana, ben, desktop = computer("ana", "1"), computer("ben", "2"), computer(
            "ana", "3", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf", GIT_CONFIG_VALUE_0="true")
        for name in ("ana", "ben"):
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(folder / f"{name}.git")], check=True)
        with ThreadPoolExecutor() as pool:
            list(pool.map(lambda person: person.follow("join"), (ana, ben)))
        say("Ana and Ben have joined")
        day(ana, ben, reachable)
        say("a day of the two is over")
        desktop.follow("second")
        out = desktop.ours("agentloom-session", "resume")
        assert LATER in out and "dev/ana-laptop" in out, out
        report = desktop.ours("agentloom", "doctor")
        assert not re.search(r"^\[(FAIL|warn)", report, re.M), report
        say("Ana goes on at her second computer")
    print("Chapter 8 works on this system.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
