"""Governed KG revisions (E1 / E2): deterministic offline extraction, dedup, conflicts, and atomic rollback."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from agentloom import lifecycle
from agentloom.kg import accept_proposal, propose_node, revisions


def _git(repo: Path, *args: str) -> str:
    author_email = "fixture" + "@" + "example.invalid"
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test Author",
        "GIT_AUTHOR_EMAIL": author_email,
        "GIT_COMMITTER_NAME": "Test Author",
        "GIT_COMMITTER_EMAIL": author_email,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    proc = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, env=env, check=True)
    return proc.stdout.strip()


def _init_git_repo(repo: Path, files: dict[str, str], msg: str = "initial") -> str:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


def _commit_files(repo: Path, files: dict[str, str], msg: str) -> str:
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_instance(tmp_path: Path, name: str = "rev-demo") -> tuple[Path, Path]:
    root = tmp_path / name
    lifecycle.init(root, name="Revision Demo", domain="hydrology", layer0="none", verify=False)
    kg_path = root / "agents" / "knowledge-graphs" / "domain-knowledge-graph.json"
    kg = json.loads(kg_path.read_text(encoding="utf-8"))

    # Add two domain nodes (hydrology + clinical) with existing referenced docs.
    hydro_doc = root / "docs" / "domain" / "station-metadata.md"
    hydro_doc.parent.mkdir(parents=True, exist_ok=True)
    hydro_doc.write_text("# Station Metadata\n", encoding="utf-8")

    clin_doc = root / "docs" / "domain" / "trial-protocol.md"
    clin_doc.write_text("# Trial Protocol\n", encoding="utf-8")

    for node in (
        {
            "id": "knowledge:domain:station-metadata",
            "type": "concept",
            "data": {
                "title": "Stream Gauge Calibration",
                "description": "Controlled calibration metadata.",
                "category": "hydrology",
                "path": "docs/domain/station-metadata.md",
                "version": "1.0.0",
                "status": "draft",
                "tags": ["hydrology"],
            },
            "relationships": {"parent": "knowledge:domain:root", "children": []},
        },
        {
            "id": "knowledge:domain:trial-protocol",
            "type": "concept",
            "data": {
                "title": "Clinical Trial Protocol",
                "description": "Controlled protocol revision.",
                "category": "clinical",
                "path": "docs/domain/trial-protocol.md",
                "version": "1.0",
                "milestone": "phase-1",
                "tags": ["clinical"],
            },
            "relationships": {"parent": "knowledge:domain:root", "children": []},
        },
    ):
        kg["nodes"].append(node)
        kg["nodes"][0]["relationships"]["children"].append(node["id"])
    kg.setdefault("metadata", {})["total_nodes"] = len(kg["nodes"])
    kg_path.write_text(json.dumps(kg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return root, kg_path


def _hydro_binding(repo: Path, *, source_id: str = "hydro-primary") -> revisions.SourceBinding:
    return revisions.SourceBinding(
        source_id=source_id,
        repo_path=repo,
        trusted_ref="refs/heads/main",
        allowed_paths=("config/station.toml", "docs/status.md"),
        target_node_id="knowledge:domain:station-metadata",
        domain="hydrology",
        allowed_fields=("data.version", "data.status"),
        extractors=(
            revisions.FieldRule("config/station.toml", "toml", "calibration.version", "data.version"),
            revisions.FieldRule("docs/status.md", "frontmatter", "status", "data.status"),
        ),
    )


def _clinical_binding(repo: Path, *, source_id: str = "clinical-registry") -> revisions.SourceBinding:
    return revisions.SourceBinding(
        source_id=source_id,
        repo_path=repo,
        trusted_ref="refs/heads/main",
        allowed_paths=("protocol/meta.json", "protocol/milestone.txt"),
        target_node_id="knowledge:domain:trial-protocol",
        domain="clinical",
        allowed_fields=("data.version", "data.milestone"),
        extractors=(
            revisions.FieldRule("protocol/meta.json", "json", "protocol.version", "data.version"),
            revisions.FieldRule("protocol/milestone.txt", "key_value", "milestone", "data.milestone"),
        ),
    )


# --- E1: two domains, offline deterministic preview, strict path/field boundaries ---

def test_e1_two_domains_deterministic_preview_ignores_dirty_worktree_and_untrusted_branch(tmp_path):
    root, kg_path = _make_instance(tmp_path)
    kg_before = _file_sha256(kg_path)

    hydro_repo = tmp_path / "repo-hydrology"
    commit_h = _init_git_repo(
        hydro_repo,
        {
            "config/station.toml": '[calibration]\nversion = "2.0.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n# Status\n",
        },
    )
    # Dirty working tree + untrusted branch must NOT be read by preview_revision.
    _git(hydro_repo, "checkout", "-b", "feature/untrusted")
    _commit_files(hydro_repo, {"config/station.toml": '[calibration]\nversion = "9.9.9"\n'}, "untrusted branch")
    _git(hydro_repo, "checkout", "main")
    (hydro_repo / "config" / "station.toml").write_text('[calibration]\nversion = "8.8.8"\n', encoding="utf-8")

    clin_repo = tmp_path / "repo-clinical"
    commit_c = _init_git_repo(
        clin_repo,
        {
            "protocol/meta.json": json.dumps({"protocol": {"version": "2.4"}}),
            "protocol/milestone.txt": "milestone: phase-2-enrolled\n",
        },
    )

    p1 = revisions.preview_revision(root, _hydro_binding(hydro_repo))
    p2 = revisions.preview_revision(root, _clinical_binding(clin_repo))

    assert p1["status"] == "change_detected"
    assert p1["domain"] == "hydrology"
    assert p1["target_node_id"] == "knowledge:domain:station-metadata"
    assert p1["source_commit"] == commit_h
    assert len(p1["baseline_hash"]) == 64
    assert {d["field"]: (d["old_value"], d["new_value"]) for d in p1["diffs"]} == {
        "data.version": ("1.0.0", "2.0.0"),
        "data.status": ("draft", "verified"),
    }

    assert p2["status"] == "change_detected"
    assert p2["domain"] == "clinical"
    assert p2["target_node_id"] == "knowledge:domain:trial-protocol"
    assert p2["source_commit"] == commit_c
    assert {d["field"]: (d["old_value"], d["new_value"]) for d in p2["diffs"]} == {
        "data.version": ("1.0", "2.4"),
        "data.milestone": ("phase-1", "phase-2-enrolled"),
    }

    # Purely read-only preview leaves canonical KG and proposals untouched.
    assert _file_sha256(kg_path) == kg_before
    assert not list((root / "agents" / "knowledge-graphs" / "proposals").glob("*.json"))


@pytest.mark.parametrize(
    "bad_paths,bad_fields,rule,expected_code",
    [
        (("../escape.toml",), ("data.version",), revisions.FieldRule("../escape.toml", "toml", "v", "data.version"), "path_not_allowed"),
        (("config/a.toml",), ("data.version",), revisions.FieldRule("config/b.toml", "toml", "v", "data.version"), "path_not_allowed"),
        (("config/a.toml",), ("id",), revisions.FieldRule("config/a.toml", "toml", "v", "id"), "forbidden_field"),
        (("config/a.toml",), ("data.share",), revisions.FieldRule("config/a.toml", "toml", "v", "data.share"), "forbidden_field"),
        (("config/a.toml",), ("visibility",), revisions.FieldRule("config/a.toml", "toml", "v", "visibility"), "forbidden_field"),
        (("config/a.toml",), ("permissions.outbound",), revisions.FieldRule("config/a.toml", "toml", "v", "permissions.outbound"), "forbidden_field"),
    ],
)
def test_e1_disallowed_paths_and_permission_expansion_fields_refused(tmp_path, bad_paths, bad_fields, rule, expected_code):
    binding = revisions.SourceBinding(
        source_id="src",
        repo_path=tmp_path,
        trusted_ref="refs/heads/main",
        allowed_paths=bad_paths,
        target_node_id="knowledge:domain:station-metadata",
        domain="hydrology",
        allowed_fields=bad_fields,
        extractors=(rule,),
    )
    with pytest.raises(revisions.RevisionError) as exc:
        binding.validate()
    assert exc.value.code == expected_code


# --- E2: dedup across devices, reject suppression, unrelated commit, stale checks, conflicts, rollback ---

def test_e2_two_devices_deduplicate_and_unrelated_commit_preserves_validity(tmp_path):
    root, _ = _make_instance(tmp_path)
    repo_a = tmp_path / "device-a-clone"
    _init_git_repo(
        repo_a,
        {
            "config/station.toml": '[calibration]\nversion = "2.1.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
            "README.md": "v1\n",
        },
    )
    repo_b = tmp_path / "device-b-clone"
    _git(tmp_path, "clone", str(repo_a), str(repo_b))

    s1 = revisions.stage_revision(root, _hydro_binding(repo_a), author="device-a")
    s2 = revisions.stage_revision(root, _hydro_binding(repo_b), author="device-b")
    assert s1["status"] == "staged"
    assert s2["status"] == "deduplicated"
    assert s2["proposal"] == s1["proposal"]
    assert s2["evidence_fingerprint"] == s1["evidence_fingerprint"]
    assert len(revisions.list_pending_revisions(root)) == 1

    # Unrelated commit outside allowed_paths does not create a duplicate and keeps evidence valid.
    new_commit = _commit_files(repo_a, {"README.md": "v2 unrelated edit\n"}, "unrelated readme edit")
    s3 = revisions.stage_revision(root, _hydro_binding(repo_a), author="device-a")
    assert s3["status"] == "deduplicated"
    assert s3["verified_commit"] == new_commit
    assert len(revisions.list_pending_revisions(root)) == 1

    audit = revisions.review_revision(root, s1["proposal"], bindings={"hydro-primary": _hydro_binding(repo_a)})
    assert audit["ok"] is True
    assert audit["verified_commit"] == new_commit


def test_e2_reject_suppresses_repeat_notifications_and_allows_subsequent_new_evidence(tmp_path):
    root, kg_path = _make_instance(tmp_path)
    kg_before = _file_sha256(kg_path)
    repo = tmp_path / "repo-hydro"
    _init_git_repo(
        repo,
        {
            "config/station.toml": '[calibration]\nversion = "2.1.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
            "README.md": "initial\n",
        },
    )
    binding = _hydro_binding(repo)

    staged = revisions.stage_revision(root, binding)
    assert staged["status"] == "staged"

    rej = revisions.reject_revision(root, staged["proposal"], reason="Waiting for QA sign-off")
    assert rej["status"] == "rejected"
    assert _file_sha256(kg_path) == kg_before
    assert not revisions.list_pending_revisions(root)

    # Repeated notification (even after an unrelated commit) stays suppressed.
    repeat = revisions.stage_revision(root, binding)
    assert repeat["status"] == "suppressed_rejected"
    _commit_files(repo, {"README.md": "still unrelated\n"}, "unrelated")
    repeat2 = revisions.stage_revision(root, binding)
    assert repeat2["status"] == "suppressed_rejected"
    assert not revisions.list_pending_revisions(root)

    # Genuinely new evidence produces a new fingerprint and stages cleanly.
    _commit_files(repo, {"config/station.toml": '[calibration]\nversion = "2.2.0"\n'}, "new calibration version")
    fresh = revisions.stage_revision(root, binding)
    assert fresh["status"] == "staged"
    assert fresh["evidence_fingerprint"] != staged["evidence_fingerprint"]
    assert len(revisions.list_pending_revisions(root)) == 1


def test_e2_stale_source_and_stale_target_fail_without_mutating_kg(tmp_path):
    root, kg_path = _make_instance(tmp_path)
    repo = tmp_path / "repo-hydro"
    _init_git_repo(
        repo,
        {
            "config/station.toml": '[calibration]\nversion = "2.1.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
        },
    )
    binding = _hydro_binding(repo)
    staged = revisions.stage_revision(root, binding)
    kg_before = _file_sha256(kg_path)

    # 1. Source evidence changes before accept -> stale_source_evidence.
    _commit_files(repo, {"config/station.toml": '[calibration]\nversion = "2.9.0"\n'}, "source moved")
    with pytest.raises(revisions.RevisionError) as exc_src:
        revisions.accept_revision(root, staged["proposal"], bindings={"hydro-primary": binding})
    assert exc_src.value.code == "stale_source_evidence"
    assert _file_sha256(kg_path) == kg_before

    # 2. Restage at current source, then mutate canonical target node -> stale_target_baseline.
    revisions.reject_revision(root, staged["proposal"], reason="superseded")
    staged2 = revisions.stage_revision(root, binding)
    kg = json.loads(kg_path.read_text(encoding="utf-8"))
    for n in kg["nodes"]:
        if n["id"] == "knowledge:domain:station-metadata":
            n["data"]["description"] = "Edited directly in canonical KG."
    kg_path.write_text(json.dumps(kg, indent=2) + "\n", encoding="utf-8")
    kg_after_manual = _file_sha256(kg_path)

    with pytest.raises(revisions.RevisionError) as exc_tgt:
        revisions.accept_revision(root, staged2["proposal"], bindings={"hydro-primary": binding})
    assert exc_tgt.value.code == "stale_target_baseline"
    assert _file_sha256(kg_path) == kg_after_manual


def test_e2_cross_source_conflict_preserves_both_candidates_and_blocks_blind_accept(tmp_path):
    root, kg_path = _make_instance(tmp_path)
    kg_before = _file_sha256(kg_path)

    repo_a = tmp_path / "source-a"
    _init_git_repo(
        repo_a,
        {
            "config/station.toml": '[calibration]\nversion = "2.1.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
        },
    )
    repo_b = tmp_path / "source-b"
    _init_git_repo(
        repo_b,
        {
            "config/station.toml": '[calibration]\nversion = "2.2.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
        },
    )

    bind_a = _hydro_binding(repo_a, source_id="source-a")
    bind_b = _hydro_binding(repo_b, source_id="source-b")
    s_a = revisions.stage_revision(root, bind_a)
    s_b = revisions.stage_revision(root, bind_b)
    assert s_a["status"] == "staged"
    assert s_b["status"] == "staged_with_conflict"
    assert s_b["conflicts"] and s_b["conflicts"][0]["field"] == "data.version"
    assert len(revisions.list_pending_revisions(root)) == 2  # both preserved, no last-writer-wins

    # Blind accept of either candidate is refused; canonical KG remains untouched.
    for prop, b in ((s_a["proposal"], bind_a), (s_b["proposal"], bind_b)):
        with pytest.raises(revisions.RevisionError) as exc:
            revisions.accept_revision(root, prop, bindings={b.source_id: b})
        assert exc.value.code == "cross_source_conflict"
    assert _file_sha256(kg_path) == kg_before

    # Once source-b is rejected by human review, source-a accepts cleanly.
    revisions.reject_revision(root, s_b["proposal"], reason="source-a is authoritative")
    acc = revisions.accept_revision(
        root,
        s_a["proposal"],
        bindings={"source-a": bind_a},
        run_validators_fn=lambda _: (True, "ok"),
    )
    assert acc["status"] == "accepted"
    _, _, node = revisions.load_target_node(root, "knowledge:domain:station-metadata")
    assert node["data"]["version"] == "2.1.0"


def test_e2_referenced_doc_failure_and_validator_failure_rollback_byte_for_byte(tmp_path):
    root, kg_path = _make_instance(tmp_path)
    repo = tmp_path / "repo-hydro"
    _init_git_repo(
        repo,
        {
            "config/station.toml": '[calibration]\nversion = "3.0.0"\n',
            "docs/status.md": "---\nstatus: verified\n---\n",
        },
    )
    binding = _hydro_binding(repo)
    staged = revisions.stage_revision(root, binding)
    kg_before = _file_sha256(kg_path)

    # 1. Missing referenced document -> refused before modifying KG.
    doc_path = root / "docs" / "domain" / "station-metadata.md"
    doc_path.unlink()
    with pytest.raises(revisions.RevisionError) as exc_doc:
        revisions.accept_revision(root, staged["proposal"], bindings={"hydro-primary": binding})
    assert exc_doc.value.code == "referenced_doc_invalid"
    assert _file_sha256(kg_path) == kg_before
    assert (revisions.proposals_dir_for(root) / staged["proposal"]).is_file()

    # Restore referenced document, then simulate graph/behavior validator failure -> atomic byte-for-byte rollback.
    doc_path.write_text("# Station Metadata\n", encoding="utf-8")
    with pytest.raises(revisions.RevisionError) as exc_val:
        revisions.accept_revision(
            root,
            staged["proposal"],
            bindings={"hydro-primary": binding},
            run_validators_fn=lambda _: (False, "simulated schema/integrity failure"),
        )
    assert exc_val.value.code == "validation_failed"
    assert _file_sha256(kg_path) == kg_before
    assert not kg_path.with_suffix(kg_path.suffix + ".bak_accept").exists()
    assert (revisions.proposals_dir_for(root) / staged["proposal"]).is_file()


def test_e2_cli_accept_proposal_preserves_new_node_duplicate_refusal_and_runs_real_validators(tmp_path, capsys):
    root, kg_path = _make_instance(tmp_path)

    # 1. Standard new-node proposal with an EXISTING ID must still fail in accept_proposal.
    rc = propose_node.main([
        "--root", str(root),
        "--type", "knowledge",
        "--slug", "station-metadata",
        "--target-role", "domain",
        "--justification", "Duplicate node attempt.",
        "--source-context", "test duplicate guard",
    ])
    assert rc == 0
    proposals_dir = root / "agents" / "knowledge-graphs" / "proposals"
    dup_file = next(proposals_dir.glob("*-station-metadata.json"))
    kg_before_dup = _file_sha256(kg_path)
    rc_dup = accept_proposal.main(["--root", str(root), "--proposal", dup_file.name])
    assert rc_dup == 1
    assert "already exists" in capsys.readouterr().out
    assert _file_sha256(kg_path) == kg_before_dup
    dup_file.unlink()

    # 2. Governed revision proposal via propose_node + accept_proposal with real validators.
    repo = tmp_path / "repo-hydro"
    _init_git_repo(
        repo,
        {
            "config/station.toml": '[calibration]\nversion = "4.0.0"\n',
            "docs/status.md": "---\nstatus: approved\n---\n",
        },
    )
    binding_file = tmp_path / "hydro-binding.json"
    binding_file.write_text(
        json.dumps({
            "source_id": "hydro-primary",
            "repo_path": str(repo),
            "trusted_ref": "refs/heads/main",
            "allowed_paths": ["config/station.toml", "docs/status.md"],
            "target_node_id": "knowledge:domain:station-metadata",
            "domain": "hydrology",
            "allowed_fields": ["data.version", "data.status"],
            "extractors": [
                {"source_path": "config/station.toml", "format": "toml", "source_key": "calibration.version", "target_field": "data.version"},
                {"source_path": "docs/status.md", "format": "frontmatter", "source_key": "status", "target_field": "data.status"},
            ],
        }),
        encoding="utf-8",
    )

    assert propose_node.main(["--root", str(root), "--revision-binding", str(binding_file)]) == 0
    staged_out = json.loads(capsys.readouterr().out)
    assert staged_out["status"] == "staged"
    prop_name = staged_out["proposal"]

    # Dry-run writes nothing.
    kg_before_rev = _file_sha256(kg_path)
    assert accept_proposal.main(["--root", str(root), "--proposal", prop_name, "--binding", str(binding_file), "--dry-run"]) == 0
    assert _file_sha256(kg_path) == kg_before_rev

    # Real accept with real validate_all + validators.run_all succeeds.
    assert accept_proposal.main(["--root", str(root), "--proposal", prop_name, "--binding", str(binding_file)]) == 0
    _, _, node = revisions.load_target_node(root, "knowledge:domain:station-metadata")
    assert node["data"]["version"] == "4.0.0"
    assert node["data"]["status"] == "approved"
    assert node["data"]["title"] == "Stream Gauge Calibration"  # untouched field preserved
    assert not (proposals_dir / prop_name).exists()
    assert list(proposals_dir.glob("UPDATE_LOG_*_proposal_rev-station-metadata-*.md"))


# --- E3 + E4: B2 release bridge, readback-only completion, and three-layer status ---

def test_e3_reviewed_release_bridge_readback_completion_rollback_and_revocation(tmp_path, monkeypatch):
    """E3: accept -> policy hash update -> B2 publish_release -> readback-only completion -> rollback/revoke."""
    pytest.importorskip("agentloom_runtime")
    from agentloom_runtime.db import connect, migrate
    from agentloom_runtime.memory.release_publisher import publish_release
    from agentloom_runtime.memory.release_store import ReleaseStore

    root, kg_path = _make_instance(tmp_path, name="e3-instance")
    plan_rel = "docs/plan/todo/e3-plan.md"
    (root / plan_rel).parent.mkdir(parents=True, exist_ok=True)
    (root / plan_rel).write_text("# E3 Plan\n\nBaseline plan item.\n", encoding="utf-8")

    # Initialize the instance itself as a Git repo (reviewed instance repository).
    _git(root, "init", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "instance v1")
    commit_v1 = _git(root, "rev-parse", "HEAD")

    kg_rel = "agents/knowledge-graphs/domain-knowledge-graph.json"
    hydro_doc_rel = "docs/domain/station-metadata.md"
    clin_doc_rel = "docs/domain/trial-protocol.md"

    def sha(rel: str) -> str:
        return _file_sha256(root / rel)

    policy_v1 = {
        "instance": "e3-instance",
        "repository": "example.invalid/e3-instance",
        "branch": "main",
        "permission_scope": "e3-readers",
        "embedding_model": "fake-local-model",
        "embedding_dimensions": 2,
        "graphs": {
            "domain-knowledge": kg_rel,
        },
        "plans": [plan_rel],
        "approved_source_hashes": {
            kg_rel: sha(kg_rel),
            hydro_doc_rel: sha(hydro_doc_rel),
            clin_doc_rel: sha(clin_doc_rel),
            plan_rel: sha(plan_rel),
        },
        "embedding_approved_paths": [kg_rel, hydro_doc_rel, clin_doc_rel, plan_rel],
    }

    # Isolated SQLite release DB (disabling revision detection does NOT affect publish_release).
    for key in list(os.environ):
        if key.startswith("AGENTLOOM_") or key == "DATABASE_URL":
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AGENTLOOM_ENV_FILE", "/dev/null")
    monkeypatch.setenv("AGENTLOOM_DB_DRIVER", "sqlite")
    monkeypatch.setenv("AGENTLOOM_DB_PATH", str(tmp_path / "e3-release.db"))
    migrate.apply_migrations("owner")
    rel_store = ReleaseStore(connect)

    def fake_embed(texts, *, model):
        return [[1.0, 2.0] for _ in list(texts)]

    # Publish baseline v1 with zero revision ledger present (publisher works independently).
    pub_v1 = publish_release(
        rel_store,
        root,
        policy_v1,
        trusted_head=lambda _src: commit_v1,
        mode="scoped",
        embed=fake_embed,
    )
    assert pub_v1.active_release is not None

    # Separate confirmation gates on prepare_release_policy_update:
    with pytest.raises(revisions.RevisionError) as exc_skill:
        revisions.prepare_release_policy_update(root, policy_v1, "skill:domain:some-skill")
    assert exc_skill.value.code == "privileged_node_requires_confirmation"

    policy_missing_path = {
        **policy_v1,
        "approved_source_hashes": {k: v for k, v in policy_v1["approved_source_hashes"].items() if k != kg_rel},
    }
    with pytest.raises(revisions.RevisionError) as exc_new_path:
        revisions.prepare_release_policy_update(root, policy_missing_path, "knowledge:domain:station-metadata")
    assert exc_new_path.value.code == "new_path_requires_confirmation"

    # Now stage & accept a governed hydrology revision.
    hydro_repo = tmp_path / "source-hydro"
    _init_git_repo(
        hydro_repo,
        {
            "config/station.toml": '[calibration]\nversion = "5.0.0"\n',
            "docs/status.md": "---\nstatus: published\n---\n",
        },
    )
    binding = _hydro_binding(hydro_repo)
    staged = revisions.stage_revision(root, binding)
    acc = revisions.accept_revision(
        root,
        staged["proposal"],
        bindings={"hydro-primary": binding},
        run_validators_fn=lambda _: (True, "ok"),
    )
    fp = acc["evidence_fingerprint"]
    assert acc["state"] == "accepted_pending_release"

    # Before publishing v2, readback against v1 must NOT mark completed.
    pre_check = revisions.verify_revision_published(root, fp, rel_store, "e3-instance")
    assert pre_check["completed"] is False
    assert pre_check["blocking_reason"] == "readback_mismatch"

    # Commit the reviewed KG change to the instance repo and compute precision hash update.
    _git(root, "add", kg_rel)
    _git(root, "commit", "-m", "KG: accept station-metadata 5.0.0")
    commit_v2 = _git(root, "rev-parse", "HEAD")

    pol_patch = revisions.prepare_release_policy_update(root, policy_v1, "knowledge:domain:station-metadata")
    assert pol_patch["changed_path"] == kg_rel
    assert pol_patch["embedding_scope_unchanged"] is True
    assert pol_patch["permission_scope_unchanged"] is True
    policy_v2 = pol_patch["updated_policy"]
    assert policy_v2["embedding_approved_paths"] == policy_v1["embedding_approved_paths"]
    assert policy_v2["permission_scope"] == policy_v1["permission_scope"]

    # Publish v2 through the existing B2 release publisher (no new embedding write path).
    pub_v2 = publish_release(
        rel_store,
        root,
        policy_v2,
        trusted_head=lambda _src: commit_v2,
        mode="scoped",
        embed=fake_embed,
    )
    assert pub_v2.active_release != pub_v1.active_release

    # Readback against activated v2 proves the revised target fields are live -> completed!
    post_check = revisions.verify_revision_published(root, fp, rel_store, "e3-instance")
    assert post_check["completed"] is True
    assert post_check["state"] == "completed"
    assert post_check["active_release"] == pub_v2.active_release
    assert post_check["published_commit"] == commit_v2

    # Rolling back v2 -> v1 immediately surfaces readback_mismatch in read-only verification.
    rel_store.rollback(pub_v2)
    after_rb = revisions.verify_revision_published(root, fp, rel_store, "e3-instance", mark_completed=False)
    assert after_rb["completed"] is False
    assert after_rb["blocking_reason"] == "readback_mismatch"

    # Revoking permission_scope immediately surfaces release_scope_revoked.
    perm_fp = rel_store.pin("e3-instance").manifest()["permission_fingerprint"]
    rel_store.revoke_scope("e3-instance", perm_fp)
    after_rev = revisions.verify_revision_published(root, fp, rel_store, "e3-instance", mark_completed=False)
    assert after_rev["completed"] is False
    assert after_rev["blocking_reason"] == "release_scope_revoked"


def test_e4_three_layer_status_separation_cli_and_workbench(tmp_path, monkeypatch, capsys):
    """E4: device last report, trusted sources, and published release + blocking reasons stay distinct."""
    pytest.importorskip("agentloom_runtime")
    from fastapi.testclient import TestClient

    from agentloom.workbench import app as wb
    from agentloom_runtime.db import connect, migrate
    from agentloom_runtime.memory.release_store import ReleaseStore

    root, _ = _make_instance(tmp_path, name="e4-instance")
    hydro_repo = tmp_path / "e4-hydro"
    _init_git_repo(
        hydro_repo,
        {
            "config/station.toml": '[calibration]\nversion = "6.0.0"\n',
            "docs/status.md": "---\nstatus: review\n---\n",
        },
    )
    clin_repo = tmp_path / "e4-clinical"
    _init_git_repo(
        clin_repo,
        {
            "protocol/meta.json": json.dumps({"protocol": {"version": "1.0"}}),
            "protocol/milestone.txt": "milestone: phase-1\n",
        },
    )
    b_hydro = _hydro_binding(hydro_repo)
    b_clin = _clinical_binding(clin_repo)

    # Stage a pending hydrology revision while clinical is already in_sync.
    revisions.stage_revision(root, b_hydro)

    for key in list(os.environ):
        if key.startswith("AGENTLOOM_") or key == "DATABASE_URL":
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AGENTLOOM_ENV_FILE", "/dev/null")
    monkeypatch.setenv("AGENTLOOM_SWITCH_FILE", str(tmp_path / "no-switch.json"))
    monkeypatch.setenv("AGENTLOOM_ROUTING_REGISTRY", str(tmp_path / "no-routing.toml"))
    monkeypatch.setenv("AGENTLOOM_DB_DRIVER", "sqlite")
    monkeypatch.setenv("AGENTLOOM_DB_PATH", str(tmp_path / "e4-release.db"))
    migrate.apply_migrations("owner")
    rel_store = ReleaseStore(connect)

    report = revisions.memory_status_report(
        root,
        bindings=[b_hydro, b_clin],
        release_store=rel_store,
        instance_id="e4-instance",
        session_overview={
            "available": True,
            "mode": {"mode": "active"},
            "identity": {"agent_id": "e4-instance", "workspace_key": "ws", "lane": "dev/laptop-9"},
            "resume": {
                "session": {"session_id": "sess-1"},
                "checkpoint": {"created_at": "2026-12-15T00:00:00Z", "vcs_branch": "feat/local", "vcs_head": "abc12345"},
            },
        },
        cropped=True,
    )

    # Three strictly distinct layers, never collapsed into one boolean.
    assert report["device_last_report"]["state"] == "reported"
    assert report["device_last_report"]["lane"] == "device-lane"  # dev/* masked in cropped status
    assert report["device_last_report"]["vcs_branch"] == "feat/local"

    assert report["trusted_sources"]["pending_count"] == 1
    by_domain = {c["domain"]: c["status"] for c in report["trusted_sources"]["source_checks"]}
    assert by_domain == {"hydrology": "change_detected", "clinical": "in_sync"}

    assert report["published_release"]["state"] == "none"
    blocking_codes = {b["code"] for b in report["blocking_reasons"]}
    assert {"pending_human_review", "no_active_release"} <= blocking_codes

    # CLI `revisions status` returns JSON cleanly without writing anything.
    assert revisions.main(["--root", str(root), "status"]) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["device_last_report"]["state"] == "unknown"
    assert cli_out["trusted_sources"]["pending_count"] == 1

    # Workbench read-only endpoint GET /api/revisions/status respects dormant mode and view param.
    c = TestClient(wb.create_app(root, port=8760), base_url="http://127.0.0.1:8760")
    hdr = {wb.API_HEADER: "1"}
    assert c.get("/api/revisions/status?view=bad", headers=hdr).status_code == 400

    monkeypatch.setenv("AGENTLOOM_SESSION_MODE", "dormant")
    wb_res = c.get("/api/revisions/status", headers=hdr)
    assert wb_res.status_code == 200
    wb_data = wb_res.json()
    assert wb_data["device_last_report"]["state"] == "dormant"
    assert wb_data["trusted_sources"]["pending_count"] == 1
    assert any(b["code"] == "session_mode_dormant" for b in wb_data["blocking_reasons"])

