"""Check Runtime readiness without creating a store; a service is contacted by ``doctor`` only."""

import os
import sqlite3
import threading

import pytest

from agentloom import lifecycle, runtime_readiness


@pytest.fixture
def local_settings(tmp_path, monkeypatch):
    pytest.importorskip("agentloom_runtime")
    for key in ("DATABASE_URL", "AGENTLOOM_DATABASE_URL", "AGENTLOOM_SESSION_URL", "AGENTLOOM_SESSION_LANE", "AGENTLOOM_SESSION_MODE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AGENTLOOM_SWITCH_FILE", str(tmp_path / "switch.json"))
    monkeypatch.setenv("AGENTLOOM_DB_DRIVER", "sqlite")
    monkeypatch.setenv("AGENTLOOM_ENV_FILE", os.devnull)
    path = tmp_path / "probe.db"
    monkeypatch.setenv("AGENTLOOM_DB_PATH", str(path))
    return path


def test_readiness_does_not_create_missing_database(local_settings):
    result = runtime_readiness.inspect_runtime()
    assert result["backend"] == "sqlite" and result["groups"]["session"] == "pending"
    assert not local_settings.exists()


def test_readiness_does_not_create_a_ledger(local_settings):
    sqlite3.connect(local_settings).close()
    before = local_settings.read_bytes()
    result = runtime_readiness.inspect_runtime()
    assert result["groups"].get("session") in (None, "pending")
    assert local_settings.read_bytes() == before


def test_readiness_reports_the_applied_session_group_before_optional_groups(local_settings):
    from agentloom_runtime.db import migrate

    if not hasattr(migrate, "inspect_migrations"):
        pytest.skip("the installed Runtime predates non-mutating inspection")
    migrate.apply_migrations("session")
    result = runtime_readiness.inspect_runtime()
    assert result["groups"]["session"] == "ready"
    if "owner" in migrate.GROUPS:
        assert result["groups"]["owner"] == "pending"


def test_remote_configuration_is_reported_without_opening_a_database(local_settings, monkeypatch):
    monkeypatch.setenv("AGENTLOOM_SESSION_URL", "https://example.invalid/synthetic")
    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: pytest.fail("remote inspection opened SQLite"))
    result = runtime_readiness.inspect_runtime()
    assert result["backend"] == "remote" and result["groups"] == {}


def test_framework_reports_features_separately_from_version_or_service_readiness():
    features = {"guarded checkpoints": True, "explicit archives": True, "catalog releases": True}
    local = dict(backend="sqlite", groups={"session": "ready", "owner": "pending"}, features=features)
    checks = {name: (status, detail) for name, status, detail in lifecycle._runtime_feature_checks(local)}
    assert checks["guarded checkpoints"][0] == "ok"
    assert "MySQL" in checks["explicit archives"][1]
    assert "pending" in checks["catalog releases"][1]
    mysql = dict(backend="mysql", groups={}, features=features)
    assert all(status == "warn" for _, status, _ in lifecycle._runtime_feature_checks(mysql))


@pytest.fixture
def service(local_settings):
    """The Runtime's own session service on a local port."""
    from agentloom_runtime.db import migrate
    from agentloom_runtime.session.service import SessionService, serve
    from agentloom_runtime.session.tokens import MemoryAuditSink, MemoryTokenStore

    migrate.apply_migrations("session")
    tokens = MemoryTokenStore()
    everybody = frozenset({"ana"})
    server = serve(SessionService(tokens, MemoryAuditSink(), guarded_agents=everybody, device_lane_agents=everybody), "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", tokens
    server.shutdown()
    server.server_close()


@pytest.fixture
def session_row(tmp_path, monkeypatch):
    """What ``doctor`` says about the session service at an address, asked with a token."""
    monkeypatch.setenv("AGENTLOOM_AGENT_ID", "ana")

    def ask(url, token, offline=False):
        monkeypatch.setenv("AGENTLOOM_SESSION_URL", url)
        monkeypatch.setenv("AGENTLOOM_SESSION_TOKEN", token)
        (name, state, detail), = lifecycle._session_checks(tmp_path, {"backend": "remote", "groups": {}, "features": {}}, offline=offline)
        assert name == "session store" and token not in detail
        return state, detail

    return ask


NOBODY = "http://127.0.0.1:9"


def test_doctor_asks_a_session_service_whether_it_works(service, session_row):
    url, tokens = service
    token = tokens.issue("ana", note="device:ana-laptop")[0]
    assert session_row(url, token) == ("ok", f"{url} takes this computer's checkpoints")
    state, detail = session_row(url, "als_WRONG_TOKEN")
    assert state == "fail" and url in detail
    assert session_row(NOBODY, token, offline=True)[0] == "info"
    assert "unreachable" in session_row(NOBODY, token)[1]


def test_doctor_says_when_checkpoints_would_be_refused(service, session_row, monkeypatch):
    url, tokens = service
    token = tokens.issue("ana")[0]  # from before computers were registered
    state, detail = session_row(url, token)
    assert state == "fail" and "names no computer" in detail
    monkeypatch.setenv("AGENTLOOM_SESSION_LANE", "main")
    assert session_row(url, token)[0] == "ok"


def test_doctor_keeps_to_the_session_switch(service, session_row, monkeypatch):
    url, tokens = service
    token = tokens.issue("ana", note="device:ana-laptop")[0]
    monkeypatch.setenv("AGENTLOOM_SESSION_MODE", "dormant")
    state, detail = session_row(NOBODY, token)
    assert state == "info" and "not asked [session memory dormant" in detail
    monkeypatch.setenv("AGENTLOOM_SESSION_MODE", "incognito")
    state, detail = session_row(url, token)
    assert state == "info" and "saves nothing there now [session memory incognito" in detail


def test_upgrade_does_not_apply_migrations_on_a_shared_target(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, "_runtime_readiness",
                        lambda root: {"backend": "mysql", "groups": {}, "features": {}})
    monkeypatch.setattr(lifecycle, "_run_module",
                        lambda *args, **kwargs: pytest.fail("upgrade contacted a shared service"))
    assert "shared" in lifecycle._layer0_migrations(tmp_path, check=False)
