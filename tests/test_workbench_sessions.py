"""Workbench W3: the Sessions and Transcripts panels, on every store the runtime supports.

- no runtime, no store, no configuration: the panels say so and create nothing;
- the local SQLite store that `agentloom init` sets up (sessions yes, archive no);
- a session service (the runtime's own, in a separate process, over that SQLite store).

MySQL is not started here; it was checked against a disposable server by hand
(see the pull request).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentloom import lifecycle
from agentloom.workbench import app as wb
from agentloom.workbench import sessions as wbs

runtime = pytest.importorskip("agentloom_runtime")
HDR = {wb.API_HEADER: "1"}
AGENT = "hello-agent"


def _strip_env() -> None:
    for key in list(os.environ):
        if key.startswith("AGENTLOOM_") or key in ("DATABASE_URL",):
            del os.environ[key]


class Env:
    """Writes go to os.environ. Its repr shows nothing, so a failing test never prints
    the environment (API keys) into a log."""

    def __setitem__(self, key: str, value: str) -> None:
        os.environ[key] = value

    def pop(self, key: str) -> None:
        os.environ.pop(key, None)

    def update(self, values: dict[str, str]) -> None:
        os.environ.update(values)

    def __repr__(self) -> str:
        return "<process environment>"


@pytest.fixture
def env(tmp_path):
    """The runtime reads (and load_env writes) process environment; restore it after each test."""
    from agentloom_runtime import config

    saved, loaded = dict(os.environ), set(config._loaded)
    _strip_env()
    os.environ["AGENTLOOM_SWITCH_FILE"] = str(tmp_path / "no-switch.json")
    os.environ["AGENTLOOM_ROUTING_REGISTRY"] = str(tmp_path / "no-routing.toml")
    config._loaded.clear()
    yield Env()
    os.environ.clear()
    os.environ.update(saved)
    config._loaded.clear()
    config._loaded.update(loaded)


@pytest.fixture(scope="module")
def sqlite_instance(tmp_path_factory):
    saved = dict(os.environ)
    _strip_env()
    try:
        root = tmp_path_factory.mktemp("wb3") / AGENT
        report = lifecycle.init(root, name="Hello Agent", layer0="local", verify=False)
        assert (root / ".agentloom" / "local.db").is_file(), report.layer0
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return root


def client(root: Path) -> TestClient:
    return TestClient(wb.create_app(root, port=8760), base_url="http://127.0.0.1:8760")


def _db_digest(root: Path) -> str:
    conn = sqlite3.connect(str(root / ".agentloom" / "local.db"))
    try:
        return hashlib.sha256("\n".join(conn.iterdump()).encode("utf-8")).hexdigest()
    finally:
        conn.close()


# --- nothing to read ----------------------------------------------------------------------

def test_without_the_runtime(tmp_path, env, monkeypatch):
    monkeypatch.setitem(sys.modules, "agentloom_runtime.session.backend", None)
    d = client(tmp_path).get("/api/sessions", headers=HDR).json()
    assert d == {"available": False, "reason": d["reason"], "kind": "runtime_missing"}
    assert "pip install" in d["reason"]


def test_a_missing_sqlite_store_is_reported_not_created(tmp_path, env):
    root = tmp_path / "none"
    lifecycle.init(root, name="None", layer0="none", verify=False)
    (root / ".env").write_text("AGENTLOOM_AGENT_ID=none\nAGENTLOOM_DB_DRIVER=sqlite\n", encoding="utf-8")
    c = client(root)
    d = c.get("/api/sessions", headers=HDR).json()
    assert d["available"] is False and d["kind"] == "no_store" and "local.db" in d["reason"]
    for path in ("/api/transcripts", "/api/sessions/x", "/api/archive/search?q=a"):
        r = c.get(path, headers=HDR)
        assert r.status_code == 409 and r.json()["unavailable"] == "no_store", path
    assert not (root / ".agentloom" / "local.db").exists()


def test_no_configuration_at_all(tmp_path, env):
    env["AGENTLOOM_ENV_FILE"] = str(tmp_path / "no-such.env")
    d = client(tmp_path).get("/api/sessions", headers=HDR).json()
    assert d["available"] is False and d["kind"] == "no_store"


# --- the local SQLite store ------------------------------------------------------------------

def test_sessions_on_the_local_store(sqlite_instance, env):
    c = client(sqlite_instance)
    d = c.get("/api/sessions", headers=HDR).json()
    assert d["available"] is True
    assert d["store"]["mode"] == "sqlite" and d["store"]["archive"] is False
    assert d["identity"]["agent_id"] == AGENT and d["identity"]["lane"] == "default"
    assert d["resume"] and "resume" in d["resume"]["text"].lower()
    assert len(d["sessions"]) == 1 and d["tree"][0]["session_id"] == d["sessions"][0]["session_id"]
    sid = d["sessions"][0]["session_id"]
    s = c.get(f"/api/sessions/{sid}", headers=HDR).json()
    assert s["session"]["session_id"] == sid
    assert s["checkpoints"] and s["checkpoints"][0]["next_action"].startswith("Fill the domain graphs")
    assert s["commands"]["park"] == f"agentloom-session park --session {sid}"
    assert set(s["lineage"]) == {"session", "ancestors", "children"}


def test_the_archive_needs_mysql_or_a_service(sqlite_instance, env):
    c = client(sqlite_instance)
    for path in ("/api/transcripts", "/api/transcripts/abc", "/api/archive/search?q=graph"):
        r = c.get(path, headers=HDR)
        assert r.status_code == 409 and r.json()["archive_unavailable"] is True, path
        assert "MySQL" in r.json()["error"]


def test_reading_writes_nothing_to_the_store(sqlite_instance, env):
    before = _db_digest(sqlite_instance)
    c = client(sqlite_instance)
    d = c.get("/api/sessions", headers=HDR).json()
    c.get(f"/api/sessions/{d['sessions'][0]['session_id']}", headers=HDR)
    c.get("/api/transcripts", headers=HDR)
    assert _db_digest(sqlite_instance) == before  # resume ran with peek: no host heartbeat


def test_other_agents_sessions_are_not_shown(sqlite_instance, env):
    c = client(sqlite_instance)
    d = c.get("/api/sessions", headers=HDR).json()
    from agentloom_runtime.session import store

    other, _ = store.open_session("someone-else", "op", d["identity"]["workspace_key"], title="not ours")
    try:
        again = c.get("/api/sessions", headers=HDR).json()
        assert other.session_id not in {s["session_id"] for s in again["sessions"]}
        assert other.session_id not in str(again["tree"])
        assert c.get(f"/api/sessions/{other.session_id}", headers=HDR).status_code == 404
    finally:
        store.close_session(other.session_id)


def test_the_instance_env_is_used_wherever_the_workbench_starts(sqlite_instance, env, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # not the instance: identity and store still come from it
    d = client(sqlite_instance).get("/api/sessions", headers=HDR).json()
    assert d["available"] is True and d["identity"]["agent_id"] == AGENT


def test_session_routes_follow_the_api_rules(sqlite_instance, env):
    c = client(sqlite_instance)
    assert c.get("/api/sessions").status_code == 403
    assert c.post("/api/sessions", headers=HDR).status_code == 405
    assert c.get("/api/sessions", headers={**HDR, "Host": "evil.example:8760"}).status_code == 400


def test_tree_keeps_only_this_agent():
    tree = [{"session_id": "a", "agent_id": "me", "children": [
                {"session_id": "b", "agent_id": "other", "children": [
                    {"session_id": "c", "agent_id": "me", "children": []}]}]},
            {"session_id": "d", "agent_id": "other", "children": []}]
    kept = wbs._only_agent(tree, "me")
    assert [n["session_id"] for n in kept] == ["a"]
    assert [n["session_id"] for n in kept[0]["children"]] == ["c"]


# --- a session service ----------------------------------------------------------------------

SERVICE = """
import json, sys
from agentloom_runtime.session.service import SessionService, serve
from agentloom_runtime.session.tokens import MemoryAuditSink, MemoryTokenStore
tokens = MemoryTokenStore()
token, _ = tokens.issue(sys.argv[1])
server = serve(SessionService(tokens, MemoryAuditSink()), "127.0.0.1", 0)
print(json.dumps({"url": f"http://127.0.0.1:{server.server_address[1]}", "token": token}), flush=True)
server.serve_forever()
"""


@pytest.fixture
def service(sqlite_instance):
    """The runtime's session service in its own process (its own environment, as on a
    separate machine), serving the instance's SQLite store."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("AGENTLOOM_") and k != "DATABASE_URL"}
    clean.update(AGENTLOOM_REPO_ROOT=str(sqlite_instance), AGENTLOOM_DB_DRIVER="sqlite",
                 AGENTLOOM_ENV_FILE=str(sqlite_instance / ".env"))
    proc = subprocess.Popen([sys.executable, "-c", SERVICE, AGENT], env=clean, cwd=str(sqlite_instance),
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        info = json.loads(proc.stdout.readline())
        yield info["url"], info["token"]
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_sessions_through_a_session_service(sqlite_instance, service, env):
    url, token = service
    # This side has only the service configured: no database settings of its own.
    env["AGENTLOOM_ENV_FILE"] = str(sqlite_instance / "no-such.env")
    env.update({"AGENTLOOM_SESSION_URL": url, "AGENTLOOM_SESSION_TOKEN": token, "AGENTLOOM_AGENT_ID": AGENT})
    c = client(sqlite_instance)
    d = c.get("/api/sessions", headers=HDR).json()
    assert d["available"] is True and d["store"]["mode"] == "remote"
    assert d["store"]["label"].startswith("session service at http://127.0.0.1:")
    assert token not in str(d)
    sid = d["sessions"][0]["session_id"]
    assert c.get(f"/api/sessions/{sid}", headers=HDR).json()["checkpoints"]
    r = c.get("/api/transcripts", headers=HDR)
    assert r.status_code == 409 and r.json()["archive_unavailable"] is True  # the service runs on SQLite here
    env["AGENTLOOM_SESSION_TOKEN"] = "alt_wrong.token"
    assert c.get(f"/api/sessions/{sid}", headers=HDR).status_code == 403


# --- D5: participation modes, routing status, and cropped read-only views -------------------

def test_dormant_mode_blocks_all_store_and_service_requests(sqlite_instance, env, tmp_path, monkeypatch):
    """In dormant mode (env, switch file, or malformed), zero store or remote calls happen."""
    called = []

    def _boom(*args, **kwargs):
        called.append((args, kwargs))
        raise AssertionError("store must not be touched when dormant")

    monkeypatch.setattr(wbs.Sessions, "_store", _boom)

    c = client(sqlite_instance)
    for case in ("env_dormant", "env_invalid", "switch_dormant", "switch_malformed"):
        env.pop("AGENTLOOM_SESSION_MODE")
        switch_file = tmp_path / f"{case}.json"
        env["AGENTLOOM_SWITCH_FILE"] = str(switch_file)
        if case == "env_dormant":
            env["AGENTLOOM_SESSION_MODE"] = "dormant"
        elif case == "env_invalid":
            env["AGENTLOOM_SESSION_MODE"] = "unknown-mode"
        elif case == "switch_dormant":
            switch_file.write_text(json.dumps({"mode": "dormant", "until": None}), encoding="utf-8")
        elif case == "switch_malformed":
            switch_file.write_text("{not valid json", encoding="utf-8")

        r = c.get("/api/sessions", headers=HDR)
        assert r.status_code == 200, case
        d = r.json()
        assert d["available"] is False and d["kind"] == "dormant", case

        st = c.get("/api/session-status", headers=HDR).json()
        assert st["mode"]["mode"] == "dormant" and st["mode"]["can_read"] is False, case
        assert st["store"]["available"] is False and st["store"]["kind"] == "dormant", case

        for path in ("/api/sessions/any-id", "/api/transcripts", "/api/archive/search?q=test"):
            resp = c.get(path, headers=HDR)
            assert resp.status_code == 409 and resp.json()["unavailable"] == "dormant", (case, path)

    assert called == []


def test_incognito_mode_reads_without_writes(sqlite_instance, env, tmp_path):
    before = _db_digest(sqlite_instance)
    switch_file = tmp_path / "incognito.json"
    switch_file.write_text(json.dumps({"mode": "incognito", "until": None}), encoding="utf-8")
    env["AGENTLOOM_SWITCH_FILE"] = str(switch_file)

    c = client(sqlite_instance)
    d = c.get("/api/sessions", headers=HDR).json()
    assert d["available"] is True
    assert d["mode"]["mode"] == "incognito"
    assert d["mode"]["can_read"] is True and d["mode"]["can_write"] is False
    assert d["mode"]["session_can_write"] is False
    assert d["mode"]["notice"] and "incognito" in d["mode"]["notice"]
    assert _db_digest(sqlite_instance) == before


def test_cropped_view_hides_private_hosts_device_lanes_and_free_text(sqlite_instance, env):
    from agentloom_runtime.session import store

    c = client(sqlite_instance)
    base = c.get("/api/sessions", headers=HDR).json()
    ws = base["identity"]["workspace_key"]
    dev_lane = "dev/private-laptop-42"
    host_ctx = store.HostContext(
        host_hint="private-laptop.local",
        ide_hint="cursor",
        workspace_path_hint="/tmp/private-ws",
    )
    sess, _ = store.open_session(
        AGENT,
        "personal-op",
        ws,
        lane=dev_lane,
        title="Device lane thread",
        host=host_ctx,
    )
    try:
        store.checkpoint(
            sess.session_id,
            next_action="Private free-text next action",
            open_plan_path="docs/plan/demo.md",
            vcs_branch="feat/demo",
            vcs_status_summary="M secret-file.txt",
            decisions=["Private decision detail"],
            host=host_ctx,
            source_token_id="tok-secret-internal-99",
        )

        env["AGENTLOOM_SESSION_LANE"] = dev_lane
        env["AGENTLOOM_OPERATOR_ID"] = "personal-op"

        # Invalid view query parameter fails with 400.
        assert c.get("/api/sessions?view=invalid", headers=HDR).status_code == 400
        assert c.get(f"/api/sessions/{sess.session_id}?view=invalid", headers=HDR).status_code == 400

        cropped = c.get("/api/sessions?view=cropped", headers=HDR).json()
        assert cropped["available"] is True and cropped["view"] == "cropped" and cropped["cropped"] is True
        assert cropped["identity"]["lane"] == "device-lane"
        assert cropped["identity"]["operator_id"] is None
        assert cropped["resume"]["text"] is None
        assert cropped["resume"]["live_hosts"] == []
        serialized_overview = json.dumps(cropped)
        assert "private-laptop" not in serialized_overview
        assert "private-ws" not in serialized_overview
        assert "personal-op" not in serialized_overview
        assert "Private free-text next action" not in serialized_overview
        assert "Private decision detail" not in serialized_overview
        assert "M secret-file.txt" not in serialized_overview
        assert "source_token_id" not in serialized_overview
        assert "tok-secret-internal-99" not in serialized_overview

        detail = c.get(f"/api/sessions/{sess.session_id}?view=cropped", headers=HDR).json()
        assert detail["view"] == "cropped" and detail["cropped"] is True
        assert detail["session"]["lane"] == "device-lane"
        assert detail["live_hosts"] == []
        assert detail["decisions"] == [] and detail["decision_count"] == 1
        assert detail["checkpoints"] and detail["checkpoints"][0]["open_plan_path"] == "docs/plan/demo.md"
        serialized_detail = json.dumps(detail)
        assert "private-laptop" not in serialized_detail
        assert "private-ws" not in serialized_detail
        assert "Private free-text next action" not in serialized_detail
        assert "Private decision detail" not in serialized_detail
        assert "M secret-file.txt" not in serialized_detail
        assert "source_token_id" not in serialized_detail
        assert "tok-secret-internal-99" not in serialized_detail

        # Full view also strips internal source_token_id fields.
        full_detail = c.get(f"/api/sessions/{sess.session_id}", headers=HDR).json()
        assert full_detail["view"] == "full" and full_detail["cropped"] is False
        assert "source_token_id" not in json.dumps(full_detail)
        assert "tok-secret-internal-99" not in json.dumps(full_detail)
    finally:
        store.close_session(sess.session_id)


def test_routing_status_and_pinned_workspace(sqlite_instance, env, tmp_path):
    other_root = tmp_path / "secret-other-instance"
    other_root.mkdir()
    reg_file = tmp_path / "instances.toml"
    reg_file.write_text(
        "\n".join([
            "version = 1",
            "[defaults]",
            'unbound = "dormant"',
            "",
            "[instances.hello]",
            f'repo = "{sqlite_instance}"',
            'workspace = "pinned-hello-ws"',
            'domains = ["research"]',
            'domain_policy = "label"',
            '[instances.hello.visibility]',
            'research = "shareable"',
            "",
            "[instances.other]",
            f'repo = "{other_root}"',
            'workspace = "other-ws"',
            'domains = ["private"]',
            "",
            "[[roots]]",
            f'path = "{sqlite_instance}"',
            'instance = "hello"',
            'domain = "research"',
            'mode = "incognito"',
            "",
            "[[roots]]",
            f'path = "{other_root}"',
            'instance = "other"',
            'domain = "private"',
        ]),
        encoding="utf-8",
    )
    env["AGENTLOOM_ROUTING_REGISTRY"] = str(reg_file)
    env["AGENTLOOM_WORKSPACE"] = "pinned-hello-ws"

    c = client(sqlite_instance)
    ov = c.get("/api/overview", headers=HDR).json()
    assert ov["routing"]["configured"] is True
    assert ov["routing"]["instance"] == "hello"
    assert ov["routing"]["domain"] == "research"
    assert ov["routing"]["visibility"] == "shareable"
    assert ov["routing"]["mode"] == "incognito"
    assert "secret-other-instance" not in json.dumps(ov)

    st = c.get("/api/session-status", headers=HDR).json()
    assert st["mode"]["workspace_pinned"] == "pinned-hello-ws"
    assert st["routing"]["instance"] == "hello"
    assert st["store"]["available"] is True
    assert "secret-other-instance" not in json.dumps(st)

    sess_ov = c.get("/api/sessions", headers=HDR).json()
    assert sess_ov["identity"]["workspace_key"] == "pinned-hello-ws"

    # Malformed routing registry fails closed without breaking overview or status.
    reg_file.write_text("version = 999\n", encoding="utf-8")
    bad_st = c.get("/api/session-status", headers=HDR).json()
    assert bad_st["routing"]["configured"] is True
    assert bad_st["routing"]["mode"] == "dormant"
    assert bad_st["routing"]["error"]
