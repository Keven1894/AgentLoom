"""End-to-end verification of the Runtime 0.9+ worked examples on synthetic data."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
from pathlib import Path

import pytest

from agentloom import lifecycle

pytestmark = pytest.mark.skipif(
    not lifecycle.runtime_available(),
    reason="agentloom-runtime is not installed",
)


def _clean_runtime_env(monkeypatch, db_path: Path, spool_dir: Path | None = None) -> None:
    for key in (
        "DATABASE_URL",
        "AGENTLOOM_DATABASE_URL",
        "AGENTLOOM_SESSION_URL",
        "AGENTLOOM_SESSION_TOKEN",
        "AGENTLOOM_SESSION_SPOOL",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AGENTLOOM_ENV_FILE", os.devnull)
    monkeypatch.setenv("AGENTLOOM_DB_DRIVER", "sqlite")
    monkeypatch.setenv("AGENTLOOM_DB_PATH", str(db_path))
    if spool_dir is not None:
        monkeypatch.setenv("AGENTLOOM_SESSION_SPOOL", str(spool_dir))


def test_independent_instance_two_device_handoff_indexing_and_upgrade_preservation(tmp_path, monkeypatch, capsys):
    """Example 1 (SQLite subset) + Combo 1 (session-only) + Combo 2 (events index queue) + upgrade safety."""
    from agentloom_runtime.db import connect, migrate
    from agentloom_runtime.memory import index_events
    from agentloom_runtime.session import cli as session_cli
    from agentloom_runtime.session import store as session_store
    from agentloom_runtime.session.remote import RemoteStore, checkpoint_event
    from agentloom_runtime.session.service import SessionService, serve
    from agentloom_runtime.session.tokens import MemoryAuditSink, MemoryTokenStore

    instance_dir = tmp_path / "handoff-demo"
    instance_dir.mkdir()
    _clean_runtime_env(monkeypatch, instance_dir / ".agentloom" / "local.db")

    # 1. Fresh independent instance (session-only)
    init_report = lifecycle.init(instance_dir, name="Handoff Demo", verify=True)
    assert all(status == "ok" for _, status, _ in init_report.checks)
    doc_before = {name: (status, detail) for name, status, detail in lifecycle.doctor(instance_dir, offline=True)}
    assert doc_before["session store"][0] == "ok"
    assert doc_before["guarded checkpoints"][0] == "ok"
    assert "pending" in doc_before["catalog releases"][1]

    # Customize user-maintained rule and .env; upgrade must preserve both
    bootstrap = instance_dir / "agents" / "AGENT_BOOTSTRAP.md"
    custom_bootstrap = bootstrap.read_text(encoding="utf-8") + "\n<!-- custom-owner-rule -->\n"
    bootstrap.write_text(custom_bootstrap, encoding="utf-8")
    env_file = instance_dir / ".env"
    custom_env = env_file.read_text(encoding="utf-8") + "CUSTOM_OPERATOR_FLAG=keep-me\n"
    env_file.write_text(custom_env, encoding="utf-8")
    upgrade_report = lifecycle.upgrade(instance_dir, offline=True)
    assert any(a.path == "agents/AGENT_BOOTSTRAP.md" and a.action == "kept" for a in upgrade_report.actions)
    assert bootstrap.read_text(encoding="utf-8") == custom_bootstrap
    assert env_file.read_text(encoding="utf-8") == custom_env

    # 2. Two simulated devices against a disposable guarded session service
    service_db = tmp_path / "service.db"
    _clean_runtime_env(monkeypatch, service_db)
    migrate.apply_migrations("session")

    identity = {
        "agent_id": "handoff-demo",
        "operator_id": "demo-operator",
        "workspace_key": "example.invalid/handoff-demo",
        "lane": "handoff",
    }
    session, _ = session_store.open_session(**identity)
    tokens = MemoryTokenStore()
    tok_a, _ = tokens.issue("handoff-demo", note="device:a")
    tok_b, _ = tokens.issue("handoff-demo", note="device:b")
    service = SessionService(tokens, MemoryAuditSink(), guarded_agents=frozenset({"handoff-demo"}))
    server = serve(service, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    def base_args(action: str, *extra: str) -> list[str]:
        return [
            action,
            "--agent", identity["agent_id"],
            "--operator", identity["operator_id"],
            "--workspace", identity["workspace_key"],
            "--lane", identity["lane"],
            *extra,
        ]

    try:
        # Seed baseline C0
        c0 = RemoteStore(url, tok_a).checkpoint(session.session_id, next_action="Baseline C0", **checkpoint_event(None))

        # Both simulated devices observe C0 with independent spools
        spool_a = tmp_path / "spool-a"
        spool_b = tmp_path / "spool-b"

        monkeypatch.setenv("AGENTLOOM_SESSION_URL", url)
        monkeypatch.setenv("AGENTLOOM_SESSION_TOKEN", tok_a)
        monkeypatch.setenv("AGENTLOOM_SESSION_SPOOL", str(spool_a))
        assert session_cli.main(base_args("resume")) == 0

        monkeypatch.setenv("AGENTLOOM_SESSION_TOKEN", tok_b)
        monkeypatch.setenv("AGENTLOOM_SESSION_SPOOL", str(spool_b))
        assert session_cli.main(base_args("resume")) == 0
        capsys.readouterr()

        # Device A advances C0 -> C1
        monkeypatch.setenv("AGENTLOOM_SESSION_TOKEN", tok_a)
        monkeypatch.setenv("AGENTLOOM_SESSION_SPOOL", str(spool_a))
        assert session_cli.main(base_args("checkpoint", "--next", "Device A step 1", "--no-vcs", "--json")) == 0
        c1_out = json.loads(capsys.readouterr().out)
        assert c1_out["status"] == "saved"
        c1_id = c1_out["checkpoint_id"]
        assert c1_id != c0

        # Device B writes from stale C0 -> history_conflict without overwriting C1
        monkeypatch.setenv("AGENTLOOM_SESSION_TOKEN", tok_b)
        monkeypatch.setenv("AGENTLOOM_SESSION_SPOOL", str(spool_b))
        assert session_cli.main(base_args("checkpoint", "--next", "Device B stale edit", "--no-vcs", "--json")) == 0
        conflict_out = json.loads(capsys.readouterr().out)
        assert conflict_out["status"] == "history_conflict"

        # Device B inspects conflict history, resumes C1, and advances C1 -> C3
        assert session_cli.main(base_args("checkpoints", "--include-history")) == 0
        history_text = capsys.readouterr().out
        assert "historical conflict" in history_text
        assert "Device B stale edit" in history_text

        assert session_cli.main(base_args("resume")) == 0
        capsys.readouterr()
        assert session_cli.main(base_args("checkpoint", "--next", "Reconciled C3", "--no-vcs", "--json")) == 0
        c3_out = json.loads(capsys.readouterr().out)
        assert c3_out["status"] == "saved"
        assert RemoteStore(url, tok_a).resume(**identity, peek=True).checkpoint["checkpoint_id"] == c3_out["checkpoint_id"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    # 3. Combo 2: enable transactional index queue (`events` group) on SQLite with zero external models
    _clean_runtime_env(monkeypatch, instance_dir / ".agentloom" / "local.db")
    migrate.apply_migrations("events")
    indexed_records: list[tuple[str, str]] = []
    with connect() as conn:
        fingerprint = hashlib.sha256(b"synthetic-note-v1").hexdigest()
        index_events.enqueue(conn, "synthetic_note", "note-1", fingerprint)
        conn.commit()
        before_status = index_events.status(conn)
        assert before_status["counts"].get("pending") == 1

    def prepare_note(event):
        def write_index(_conn):
            indexed_records.append((event.source_id, event.source_version))

        return write_index

    results = index_events.process({"synthetic_note": prepare_note}, connect_fn=connect)
    assert len(results) == 1 and results[0]["state"] == "indexed"
    assert indexed_records == [("note-1", fingerprint)]
    with connect() as conn:
        after_status = index_events.status(conn)
        assert after_status["counts"].get("indexed") == 1


def test_catalog_preview_fake_embeddings_publish_pinned_query_and_rollback(tmp_path, monkeypatch):
    """Example 2 + Combo 3 (publishing enabled) using offline preview, fake embeddings, pinned query, and rollback."""
    from agentloom_runtime.db import connect, migrate
    from agentloom_runtime.kg.team import TeamSettings
    from agentloom_runtime.memory.release_preview import build_release_candidate
    from agentloom_runtime.memory.release_publisher import publish_release
    from agentloom_runtime.memory.release_store import ReleaseStore
    from agentloom_runtime.service import MemoryTokenStore, ServicePolicy, ToolService
    from agentloom_runtime.service.team_tools import team_tools

    repo = tmp_path / "catalog-repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Synthetic Maintainer")
    git("config", "user.email", "fixture")

    def write_file(rel: str, text: str) -> str:
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return hashlib.sha256(target.read_bytes()).hexdigest()

    doc_path = "docs/knowledge/protocol.md"
    kg_path = "graphs/knowledge.json"
    skills_path = "graphs/skills.json"
    plan_path = "docs/plan/todo/sample.md"

    h_doc = write_file(doc_path, "# Synthetic Protocol\n\nAlpha handoff protocol version one.\n")
    h_kg = write_file(
        kg_path,
        json.dumps(
            {
                "nodes": [
                    {
                        "id": "knowledge:domain:protocol",
                        "type": "knowledge",
                        "data": {
                            "title": "Synthetic Protocol",
                            "description": "Synthetic protocol reference.",
                            "docs": [doc_path],
                        },
                    }
                ]
            }
        )
        + "\n",
    )
    h_skills = write_file(
        skills_path,
        json.dumps(
            {
                "skills": [
                    {
                        "id": "skill:domain:handoff-check",
                        "name": "Handoff Check",
                        "description": "Verify synthetic handoff invariants before resuming work.",
                    }
                ]
            }
        )
        + "\n",
    )
    h_plan_v1 = write_file(plan_path, "# Sample Plan\n\nBaseline milestone alpha synthetic deliverable.\n")
    git("add", ".")
    git("commit", "-qm", "Catalog v1")
    commit_v1 = git("rev-parse", "HEAD")

    policy_v1 = {
        "instance": "catalog-demo",
        "repository": "example.invalid/catalog-demo",
        "branch": "main",
        "permission_scope": "catalog-readers",
        "embedding_model": "fake-local-model",
        "embedding_dimensions": 2,
        "graphs": {
            "domain-knowledge": kg_path,
            "builder-skills": skills_path,
        },
        "plans": [plan_path],
        "approved_source_hashes": {
            doc_path: h_doc,
            kg_path: h_kg,
            skills_path: h_skills,
            plan_path: h_plan_v1,
        },
        "embedding_approved_paths": [doc_path, kg_path, skills_path, plan_path],
    }

    # 1. Offline preview before touching any database or embedding provider
    preview = build_release_candidate(repo, commit_v1, policy_v1)
    assert len(preview.chunks["knowledge"]) >= 1
    assert len(preview.chunks["plans"]) >= 1

    # 2. Initialize optional `owner` group on a disposable SQLite store
    db_path = tmp_path / "catalog.db"
    _clean_runtime_env(monkeypatch, db_path)
    migrate.apply_migrations("owner")
    store = ReleaseStore(connect)

    embed_calls: list[tuple[list[str], str]] = []

    def fake_embed(texts, *, model):
        batch = list(texts)
        embed_calls.append((batch, model))
        return [[1.0, 2.0] for _ in batch]

    # 3. Publish v1 with fake embeddings; repeat must make ZERO additional source embedding calls
    pub_v1 = publish_release(
        store,
        repo,
        policy_v1,
        trusted_head=lambda _src: commit_v1,
        mode="scoped",
        embed=fake_embed,
    )
    assert len(embed_calls) >= 1
    calls_after_v1 = len(embed_calls)

    publish_release(
        store,
        repo,
        policy_v1,
        trusted_head=lambda _src: commit_v1,
        mode="scoped",
        embed=fake_embed,
    )
    assert len(embed_calls) == calls_after_v1

    # 4. Publish approved v2
    h_plan_v2 = write_file(plan_path, "# Sample Plan\n\nSecond release delta synthetic deliverable.\n")
    git("add", plan_path)
    git("commit", "-qm", "Catalog v2")
    commit_v2 = git("rev-parse", "HEAD")

    policy_v2 = {
        **policy_v1,
        "approved_source_hashes": {
            **policy_v1["approved_source_hashes"],
            plan_path: h_plan_v2,
        },
    }
    pub_v2 = publish_release(
        store,
        repo,
        policy_v2,
        trusted_head=lambda _src: commit_v2,
        mode="scoped",
        embed=fake_embed,
    )
    assert pub_v2.active_release != pub_v1.active_release

    # 5. Single-request pinned query across knowledge, skills, and plans
    token_store = MemoryTokenStore()
    owner_token, _ = token_store.issue("catalog-demo", "operator", "demo-aud", scopes={"kg:read"})
    query_embeds: list[tuple[str, str]] = []

    def fake_query_embed(query: str, *, model: str) -> list[float]:
        query_embeds.append((query, model))
        return [1.0, 2.0]

    tools = team_tools(
        TeamSettings("catalog-demo"),
        connect=connect,
        owner_release_store=store,
        release_query_embed=fake_query_embed,
    )
    service = ToolService(tools, ServicePolicy(mode="enforce", audience="demo-aud"), token_store)

    res_v2 = json.loads(
        service.call_tool({"name": "memory/search_published", "arguments": {"query": "synthetic"}}, owner_token)[
            "content"
        ][0]["text"]
    )
    assert res_v2["release"] == pub_v2.active_release
    assert all(res_v2[layer] for layer in ("knowledge", "skills", "plans"))
    assert any("Second release delta" in row["excerpt"] for row in res_v2["plans"])
    assert len(query_embeds) == 1

    # 6. Roll back v2 and confirm the next query returns v1 across all layers
    store.rollback(pub_v2)
    res_v1 = json.loads(
        service.call_tool({"name": "memory/search_published", "arguments": {"query": "synthetic"}}, owner_token)[
            "content"
        ][0]["text"]
    )
    assert res_v1["release"] == pub_v1.active_release
    assert all(res_v1[layer] for layer in ("knowledge", "skills", "plans"))
    assert any("Baseline milestone alpha" in row["excerpt"] for row in res_v1["plans"])
    assert all("Second release delta" not in row["excerpt"] for row in res_v1["plans"])
