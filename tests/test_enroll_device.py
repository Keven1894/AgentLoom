"""scripts/enroll_device.py, the script `agentloom init --team-of` gives a member's computer."""

from __future__ import annotations

import importlib.util
import io
import json
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from agentloom import lifecycle
from agentloom.instance import load_manifest

SCRIPT = lifecycle.ENROLL_SCRIPT
ISSUED = {"agent_id": "ana", "device": "laptop", "expires_days": 180, "team": "harborline",
          "session_url": "https://team.example.org/session", "session_token": "als_SESSION_SECRET",
          "mcp_url": "https://team.example.org/mcp", "mcp_token": "als_MCP_SECRET"}


def load(root: Path):
    spec = importlib.util.spec_from_file_location("instance_enroll", root / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def member(tmp_path):
    root = tmp_path / "ana"
    lifecycle.init(root, name="ana", layer0="none", verify=False, team_of="harborline",
                   service_url="https://team.example.org")
    return root


@pytest.fixture
def server(member, monkeypatch):
    """The script with a stand-in for the server: right code 12345678."""
    module, calls = load(member), []

    def call(url, tool, arguments, token=None):
        calls.append((url, tool, arguments, token))
        if tool == "device/enroll_start":
            return {"enroll_id": "e1", "expires_minutes": 15, "message": "A code is on its way."}
        if tool == "device/enroll_finish":
            if arguments["code"] != "12345678":
                raise module.Stop("wrong code; 4 attempt(s) left")
            return dict(ISSUED)
        if tool == "device/list":
            return {"devices": [{"device": "laptop", "this_computer": True, "last_used_at": None, "expires_at": "2027-06-25 10:00"}]}
        return {"device": arguments["device"], "revoked": 2}

    monkeypatch.setattr(module, "call", call)
    monkeypatch.delenv("AGENTLOOM_MCP_TOKEN", raising=False)
    module.calls = calls
    return module


def test_only_an_instance_in_a_team_gets_the_script(tmp_path, member):
    solo = tmp_path / "solo"
    lifecycle.init(solo, name="solo", layer0="none", verify=False)
    assert not (solo / SCRIPT).exists() and SCRIPT in load_manifest(member)["managed_files"]
    lifecycle.upgrade(solo)
    assert not (solo / SCRIPT).exists()
    lifecycle.join_team(solo, "harborline", "https://team.example.org")
    assert (solo / SCRIPT).is_file() and not lifecycle.upgrade(solo, check=True).stale


def test_a_partner_from_before_gets_the_script_its_new_instructions_name(member):
    manifest = load_manifest(member)
    del manifest["managed_files"][SCRIPT]
    lifecycle.write_manifest(member, manifest)
    (member / SCRIPT).rename(member / "moved-away.py")  # as AgentLoom 3.11 left it
    assert SCRIPT in (member / "docs/setup-check.md").read_text()
    lifecycle.upgrade(member)
    assert (member / SCRIPT).is_file() and SCRIPT in load_manifest(member)["managed_files"]


def test_join_leaves_an_own_script_of_that_name_alone(tmp_path):
    root = tmp_path / "solo"
    lifecycle.init(root, name="solo", layer0="none", verify=False)
    (root / SCRIPT).write_text("# ours\n", encoding="utf-8")
    report, _ = lifecycle.join_team(root, "harborline", "https://team.example.org")
    assert [a.path for a in report.conflicts] == [SCRIPT] and (root / SCRIPT).read_text(encoding="utf-8") == "# ours\n"


def test_an_assistant_registers_in_two_steps_and_nothing_secret_is_printed(member, server, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    (member / ".env").write_text("# mine\nOPENAI_API_KEY=keep\nAGENTLOOM_MCP_TOKEN=\nAGENTLOOM_DB_DRIVER=sqlite\n", encoding="utf-8")
    assert server.main(["--device", "Laptop"], member) == 0
    url, tool, arguments, token = server.calls[0]
    assert (url, tool, token) == ("https://team.example.org/mcp", "device/enroll_start", None)
    assert arguments == {"agent_id": "ana", "device": "laptop"}
    assert server.pending_file(member).stat().st_mode & 0o077 == 0
    assert server.main(["--device", "laptop", "--code", "00000000"], member) == 1
    assert server.pending_file(member).exists(), "a typo can be corrected"
    assert server.main(["--device", "laptop", "--code", "1234 5678"], member) == 0
    assert not server.pending_file(member).exists()
    env = server.env_values(member)
    assert env["AGENTLOOM_MCP_TOKEN"] == "als_MCP_SECRET" and env["AGENTLOOM_SESSION_TOKEN"] == "als_SESSION_SECRET"
    assert env["AGENTLOOM_AGENT_ID"] == "ana" and env["OPENAI_API_KEY"] == "keep"
    text = (member / ".env").read_text(encoding="utf-8")
    assert text.startswith("# mine\n") and text.count("AGENTLOOM_MCP_TOKEN=") == 1
    assert (member / ".env").stat().st_mode & 0o077 == 0
    out = capsys.readouterr()
    assert "SECRET" not in out.out + out.err and "for 180 days" in out.out
    assert env["AGENTLOOM_TEAM_EMAIL"] == "off"  # no mail account here


@pytest.mark.parametrize("mine", ["EMAIL_ACCOUNT=ana@example.org", "AGENTLOOM_TEAM_EMAIL=on"])
def test_a_computer_with_a_mail_account_or_its_own_choice_keeps_it(member, server, monkeypatch, mine):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    (member / ".env").write_text(mine + "\n", encoding="utf-8")
    assert server.main(["--device", "laptop"], member) == 0
    assert server.main(["--device", "laptop", "--code", "12345678"], member) == 0
    text = (member / ".env").read_text(encoding="utf-8")
    assert mine in text and "AGENTLOOM_TEAM_EMAIL=off" not in text and "AGENTLOOM_MCP_TOKEN=als_MCP_SECRET" in text


def test_a_person_types_the_code_and_may_mistype_it(member, server, monkeypatch, capsys):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setattr("sys.stdin", Terminal("11111111\n12345678\n"))
    assert server.main(["--device", "laptop"], member) == 0
    assert "4 attempt(s) left" in capsys.readouterr().out
    assert not server.pending_file(member).exists()


def test_no_input_that_calls_itself_a_terminal_is_not_an_error(member, server, monkeypatch, capsys):
    """On Windows ``NUL`` does, and assistants start commands with it."""
    monkeypatch.setattr("sys.stdin", type("Nul", (io.StringIO,), {"isatty": lambda self: True})(""))
    assert server.main(["--device", "laptop"], root=member) == 0
    assert "--device laptop --code <8 digits>" in capsys.readouterr().out
    assert server.main(["--device", "laptop", "--code", "12345678"], root=member) == 0


def test_an_interrupted_prompt_can_be_finished_later(member, server, monkeypatch, capsys):
    """An editor's assistant may run this in a real terminal, where nobody can answer it."""
    monkeypatch.setattr("sys.stdin", type("Tty", (), {"isatty": lambda self: True})())

    def nobody(prompt):
        raise KeyboardInterrupt
    monkeypatch.setattr("builtins.input", nobody)
    assert server.main(["--device", "laptop"], root=member) == 1
    assert "--device laptop --code" in capsys.readouterr().err
    assert server.main(["--device", "laptop", "--code", "12345678"], root=member) == 0
    assert "als_MCP_SECRET" in (member / ".env").read_text() and not (member / ".env.enroll-pending").exists()


def test_earlier_local_sessions_are_not_silently_out_of_sight(member, server, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", type("Pipe", (), {"isatty": lambda self: False})())
    (member / ".agentloom/local.db").write_bytes(b"")
    for _ in range(2):
        server.main(["--device", "laptop"], root=member)
        assert server.main(["--device", "laptop", "--code", "12345678"], root=member) == 0
    said = capsys.readouterr().out
    assert said.count("earlier ones stay on this computer") == 1, "not again at the renewal"
    assert "agentloom-session resume shows where" in said


def test_list_and_revoke_use_this_computers_token(member, server, capsys):
    assert server.main(["--list"], member) == 1
    assert "not registered yet" in capsys.readouterr().err
    (member / ".env").write_text("AGENTLOOM_MCP_TOKEN=als_MCP_SECRET\n", encoding="utf-8")
    assert server.main(["--list"], member) == 0
    assert "<- this computer" in capsys.readouterr().out
    assert server.main(["--revoke", "old"], member) == 0
    assert server.calls[-1][1:] == ("device/revoke", {"device": "old"}, "als_MCP_SECRET")


def test_a_wrong_member_or_an_open_address_is_refused_before_anything_is_sent(member, server, capsys):
    assert server.main(["--device", "x", "--member", "ben"], member) == 1
    assert "must be the same" in capsys.readouterr().err
    assert server.main(["--device", "x", "--server", "http://team.example.org"], member) == 1
    assert "https://" in capsys.readouterr().err
    assert server.calls == []


def test_the_address_and_the_token_come_from_the_same_place(member, server, monkeypatch):
    (member / ".env").write_text("AGENTLOOM_MCP_URL=https://a.example.org/mcp\nAGENTLOOM_MCP_TOKEN=for-a\n")
    monkeypatch.setenv("AGENTLOOM_MCP_URL", "https://b.example.org/mcp")
    monkeypatch.setenv("AGENTLOOM_MCP_TOKEN", "for-b")
    assert server.main(["--list"], root=member) == 0
    assert (server.calls[-1][0], server.calls[-1][3]) == ("https://b.example.org/mcp", "for-b")
    monkeypatch.delenv("AGENTLOOM_MCP_URL")
    monkeypatch.delenv("AGENTLOOM_MCP_TOKEN")
    assert server.main(["--list"], root=member) == 0
    assert (server.calls[-1][0], server.calls[-1][3]) == ("https://a.example.org/mcp", "for-a")


def test_a_tracked_env_file_never_gets_a_token(member, server, capsys):
    """.gitignore does nothing for a file git has already: the next commit would publish the access."""
    git = lambda *a: subprocess.run(["git", "-C", str(member), "-c", "user.name=t", "-c", "user.email=t@example.com", *a],  # noqa: E731
                                    check=True, capture_output=True)
    git("init", "-q")
    (member / ".env").write_text("AGENTLOOM_AGENT_ID=ana\n")
    git("add", "-f", ".env")
    git("commit", "-qm", "with .env")
    assert server.main(["--device", "laptop"], root=member) == 1
    assert "git rm --cached .env" in capsys.readouterr().err and not server.calls
    git("rm", "-q", "--cached", ".env")
    assert server.main(["--device", "laptop"], root=member) in (0, 1) and server.calls  # asked now


def test_env_is_kept_out_of_git(tmp_path, member, server):
    subprocess.run(["git", "init", "-q", str(member)], check=True)
    server.keep_out_of_git(member)  # init already ignores it
    before = (member / ".gitignore").read_text(encoding="utf-8")
    assert before.splitlines().count(".env") == 1 and ".env.enroll-pending" in before
    (member / ".gitignore").write_text("build", encoding="utf-8")
    server.keep_out_of_git(member)
    assert (member / ".gitignore").read_text(encoding="utf-8") == "build\n.env\n.env.enroll-pending\n"


@pytest.mark.parametrize("status,body,said", [
    (401, {}, "access has ended"),
    (404, {}, "HTTP 404; check the address"),
    (502, "<html>", "HTTP 502; the server is not working right now"),
    (200, {"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "unknown tool 'device/enroll_start'"}}, "ask its owner for a token"),
    (200, {"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": "too many codes"}]}}, "too many codes"),
    (200, "<html>", "no usable answer"),
])
def test_what_the_person_reads_when_the_server_says_no(member, status, body, said):
    module = load(member)

    class Answer(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with pytest.raises(module.Stop, match=re.escape(said)):
            module.call(f"http://127.0.0.1:{httpd.server_port}/mcp", "device/enroll_start", {})
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.parametrize("windows, tries, opened", [(True, 2, 1), (False, 1, 0)])
def test_windows_opens_the_address_once_when_the_authority_is_new_to_it(member, monkeypatch, windows, tries, opened):
    module, asked, started = load(member), [], []

    def urlopen(request, timeout, context):
        assert context.verify_mode is module.ssl.CERT_REQUIRED and context.check_hostname
        assert all(context is not earlier for earlier in asked)  # an earlier one does not know the new authority
        asked.append(context)
        if not started:
            raise module.urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate")
        return io.BytesIO(json.dumps({"result": {"content": [{"text": "{\"enroll_id\": \"e1\"}"}]}}).encode())

    monkeypatch.setattr(module, "WINDOWS", windows)
    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kw: started.append((command, kw["env"])))
    try:
        assert module.call("https://team.example.org/mcp", "device/enroll_start", {}) == {"enroll_id": "e1"} and windows
    except module.Stop as exc:
        assert not windows and "CERTIFICATE_VERIFY_FAILED" in str(exc)
    assert len(asked) == tries and len(started) == opened
    for command, env in started:  # the address is no part of the command, whatever is in it
        assert command[0].endswith("powershell.exe") and env["AGENTLOOM_FETCH"] == "https://team.example.org/mcp"
        assert "team.example.org" not in " ".join(command)
    monkeypatch.setattr(module, "fetch_authority", lambda url: None)  # it did not help: say so, do not go on trying
    started.clear()
    with pytest.raises(module.Stop, match="CERTIFICATE_VERIFY_FAILED"):
        module.call("https://team.example.org/mcp", "device/enroll_start", {})


@pytest.mark.parametrize("system, says", [("darwin", "Install Certificates.command"), ("linux", "ca-certificates")])
def test_a_python_without_any_authority_is_told_apart_from_a_wrong_address(member, monkeypatch, tmp_path, system, says):
    """What Python from python.org is on a Mac until the last step of its installation has been done."""
    module = load(member)

    def urlopen(request, timeout, context):
        raise module.urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate")

    monkeypatch.setattr(module, "WINDOWS", False)
    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(module.sys, "platform", system)
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "none.pem"))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path / "none"))
    with pytest.raises(module.Stop, match=says):
        module.call("https://team.example.org/mcp", "device/enroll_start", {})


def test_the_preflight_names_the_script(member):
    spec = importlib.util.spec_from_file_location("instance_check", member / lifecycle.SETUP_CHECK_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (member / ".env").unlink(missing_ok=True)
    rows = module.check_env(member, load_manifest(member), {})
    assert rows[0][0] == "FAIL" and "enroll_device.py --device" in rows[-1][2]
