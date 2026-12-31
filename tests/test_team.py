"""A team of instances, partner side: init --team-of, kg join, kg sync / search, doctor.

The end-to-end tests run agentloom-runtime's own team service (``service.team_tools``) over HTTP
on a local SQLite store, and drive it with ``agentloom kg`` from real Git clones.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path

import pytest

from agentloom import cli, lifecycle, team
from agentloom.instance import ManifestError, load_manifest, validate_manifest

runtime = pytest.importorskip("agentloom_runtime")
try:
    from agentloom_runtime.kg import team as runtime_team
except ImportError:  # pragma: no cover - runtime older than 0.8
    runtime_team = None
needs_team_runtime = pytest.mark.skipif(runtime_team is None, reason="needs agentloom-runtime 0.8 (kg.team)")

OWNER = "owner-lab"
AUD = "team-test"


def _manifest(**extra):
    return {"schema_version": 1, "instance": {"id": "alice", "name": "Alice"}, **extra}


# --- the template -----------------------------------------------------------------------------------


def test_an_instance_outside_a_team_renders_as_before():
    boot = lifecycle._template("AGENT_BOOTSTRAP.md", _manifest())
    env = lifecycle._template("env.example", _manifest())
    for text in (boot, env):
        assert "agentloom:team" not in text and "{owner}" not in text and "AGENTLOOM_MCP" not in text
    assert "to the graph.\n\n## Step 3" in boot
    assert env.endswith("# OPENAI_API_KEY=...\n")


def test_a_partner_gets_the_team_section_and_env_keys():
    m = _manifest(team={"owner": OWNER, "service_url": "https://lab.example.org/mcp"})
    boot = lifecycle._template("AGENT_BOOTSTRAP.md", m)
    env = lifecycle._template("env.example", m)
    assert "## Team knowledge" in boot and f"the team of `{OWNER}`" in boot
    assert 'agentloom kg search "<question>"' in boot and "agentloom kg sync" in boot
    assert "--force` is the person's decision" in boot
    assert "agentloom:team" not in boot and "{owner}" not in boot
    assert "AGENTLOOM_MCP_TOKEN=\n" in env and "# AGENTLOOM_MCP_URL=https://lab.example.org/mcp" in env
    assert "agentloom:team" not in env


def test_the_manifest_team_block_is_validated():
    validate_manifest(_manifest(team={"owner": OWNER}))
    validate_manifest(_manifest(team={"owner": OWNER, "service_url": "http://127.0.0.1:8765/mcp"}))
    for bad in ({"owner": "Not An Id"}, {"service_url": "https://x"}, {"owner": OWNER, "service_url": "ftp://x"},
                {"owner": OWNER, "token": "als_x"}):
        with pytest.raises(ManifestError):
            validate_manifest(_manifest(team=bad))


# --- init --team-of and kg join ----------------------------------------------------------------------


def test_init_team_of_makes_a_partner(tmp_path):
    root = tmp_path / "alice"
    report = lifecycle.init(root, name="alice", layer0="none", verify=False, team_of=OWNER,
                            service_url="https://lab.example.org/mcp")
    manifest = load_manifest(root)
    assert manifest["team"] == {"owner": OWNER, "service_url": "https://lab.example.org/mcp"}
    env = team.read_env_file(root)
    assert env[team.TOKEN_ENV] == "" and env[team.URL_ENV] == "https://lab.example.org/mcp"
    assert "## Team knowledge" in (root / lifecycle.BOOTSTRAP_PATH).read_text(encoding="utf-8")
    if (root / "AGENTS.md").exists():
        assert "## Team knowledge" in (root / "AGENTS.md").read_text(encoding="utf-8")
    assert any("partner in the team of owner-lab" in line for line in report.team)
    assert not lifecycle.upgrade(root, check=True).stale


def test_init_refuses_a_bad_team_before_writing(tmp_path):
    with pytest.raises(SystemExit):
        lifecycle.init(tmp_path / "a", layer0="none", verify=False, service_url="https://x.org/mcp")
    with pytest.raises(SystemExit):
        lifecycle.init(tmp_path / "b", layer0="none", verify=False, team_of="Bad Owner")
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


def test_join_turns_an_existing_instance_into_a_partner(tmp_path):
    root = tmp_path / "alice"
    lifecycle.init(root, name="alice", layer0="none", verify=False)
    report, added = lifecycle.join_team(root, OWNER, "https://lab.example.org/mcp")
    actions = {a.path: a.action for a in report.actions}
    assert actions[lifecycle.BOOTSTRAP_PATH] == "updated" and actions[".env.example"] == "updated"
    assert added == [team.URL_ENV, team.TOKEN_ENV]
    assert "## Team knowledge" in (root / lifecycle.BOOTSTRAP_PATH).read_text(encoding="utf-8")
    assert not lifecycle.upgrade(root, check=True).stale
    _, added_again = lifecycle.join_team(root, OWNER, "https://lab.example.org/mcp")
    assert added_again == []


def test_join_keeps_the_environment_of_one_computer_out_of_git(tmp_path, capsys):
    """Instances made before 3.12 did not ignore it; a copy of it on another computer does not start."""
    root = tmp_path / "solo"
    lifecycle.init(root, layer0="none", verify=False)
    ignore = root / ".gitignore"
    ignore.write_text(".env\nmine", encoding="utf-8")
    (root / ".venv" / "bin").mkdir(parents=True)
    (root / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    join = ("kg", "join", "--root", str(root), "--owner", "lab-owner", "--service-url", "https://lab.example.test/mcp")
    assert "git rm" not in _run(capsys, *join)[1]
    assert ignore.read_text(encoding="utf-8").splitlines()[:3] == [".env", "mine", ".venv/"]
    subprocess.run(["git", "-C", str(root), "add", "-f", ".venv"], check=True)
    assert "git rm -r -q --cached .venv" in _run(capsys, *join)[1]


def test_join_keeps_an_edited_bootstrap(tmp_path):
    root = tmp_path / "alice"
    lifecycle.init(root, name="alice", layer0="none", verify=False)
    boot = root / lifecycle.BOOTSTRAP_PATH
    boot.write_text(boot.read_text(encoding="utf-8") + "\nOur own rule.\n", encoding="utf-8")
    report, _ = lifecycle.join_team(root, OWNER)
    assert [a.path for a in report.conflicts] == [lifecycle.BOOTSTRAP_PATH]
    assert "Our own rule." in boot.read_text(encoding="utf-8")
    assert "## Team knowledge" in (root / f"{lifecycle.BOOTSTRAP_PATH}.agentloom-new").read_text(encoding="utf-8")


# --- configuration ----------------------------------------------------------------------------------


def test_the_token_comes_from_env_and_never_shows(tmp_path):
    (tmp_path / ".env").write_text("AGENTLOOM_MCP_TOKEN='als_secret_123'\n", encoding="utf-8")
    config = team.TeamConfig.load(tmp_path, _manifest(team={"owner": OWNER, "service_url": "http://127.0.0.1:9/mcp"}),
                                  environ={})
    assert config.has_token()
    with pytest.raises(team.TeamError) as exc:
        team.call(config.client(timeout_s=2), "kg/sync_status", {})
    assert exc.value.code == "unavailable" and "als_secret_123" not in exc.value.message
    empty = team.TeamConfig.load(tmp_path, _manifest(team={"owner": OWNER}), environ={team.TOKEN_ENV: ""})
    with pytest.raises(team.TeamError) as exc:
        empty.client()
    assert exc.value.code == "no_url"
    with pytest.raises(team.TeamError) as exc:
        team.require(tmp_path, _manifest())
    assert exc.value.code == "not_in_team"


def test_the_shell_overrides_dotenv(tmp_path):
    (tmp_path / ".env").write_text("AGENTLOOM_MCP_URL=http://a/mcp\n", encoding="utf-8")
    config = team.TeamConfig.load(tmp_path, _manifest(team={"owner": OWNER, "service_url": "http://m/mcp"}),
                                  environ={team.URL_ENV: "http://shell/mcp"})
    assert config.url == "http://shell/mcp"
    assert team.TeamConfig.load(tmp_path, _manifest(team={"owner": OWNER}), environ={}).url == "http://a/mcp"


# --- end to end: the runtime's team service over HTTP ------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def _vec(texts, model=None):
    return [[1.0, float(len(t) % 5), 0.5] for t in texts]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The owner's service on a local port, a bare remote, and a partner clone with one skill."""
    from agentloom_runtime import config as rt_config
    from agentloom_runtime.db import connect
    from agentloom_runtime.db.migrate import apply_migrations
    from agentloom_runtime.service import MemoryTokenStore, ServicePolicy, ToolService
    from agentloom_runtime.service.mcp_http import serve
    from agentloom_runtime.service.team_tools import team_tools

    for name, value in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@example.org"),
                        ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@example.org")):
        monkeypatch.setenv(name, value)
    for name in (team.TOKEN_ENV, team.URL_ENV, "DATABASE_URL", "AGENTLOOM_DATABASE_URL", "AGENTLOOM_INSTANCE_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AGENTLOOM_ENV_FILE", os.devnull)
    monkeypatch.setattr(rt_config, "_loaded", set())
    monkeypatch.setenv("AGENTLOOM_DB_DRIVER", "sqlite")
    monkeypatch.setenv("AGENTLOOM_DB_PATH", str(tmp_path / "owner.db"))
    conn = connect()
    apply_migrations("team", conn=conn)
    conn.close()

    store = MemoryTokenStore()
    settings = runtime_team.TeamSettings(owner_instance=OWNER, embedding_model="test-model")
    tools = team_tools(settings, connect=connect, token_store=store, audience=AUD, embed_texts=_vec,
                       embed_query=lambda q: [1.0, 1.0, 0.5])
    server = serve(ToolService(tools, ServicePolicy(mode="enforce", audience=AUD), store), "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
    token = store.issue("alice", "worker", AUD, scopes={"kg:sync", "kg:read"})[0]

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    root = tmp_path / "alice"
    lifecycle.init(root, name="alice", layer0="none", verify=False, team_of=OWNER, service_url=url)
    (root / ".env").write_text(f"{team.TOKEN_ENV}={token}\n", encoding="utf-8")
    _add_skill(root, "tides", "How tides are read at the coastal stations, and what the gauges record.")
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    _git(root, "remote", "add", "origin", str(remote))
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    _git(root, "push", "-q", "-u", "origin", "main")
    yield {"root": root, "remote": remote, "token": token, "url": url, "store": store, "tmp": tmp_path}
    server.shutdown()


def _add_skill(root: Path, name: str, body: str) -> None:
    (root / "agents" / "skills" / "domain" / f"{name}.md").write_text(f"# {name}\n\n{body}\n", encoding="utf-8")
    graph = root / "agents" / "knowledge-graphs" / "domain-skills-graph.json"
    data = json.loads(graph.read_text(encoding="utf-8"))
    data["skills"].append({"id": f"skill:domain:{name}", "name": name.title(), "category": "domain",
                           "path": f"agents/skills/domain/{name}.md", "description": body})
    graph.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _commit_push(root: Path, message: str) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", message)
    _git(root, "push", "-q")


def _run(capsys, *argv: str) -> tuple[int, str]:
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out + out.err


@needs_team_runtime
def test_a_partner_syncs_and_searches_with_only_a_token(world, capsys):
    root = str(world["root"])
    code, out = _run(capsys, "kg", "sync", "--root", root)
    assert code == 0, out
    assert "insert 1, update 0, unchanged 0, delete 0" in out
    code, out = _run(capsys, "kg", "sync", "--root", root)
    assert code == 0 and "insert 0, update 0, unchanged 1, delete 0" in out
    code, out = _run(capsys, "kg", "search", "coastal tides", "--root", root)
    assert code == 0 and "[alice] Tides" in out and "partner view" in out
    assert world["token"] not in out


@needs_team_runtime
def test_framework_files_and_root_nodes_are_not_synced(world, capsys):
    chunks = team.collect_chunks(world["root"])
    assert [c["node_id"] for c in chunks] == ["skill:domain:tides"]  # no general builder skills, no roots


@needs_team_runtime
def test_uncommitted_and_unpushed_work_is_refused(world, capsys):
    root = world["root"]
    _add_skill(root, "salinity", "Salinity is logged hourly at each station and checked against the lab samples.")
    code, out = _run(capsys, "kg", "sync", "--root", str(root))
    assert code == 3 and "refused (dirty)" in out
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "salinity")
    code, out = _run(capsys, "kg", "sync", "--root", str(root))
    assert code == 3 and "refused (unpushed)" in out
    _git(root, "push", "-q")
    assert _run(capsys, "kg", "sync", "--root", str(root))[0] == 0


@needs_team_runtime
def test_a_clone_behind_the_last_sync_cannot_erase_newer_knowledge(world, capsys):
    root = world["root"]
    laptop = world["tmp"] / "laptop"
    subprocess.run(["git", "clone", "-q", str(world["remote"]), str(laptop)], check=True)
    (laptop / ".env").write_text((root / ".env").read_text(encoding="utf-8"), encoding="utf-8")
    assert _run(capsys, "kg", "sync", "--root", str(root))[0] == 0

    # the desktop adds knowledge and syncs; the laptop has not pulled
    _add_skill(root, "salinity", "Salinity is logged hourly at each station and checked against the lab samples.")
    _commit_push(root, "salinity")
    assert _run(capsys, "kg", "sync", "--root", str(root))[0] == 0

    code, out = _run(capsys, "kg", "sync", "--root", str(laptop))
    assert code == 3 and "refused (stale)" in out and "does not have" in out
    _git(laptop, "fetch", "-q")
    code, out = _run(capsys, "kg", "sync", "--root", str(laptop))
    assert code == 3 and "refused (stale)" in out and "does not contain" in out
    _git(laptop, "merge", "-q", "--ff-only", "origin/main")
    code, out = _run(capsys, "kg", "sync", "--root", str(laptop))
    assert code == 0 and "unchanged 2" in out


@needs_team_runtime
def test_the_service_still_refuses_a_stale_sync_without_the_client_checks(world, capsys):
    root = world["root"]
    assert _run(capsys, "kg", "sync", "--root", str(root))[0] == 0
    config = team.require(root, load_manifest(root))
    reply = team.call(config.client(), "kg/sync", {"chunks": team.collect_chunks(root), "commit_sha": "f" * 40,
                                                   "expected_last_commit": "e" * 40})
    assert reply["success"] is False and reply["code"] == "stale"


@needs_team_runtime
def test_force_skips_the_checks_and_is_recorded(world, capsys):
    root = world["root"]
    _add_skill(root, "salinity", "Salinity is logged hourly at each station and checked against the lab samples.")
    code, out = _run(capsys, "kg", "sync", "--root", str(root), "--force")
    assert code == 0 and "(forced)" in out and "insert 2" in out


@needs_team_runtime
def test_a_dry_run_writes_nothing(world, capsys):
    root = str(world["root"])
    code, out = _run(capsys, "kg", "sync", "--root", root, "--dry-run")
    assert code == 0 and "would write insert 1" in out
    assert "never synced" in json.dumps(team.doctor_checks(world["root"], load_manifest(world["root"])))


@needs_team_runtime
def test_doctor_reports_the_team_without_the_token(world, capsys):
    root = world["root"]
    manifest = load_manifest(root)
    checks = dict((name, (state, detail)) for name, state, detail in team.doctor_checks(root, manifest))
    assert checks["team service"][0] == "ok" and "as alice" in checks["team service"][1]
    assert checks["team sync"] == ("warn", "never synced: commit, push, `agentloom kg sync`")
    assert _run(capsys, "kg", "sync", "--root", str(root))[0] == 0
    assert team.doctor_checks(root, manifest)[1][1] == "ok"
    _add_skill(root, "salinity", "Salinity is logged hourly at each station and checked against the lab samples.")
    _commit_push(root, "salinity")
    sync_rows = [c for c in team.doctor_checks(root, manifest) if c[0] == "team sync"]
    assert sync_rows[0][1] == "warn" and "changed since the last sync" in sync_rows[0][2]
    (root / ".env").write_text(f"{team.TOKEN_ENV}=als_wrong_token_value\n", encoding="utf-8")
    service = team.doctor_checks(root, manifest)[0]
    assert service[1] == "fail" and "als_wrong_token_value" not in service[2] and world["token"] not in service[2]
    code, out = _run(capsys, "doctor", "--root", str(root))
    assert world["token"] not in out and "als_wrong_token_value" not in out and "team service" in out


@needs_team_runtime
def test_a_token_without_the_sync_scope_is_named(world, capsys):
    root = world["root"]
    reader = world["store"].issue("alice", "worker", AUD, scopes={"kg:read"})[0]
    (root / ".env").write_text(f"{team.TOKEN_ENV}={reader}\n", encoding="utf-8")
    service = team.doctor_checks(root, load_manifest(root))[0]
    assert service[1] == "fail" and "kg:sync" in service[2] and reader not in service[2]
    code, out = _run(capsys, "kg", "search", "coastal tides", "--root", str(root))
    assert code == 0


@needs_team_runtime
def test_a_new_instance_with_nothing_of_its_own_is_not_a_failure(world, capsys):
    root = world["root"]
    graph = root / "agents" / "knowledge-graphs" / "domain-skills-graph.json"
    data = json.loads(graph.read_text(encoding="utf-8"))
    graph.write_text(json.dumps({**data, "skills": [s for s in data["skills"] if s["id"].endswith(":root")]}), encoding="utf-8")
    _commit_push(root, "nothing left")
    code, out = _run(capsys, "kg", "sync", "--root", str(root))
    assert code == 0 and "nothing to publish" in out and "refused" not in out
    sync_rows = [c for c in team.doctor_checks(root, load_manifest(root)) if c[0] == "team sync"]
    assert sync_rows == [("team sync", "info", "nothing of its own to publish yet")]


@pytest.fixture
def colleague(world):
    """The same store behind a service with per-item sharing; Bob shares a page in two parts with Alice."""
    from agentloom_runtime.db import connect
    from agentloom_runtime.kg.spaces import Spaces
    from agentloom_runtime.service import ServicePolicy, ToolService
    from agentloom_runtime.service.mcp_http import serve
    from agentloom_runtime.service.team_tools import team_tools

    settings = runtime_team.TeamSettings(owner_instance="acme", embedding_model=runtime_team.KEYWORDS)
    spaces = Spaces(connect, team=lambda: ("acme", "alice", "bob"))
    item = {"source_file": "g.json", "node_id": "knowledge:domain:handbook", "node_type": "concept", "topic": "Repair handbook"}
    conn = connect()
    runtime_team.sync_instance(conn, "bob", [
        {**item, "chunk_id": "h", "content": "Concept: Repair handbook\n\nStep by step.\n\n"},
        {**item, "chunk_id": "h#0001", "content": "Concept: Repair handbook\n\nThe spare key hangs behind the blue cabinet."},
    ], settings=settings, commit_sha="b" * 40)
    conn.close()
    spaces.assign("bob", ["knowledge:domain:handbook"], "person:alice", confirm=True)
    tools = team_tools(settings, connect=connect, token_store=world["store"], audience=AUD, spaces=spaces)
    server = serve(ToolService(tools, ServicePolicy(mode="enforce", audience=AUD), world["store"]), "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (world["root"] / ".env").write_text(f"{team.TOKEN_ENV}={world['token']}\n"
                                        f"{team.URL_ENV}=http://127.0.0.1:{server.server_address[1]}\n", encoding="utf-8")
    yield world
    server.shutdown()


@needs_team_runtime
def test_what_a_colleague_shares_is_found_and_read_whole(colleague, capsys):
    root = str(colleague["root"])
    code, out = _run(capsys, "kg", "search", "where is the spare key", "--root", root)
    assert code == 0 and "[bob] Repair handbook" in out and "blue cabinet" in out
    command = "kg read knowledge:domain:handbook --from bob"
    assert f"agentloom {command}" in out
    code, out = _run(capsys, *command.split(), "--root", root)
    assert code == 0 and out.startswith("[bob] Repair handbook  knowledge:domain:handbook  (person:alice)\n\n")
    assert out.endswith("Step by step.\n\nThe spare key hangs behind the blue cabinet.\n")
    assert json.loads(_run(capsys, *command.split(), "--json", "--root", root)[1])["text"].startswith("Step")
    code, out = _run(capsys, "kg", "read", "knowledge:domain:salaries", "--root", root)
    assert code == 2 and "not_found" in out
    code, out = _run(capsys, *command.split(), "--kind", "plan_doc", "--root", root)
    assert code == 2 and "not_found" in out, "the kind is part of the question"


@needs_team_runtime
def test_a_credential_is_refused_before_anything_is_sent(world, monkeypatch, capsys):
    root, calls, real = world["root"], [], team.call
    page = next((root / "agents" / "skills").rglob("*tides*.md"))
    page.write_text(page.read_text(encoding="utf-8") + "\nKey: glpat-" + "Ab3" * 9 + "\n", encoding="utf-8")
    _commit_push(root, "a key by mistake")
    monkeypatch.setattr(team, "call", lambda client, tool, arguments: calls.append(tool) or real(client, tool, arguments))
    code, out = _run(capsys, "kg", "sync", "--root", str(root))
    assert code == 2 and "refused (credential)" in out and "GitLab token" in out and "Ab3Ab3" not in out
    assert calls == ["kg/sync_status"], "the text did not leave the machine"


def test_an_item_of_which_the_store_has_only_the_beginning_says_so(tmp_path, monkeypatch, capsys):
    reply = {"instance_id": "bob", "item_id": "k", "topic": "K", "text": "The first half", "audience": ["company"]}
    lifecycle.init(tmp_path / "x", layer0="none", verify=False)
    for cut in (True, False, None):  # None: a service that does not say
        monkeypatch.setattr(team, "read", lambda *a, **k: {**reply, **({} if cut is None else {"truncated": cut})})
        assert ("only the beginning" in _run(capsys, "kg", "read", "k", "--root", str(tmp_path / "x"))[1]) is bool(cut)


def test_the_rest_of_a_plan_document_is_asked_for_as_one(tmp_path, monkeypatch, capsys):
    hit = {"instance_id": "bob", "node_id": "docs/plan/todo/summer hours.md", "kind": "plan_doc", "excerpt": "...", "whole": False}
    monkeypatch.setattr(team, "search", lambda *a, **k: {"results": [hit, {**hit, "whole": True}, {"instance_id": "bob"}]})
    lifecycle.init(tmp_path / "x", layer0="none", verify=False)
    out = _run(capsys, "kg", "search", "hours", "--root", str(tmp_path / "x"))[1]
    assert out.count("All of it:") == 1
    assert "agentloom kg read 'docs/plan/todo/summer hours.md' --from bob --kind plan_doc" in out


@needs_team_runtime
def test_a_server_that_cannot_send_whole_items_is_named(world, capsys):
    code, out = _run(capsys, "kg", "read", "skill:domain:tides", "--root", str(world["root"]))
    assert code == 2 and "agentloom-runtime 0.13 or later, and sharing labels" in out and world["token"] not in out


def test_an_instance_outside_a_team_has_no_team_checks(tmp_path):
    root = tmp_path / "solo"
    lifecycle.init(root, layer0="none", verify=False)
    assert team.doctor_checks(root, load_manifest(root)) == []


# --- the service URL (issue #57) ----------------------------------------------------------------------


class _McpService:
    """A service that, like agentloom-runtime's, answers only ``POST /mcp`` and wants one token."""

    def __init__(self, token="good", status=None):
        import json as _json
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.paths: list[str] = []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_POST(self):  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                service.paths.append(self.path)
                if self.path != "/mcp":
                    code, body = 404, b"not found"
                elif status:
                    code, body = status, b"down"
                elif self.headers.get("Authorization") != f"Bearer {token}":
                    code, body = 401, b"unauthorized"
                else:
                    code = 200
                    text = _json.dumps({"success": True, "instance_id": "alice", "state": {}, "results": []})
                    body = _json.dumps({"jsonrpc": "2.0", "id": 1, "error": None,
                                        "result": {"content": [{"type": "text", "text": text}]}}).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def mcp_service():
    made = []

    def make(**kw):
        made.append(_McpService(**kw))
        return made[-1]

    yield make
    for service in made:
        service.close()


def _team_root(tmp_path, url, token="good"):
    root = tmp_path / "partner"
    root.mkdir()
    (root / ".env").write_text(f"{team.URL_ENV}={url}\n{team.TOKEN_ENV}={token}\n", encoding="utf-8")
    return root, _manifest(team={"owner": OWNER})


@pytest.mark.parametrize("given,expected", [
    ("https://team.example.org", "https://team.example.org/mcp"),
    ("https://team.example.org/", "https://team.example.org/mcp"),
    ("  http://127.0.0.1:8765  ", "http://127.0.0.1:8765/mcp"),
    ("https://team.example.org:8443", "https://team.example.org:8443/mcp"),
    ("https://team.example.org?x=1", "https://team.example.org/mcp?x=1"),
    ("https://team.example.org/mcp", "https://team.example.org/mcp"),
    ("https://team.example.org/api/v1/mcp", "https://team.example.org/api/v1/mcp"),
    ("https://team.example.org/other", "https://team.example.org/other"),
])
def test_endpoint_url_completes_only_an_empty_path(given, expected):
    assert team.endpoint_url(given) == expected


def test_a_base_url_without_mcp_reaches_the_service(tmp_path, mcp_service):
    """#57: `.env` often holds the base URL; the service answers only POST /mcp."""
    service = mcp_service()
    root, manifest = _team_root(tmp_path, service.base)
    checks = team.doctor_checks(root, manifest, environ={})
    assert checks[0][:2] == ("team service", "ok"), checks[0]
    assert service.paths and set(service.paths) == {"/mcp"}


def test_a_wrong_path_says_what_was_tried_and_does_not_blame_the_token(tmp_path, mcp_service):
    service = mcp_service()
    root, manifest = _team_root(tmp_path, f"{service.base}/wrong")
    name, state, detail = team.doctor_checks(root, manifest, environ={})[0]
    assert (name, state) == ("team service", "fail")
    assert f"no MCP endpoint at {service.base}/wrong" in detail
    assert f"usually answers at {service.base}/mcp" in detail
    assert "HTTP 404" in detail and team.TOKEN_ENV not in detail
    with pytest.raises(team.TeamError) as exc:  # `kg sync` / `kg search` fail with the same words
        team.search(root, manifest, "tides", environ={})
    assert exc.value.status == 404 and "no MCP endpoint" in exc.value.message


def test_a_wrong_token_still_names_the_token(tmp_path, mcp_service):
    service = mcp_service(token="good")
    root, manifest = _team_root(tmp_path, f"{service.base}/mcp", token="als_wrong_token_value")
    detail = team.doctor_checks(root, manifest, environ={})[0][2]
    assert "HTTP 401" in detail and team.TOKEN_ENV in detail and f"register it again: {team.PYTHON} scripts/enroll_device.py" in detail
    assert "no MCP endpoint" not in detail and "als_wrong_token_value" not in detail
    with pytest.raises(team.TeamError, match="wrong, stopped or over"):  # the other commands say the same
        team.search(root, manifest, "tides", environ={})


def test_a_server_error_blames_neither_the_token_nor_the_path(tmp_path, mcp_service):
    service = mcp_service(status=502)
    root, manifest = _team_root(tmp_path, service.base)
    detail = team.doctor_checks(root, manifest, environ={})[0][2]
    assert "HTTP 502" in detail and team.TOKEN_ENV not in detail and "no MCP endpoint" not in detail


def test_the_hint_for_a_url_that_already_ends_in_mcp_asks_for_host_and_port():
    hint = team.no_endpoint_hint("https://team.example.org/mcp")
    assert "check the host and port" in hint and "usually answers" not in hint


def test_join_warns_when_dotenv_overrides_the_service_url(tmp_path, capsys):
    root = tmp_path / "alice"
    lifecycle.init(root, name="alice", layer0="none", verify=False)
    (root / ".env").write_text(f"{team.URL_ENV}=https://old.example.org/mcp\n", encoding="utf-8")
    code, out = _run(capsys, "kg", "join", "--owner", OWNER, "--service-url", "https://lab.example.org/mcp",
                     "--root", str(root))
    assert code == 0
    assert "warning" in out and "https://old.example.org/mcp" in out and "overrides --service-url" in out


def test_join_does_not_warn_when_dotenv_agrees_up_to_the_mcp_suffix(tmp_path, capsys):
    root = tmp_path / "alice"
    lifecycle.init(root, name="alice", layer0="none", verify=False)
    (root / ".env").write_text(f"{team.URL_ENV}=https://lab.example.org\n", encoding="utf-8")
    code, out = _run(capsys, "kg", "join", "--owner", OWNER, "--service-url", "https://lab.example.org/mcp",
                     "--root", str(root))
    assert code == 0 and "warning" not in out
    assert team.env_url_conflict(root, None) is None
