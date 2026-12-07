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


def test_an_instance_outside_a_team_has_no_team_checks(tmp_path):
    root = tmp_path / "solo"
    lifecycle.init(root, layer0="none", verify=False)
    assert team.doctor_checks(root, load_manifest(root)) == []
