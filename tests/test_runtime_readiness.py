"""Check Runtime readiness without creating a store or contacting a service."""

import os
import sqlite3

import pytest

from agentloom import lifecycle, runtime_readiness


@pytest.fixture
def local_settings(tmp_path, monkeypatch):
    pytest.importorskip("agentloom_runtime")
    for key in ("DATABASE_URL", "AGENTLOOM_DATABASE_URL", "AGENTLOOM_SESSION_URL"):
        monkeypatch.delenv(key, raising=False)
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
    remote = dict(backend="remote", groups={}, features=features)
    assert all(status == "warn" for _, status, _ in lifecycle._runtime_feature_checks(remote))


def test_upgrade_does_not_apply_migrations_on_a_shared_target(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, "_runtime_readiness",
                        lambda root: {"backend": "mysql", "groups": {}, "features": {}})
    monkeypatch.setattr(lifecycle, "_run_module",
                        lambda *args, **kwargs: pytest.fail("upgrade contacted a shared service"))
    assert "shared" in lifecycle._layer0_migrations(tmp_path, check=False)
