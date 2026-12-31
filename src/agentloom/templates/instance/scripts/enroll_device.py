#!/usr/bin/env python3
"""Register this computer with the team server: a code is emailed to you, and this computer gets its own access.

    python3 scripts/enroll_device.py --device work-laptop                   (Windows: py -3 ...)
    python3 scripts/enroll_device.py --device work-laptop --code 12345678   finish, when an assistant runs it
    python3 scripts/enroll_device.py --list                                 your registered computers
    python3 scripts/enroll_device.py --revoke old-laptop                    end one computer's access

The access goes straight into `.env` and is never printed. Your work continues on the new computer: the
server finds sessions by your agent and repository, not by computer. Registering a name again renews its
access. Lost a computer? Use --revoke from another one, or Computers on the team's web page.

Run in a terminal, it asks for the emailed code. Run by an assistant (no terminal to type into), it sends
the code and stops; you read the code in your email and tell the assistant, which runs the same command
again with --code. That also finishes a registration whose prompt was interrupted. Standard library only,
so it works before `.venv` exists.

Managed by AgentLoom: `agentloom upgrade` replaces this file while it is unedited.
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
URL, TOKEN = "AGENTLOOM_MCP_URL", "AGENTLOOM_MCP_TOKEN"
WINDOWS = os.name == "nt"
PYTHON = "py -3" if WINDOWS else "python3"


class Stop(Exception):
    """Shown to the person; the exit code is 1."""


def endpoint(server: str) -> str:
    """`https://team.example.org` -> `https://team.example.org/mcp`. A code and tokens need https."""
    parts = urllib.parse.urlsplit(server.strip())
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")):
        raise Stop("the server address must start with https://")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path if parts.path not in ("", "/") else "/mcp", "", ""))


FETCH = """[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
$request = [Net.WebRequest]::Create($env:AGENTLOOM_FETCH); $request.Timeout = 30000
try { $request.GetResponse().Close() } catch { }
[Threading.Thread]::Sleep(1000)"""


def fetch_authority(url: str) -> None:
    """Windows fetches the authority behind a certificate when a program of its own first meets it, and Python sees only
    those that are there. So on a new computer Windows' own PowerShell has to open the address once. Not
    its curl: on some machines the authority was not stored after it, in more than half of the tries."""
    shell = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    try:
        subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", FETCH], env=dict(os.environ, AGENTLOOM_FETCH=url),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass  # the request after it says what is wrong


def no_authorities() -> str:
    """What to do when this Python knows no certificate authority at all; empty when it knows some."""
    folder = ssl.get_default_verify_paths().capath
    if ssl.create_default_context().cert_store_stats()["x509_ca"] or (folder and os.listdir(folder)):
        return ""
    return ("this Python does not know any certificate authority yet, so it trusts no https address. " + (
        "Open the folder Applications > Python %d.%d, double-click Install Certificates.command, then run this again"
        % sys.version_info[:2] if sys.platform == "darwin" else "Install the package ca-certificates, then run this again"))


def call(url: str, tool: str, arguments: dict, token: Optional[str] = None, again: bool = False) -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "agentloom-enroll"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": tool, "arguments": arguments}}).encode()
    try:
        # its own context: from 3.12 on Python keeps the first one, which does not know what Windows has fetched since
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=60,
                                    context=ssl.create_default_context()) as reply:
            rpc = json.loads(reply.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise Stop("this computer's access has ended or was never valid; register it with --device") from None
        raise Stop("%s answered HTTP %d; %s" % (url, exc.code, "check the address" if exc.code < 500 else
                   "the server is not working right now, so try again in a few minutes")) from None
    except (OSError, ValueError) as exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):
            if WINDOWS and not again:
                fetch_authority(url)
                return call(url, tool, arguments, token, again=True)
            if no_authorities():
                raise Stop(no_authorities()) from None
        raise Stop("no usable answer from %s (%s); check the address, the network, and whether the editor's "
                   "shell sandbox blocks it" % (url, getattr(exc, "reason", exc))) from None
    result = rpc.get("result") or {}
    text = (result.get("content") or [{}])[0].get("text", "")
    if "error" in rpc or result.get("isError"):
        message = (rpc.get("error") or {}).get("message") or text or "the request failed"
        if "unknown tool" in message.lower():
            message = "this server does not register computers by email; ask its owner for a token"
        raise Stop(message)
    return json.loads(text) if text else {}


# --- this instance ---------------------------------------------------------------------------------------------


def manifest(root: Path) -> dict:
    try:
        return json.loads((root / ".agentloom" / "instance.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def env_values(root: Path) -> dict:
    found = {}
    path = root / ".env"
    for raw in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            found[key.strip()] = value.strip().strip('"').strip("'")
    return found


def server_of(root: Path, given: Optional[str]) -> str:
    # the shell before .env, as for the token: the two belong together
    server = (given or os.environ.get(URL) or env_values(root).get(URL)
              or (manifest(root).get("team") or {}).get("service_url"))
    if not server:
        raise Stop("which server? add --server https://... (the address of your team's web page)")
    return endpoint(server)


def member_of(root: Path, given: Optional[str]) -> str:
    mine = str((manifest(root).get("instance") or {}).get("id") or "")
    if given and mine and given != mine:
        raise Stop("this folder is the instance '%s', not '%s'. A member's id on the server and the id of their "
                   "instance must be the same; ask the administrator, or make the instance with that id" % (mine, given))
    if not (given or mine):
        raise Stop("no .agentloom/instance.json here; run this in your agent's folder, or add --member <your id>")
    return given or mine


def write_private(path: Path, text: str) -> None:
    """Replace the file in one step, readable by this user only."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def with_values(text: str, values: dict) -> str:
    """The .env text with these keys set where they stand, or at the end; everything else is kept."""
    left, out = dict(values), []
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in values:
            if key in left:
                out.append("%s=%s" % (key, left.pop(key)))
        else:
            out.append(line)
    return "\n".join(out + ["%s=%s" % kv for kv in left.items()]) + "\n"


def git(root: Path, *command: str) -> int:
    """git's exit code; 128 when this is no repository or git is not installed."""
    try:
        return subprocess.run(["git", "-C", str(root), *command], capture_output=True).returncode
    except OSError:
        return 128


def keep_out_of_git(root: Path) -> None:
    """`.env` is about to hold tokens: make sure git ignores it."""
    if git(root, "ls-files", "--error-unmatch", ".env") == 0:  # .gitignore does nothing for a file git has already
        raise Stop("git tracks .env here, so this computer's access would be published with the next commit. Take it out "
                   "of git first (the file itself stays): git rm --cached .env && git commit -m \"Stop tracking .env\"")
    for name in (".env", pending_file(root).name):
        if git(root, "check-ignore", "-q", name) == 1:
            path = root / ".gitignore"
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            path.write_text(text + ("" if not text or text.endswith("\n") else "\n") + name + "\n", encoding="utf-8")
            print("Added %s to .gitignore." % name)


# --- registering -------------------------------------------------------------------------------------------------


def pending_file(root: Path) -> Path:
    return root / ".env.enroll-pending"


def finish(root: Path, server: str, enroll_id: str, code: str) -> None:
    keep_out_of_git(root)  # before the code is used up
    got = call(server, "device/enroll_finish", {"enroll_id": enroll_id, "code": "".join(code.split())})
    pending_file(root).unlink(missing_ok=True)
    env, before = root / ".env", env_values(root)
    # agentloom-team sends a message and an email together. Without a mail account it would send nothing, so say that
    # this computer uses messages only. Whoever set either of the two already keeps what they set.
    messages_only = not any(os.environ.get(k) or before.get(k) for k in ("EMAIL_ACCOUNT", "AGENTLOOM_TEAM_EMAIL"))
    write_private(env, with_values(env.read_text(encoding="utf-8") if env.is_file() else "", {
        **({"AGENTLOOM_TEAM_EMAIL": "off"} if messages_only else {}),
        "AGENTLOOM_AGENT_ID": got["agent_id"], "AGENTLOOM_OPERATOR_ID": got["agent_id"],
        "AGENTLOOM_SESSION_URL": got["session_url"], "AGENTLOOM_SESSION_TOKEN": got["session_token"],
        URL: got["mcp_url"], TOKEN: got["mcp_token"]}))
    days = got.get("expires_days")
    print("Registered '%s' for %s%s. Its access is in .env." % (
        got["device"], got["agent_id"], " for %s days" % days if days else ""))
    if (root / ".agentloom" / "local.db").is_file() and not before.get("AGENTLOOM_SESSION_URL"):
        print("New work sessions go to the server; earlier ones stay on this computer, in .agentloom/local.db. Until your first\n"
              "checkpoint on the server, agentloom-session resume shows where the last of them stopped.")
    if not manifest(root).get("team"):
        print("To share knowledge with the team as well: agentloom kg join --owner %s --service-url %s" % (
            got.get("team", "<team>"), got["mcp_url"]))
    print("Next: %s scripts/check_setup.py" % PYTHON if (root / "scripts" / "check_setup.py").is_file()
          else "Next: agentloom-session resume")


def start(root: Path, server: str, member: str, device: str) -> None:
    keep_out_of_git(root)
    begun = call(server, "device/enroll_start", {"agent_id": member, "device": device})
    print(begun.get("message") or "A code is on its way to your email address.")
    print("The code works for %s minutes." % begun.get("expires_minutes", 15))
    # also with a prompt: whoever cannot answer it can still finish with --code
    write_private(pending_file(root), json.dumps({"server": server, "device": device, "enroll_id": begun["enroll_id"]}))
    while sys.stdin.isatty():
        try:
            return finish(root, server, begun["enroll_id"], input("The 8-digit code: "))
        except EOFError:  # nobody can type here: Windows calls "no input" a terminal
            print()
            break
        except Stop as exc:
            if "left" not in str(exc):  # used up or expired: another try cannot help
                pending_file(root).unlink(missing_ok=True)
                raise
            print(exc)
    print("Ask the person for the 8-digit code in that email, then run:")
    print("  %s scripts/enroll_device.py --device %s --code <8 digits>" % (PYTHON, device))


def finish_pending(root: Path, device: str, code: str) -> None:
    path = pending_file(root)
    try:
        pending = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop("nothing to finish here; run --device %s first, without --code" % device) from None
    if pending.get("device") != device:
        raise Stop("the code was asked for '%s', not '%s'" % (pending.get("device"), device))
    try:
        finish(root, pending["server"], pending["enroll_id"], code)
    except Stop as exc:
        if "expired" in str(exc):
            path.unlink(missing_ok=True)
        raise


def main(argv: Optional[list] = None, root: Path = ROOT) -> int:
    for stream in (sys.stdout, sys.stderr):  # on Windows a pipe has another encoding, and an assistant reads UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding=stream.encoding if stream.isatty() else "utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--device", help="a short name for this computer, such as work-laptop")
    what.add_argument("--list", action="store_true", help="your registered computers")
    what.add_argument("--revoke", metavar="DEVICE", help="end one computer's access")
    p.add_argument("--code", help="the emailed code, to finish a registration that an assistant started")
    p.add_argument("--server", help="the team server, https://... (default: from .env or .agentloom/instance.json)")
    p.add_argument("--member", help="your id on the server (default: this instance's id)")
    a = p.parse_args(argv)
    if a.code and not a.device:
        p.error("--code goes with --device")
    device = (a.device or "").strip().lower()
    try:
        if a.device:
            if a.code:
                finish_pending(root, device, a.code)
            else:
                start(root, server_of(root, a.server), member_of(root, a.member), device)
            return 0
        server, token = server_of(root, a.server), os.environ.get(TOKEN) or env_values(root).get(TOKEN)
        if not token:
            raise Stop("this computer is not registered yet; start with --device <a short name>")
        if a.revoke:
            done = call(server, "device/revoke", {"device": a.revoke}, token)
            print("Ended the access of '%s'." % done["device"] if done.get("revoked")
                  else "No live access under the name '%s'." % done.get("device", a.revoke))
            return 0
        for d in call(server, "device/list", {}, token)["devices"]:
            print("%-20s last used %-16s  access ends %s%s" % (
                d["device"], d.get("last_used_at") or "never", (d.get("expires_at") or "never")[:10],
                "  <- this computer" if d.get("this_computer") else ""))
        return 0
    except Stop as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped; this computer is not registered yet." + (
            " With the emailed code: --device %s --code <8 digits>" % device if a.device and pending_file(root).is_file() else ""),
            file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
