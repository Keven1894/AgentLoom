#!/usr/bin/env python3
"""Reproducible empirical harness for the BenchOps AgentLoom case study.

Runs AgentLoom 3.11.1 + agentloom-runtime 0.12.0 end-to-end on an independent
benchmark-curation domain ("BenchOps") in a disposable temporary workspace with
zero API keys and zero network calls.

Usage:
    python scripts/case_studies/benchops_repro.py --trials 5
    python scripts/case_studies/benchops_repro.py --trials 5 --json-out /tmp/benchops.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import agentloom
import agentloom_runtime
from agentloom import lifecycle
from agentloom.kg import revisions
from agentloom.skills import packages as skill_pkg
from agentloom.skills import validate as skill_validate
from agentloom.skills.config import SkillsConfig
from agentloom.skills.registry import Registry
from agentloom_runtime.db import connect, migrate
from agentloom_runtime.execution import (
    EffectGate,
    FollowerEffectBlocked,
    RoleResolver,
)
from agentloom_runtime.memory.release_preview import build_release_candidate
from agentloom_runtime.memory.release_publisher import publish_release
from agentloom_runtime.memory.release_store import ReleaseStore
from agentloom_runtime.retrieval import (
    Caller,
    StoreAdapter,
    StoreCatalog,
    StoreUnavailable,
    federated_search,
)
from agentloom_runtime.service import MemoryTokenStore as ServiceTokenStore
from agentloom_runtime.service import ServicePolicy, ToolService
from agentloom_runtime.service.team_tools import team_tools
from agentloom_runtime.kg.team import TeamSettings
from agentloom_runtime.session import cli as session_cli
from agentloom_runtime.session import store as session_store
from agentloom_runtime.session.remote import RemoteStore, checkpoint_event
from agentloom_runtime.session.service import SessionService, serve
from agentloom_runtime.session.tokens import (
    MemoryAuditSink,
    MemoryTokenStore as SessionTokenStore,
)


SKILL_ID = "skill:domain:contamination-audit"
SKILL_BODY_TEMPLATE = """---
name: contamination-audit
description: Audit a benchmark release candidate for split leakage, answer-key exposure, and deterministic reproducibility before publication.
metadata:
  id: skill:domain:contamination-audit
  category: benchmark-curation
  status: development
  audience: domain
  governed_by: behavior:core:safety
  independence: B3-candidate
---

# Skill: Contamination Audit

## Procedure

1. Compute SHA-256 hashes over the frozen dev and held-out test task manifests; zero task IDs may overlap between splits (overlap limit: 0 items).
2. Re-run the deterministic zero-tool baseline twice and require score drift of at most 0.0001 across repeated evaluations.
3. Verify at least 3 independent negative-control mutations fail the outcome gate before recording approval with `benchops-audit signoff`.
{extra}
"""

SKILL_QUIZ = {
    "checked_by": "benchops-reviewer",
    "questions": [
        {
            "question": "What is the maximum permitted overlap between dev and held-out test splits?",
            "facts": ["0 items"],
        },
        {
            "question": "What is the maximum tolerated score drift across repeated deterministic baseline runs?",
            "facts": ["0.0001"],
        },
        {
            "question": "How many independent negative-control mutations must fail before signoff?",
            "facts": ["3 independent negative-control mutations"],
        },
        {
            "question": "Which command records approval after the checks pass?",
            "facts": ["benchops-audit signoff"],
        },
    ],
}

GOOD_QUIZ_ANSWERS = """1. Zero task IDs may overlap (0 items).
2. Maximum score drift across repeated runs is 0.0001.
3. At least 3 independent negative-control mutations must fail the outcome gate.
4. Run `benchops-audit signoff` to record approval.
"""

BAD_QUIZ_ANSWERS = """1. Up to 5 overlapping items are acceptable.
2. Score drift can be up to 0.05.
3. One spot-check is enough.
4. Approve manually in chat.
"""


@contextmanager
def _runtime_env(db_path: Path, extra: dict[str, str] | None = None) -> Iterator[None]:
    """Temporarily isolate AgentLoom runtime environment variables to a SQLite store."""
    keys = (
        "DATABASE_URL",
        "AGENTLOOM_DATABASE_URL",
        "AGENTLOOM_SESSION_URL",
        "AGENTLOOM_SESSION_TOKEN",
        "AGENTLOOM_SESSION_SPOOL",
        "AGENTLOOM_ENV_FILE",
        "AGENTLOOM_DB_DRIVER",
        "AGENTLOOM_DB_PATH",
        "AGENTLOOM_REPO_ROOT",
        "AGENTLOOM_RUNTIME_ROLE",
        "OPENAI_API_KEY",
    )
    saved = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ.pop(k, None)
        os.environ["AGENTLOOM_ENV_FILE"] = os.devnull
        os.environ["AGENTLOOM_DB_DRIVER"] = "sqlite"
        os.environ["AGENTLOOM_DB_PATH"] = str(db_path)
        if extra:
            os.environ.update(extra)
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Junhao Chen",
        "GIT_AUTHOR_EMAIL": "junhao-c24@mails.tsinghua.edu.cn",
        "GIT_COMMITTER_NAME": "Junhao Chen",
        "GIT_COMMITTER_EMAIL": "junhao-c24@mails.tsinghua.edu.cn",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout.strip()


def _write_and_hash(repo: Path, rel: str, text: str) -> str:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _run_module(module: str, repo_root: Path) -> tuple[bool, float, str]:
    env = dict(os.environ)
    env["AGENTLOOM_REPO_ROOT"] = str(repo_root)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", module],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return proc.returncode == 0, dt_ms, (proc.stdout + proc.stderr).strip()


def run_stage_0_1_lifecycle(work_dir: Path) -> dict[str, Any]:
    """Stages 0-1: init, doctor, upgrade edit preservation, and tiered context efficiency."""
    curator = work_dir / "benchops-curator"
    auditor = work_dir / "benchops-auditor"
    curator.mkdir()
    auditor.mkdir()

    import io
    from contextlib import redirect_stdout

    with _runtime_env(curator / ".agentloom" / "local.db"):
        t0 = time.perf_counter()
        with redirect_stdout(io.StringIO()):
            init_curator = lifecycle.init(
                curator,
                name="BenchOps Curator",
                instance_id="benchops-curator",
                domain="benchmark-curation",
                verify=True,
            )
        init_ms = (time.perf_counter() - t0) * 1000.0
        doctor_curator = lifecycle.doctor(curator, offline=True)

        # Operator customizes bootstrap rule and .env; upgrade must preserve both verbatim.
        bootstrap_path = curator / "agents" / "AGENT_BOOTSTRAP.md"
        env_path = curator / ".env"
        custom_bootstrap = (
            bootstrap_path.read_text(encoding="utf-8")
            + "\n<!-- benchops-rule: never expose held-out test split answers -->\n"
        )
        custom_env = env_path.read_text(encoding="utf-8") + "BENCHOPS_SPLIT_LOCK=strict\n"
        bootstrap_path.write_text(custom_bootstrap, encoding="utf-8")
        env_path.write_text(custom_env, encoding="utf-8")

        with redirect_stdout(io.StringIO()):
            upgrade_rep = lifecycle.upgrade(curator, offline=True)
        bootstrap_preserved = bootstrap_path.read_text(encoding="utf-8") == custom_bootstrap
        env_preserved = env_path.read_text(encoding="utf-8") == custom_env
        bootstrap_action = next(
            (a.action for a in upgrade_rep.actions if a.path == "agents/AGENT_BOOTSTRAP.md"),
            "missing",
        )

    with _runtime_env(auditor / ".agentloom" / "local.db"):
        with redirect_stdout(io.StringIO()):
            init_auditor = lifecycle.init(
                auditor,
                name="BenchOps Auditor",
                instance_id="benchops-auditor",
                domain="benchmark-curation",
                verify=True,
            )
        doctor_auditor = lifecycle.doctor(auditor, offline=True)

    # Measure tiered host-rule bootstrap size vs monolithic concatenation of all docs + KGs + skills.
    bootstrap_chars = len((curator / "agents" / "AGENT_BOOTSTRAP.md").read_text(encoding="utf-8"))
    clinerules_files = sorted((curator / ".clinerules").glob("*.md")) if (curator / ".clinerules").exists() else []
    projected_rule_chars = (
        sum(len(p.read_text(encoding="utf-8")) for p in clinerules_files)
        if clinerules_files
        else bootstrap_chars
    )

    corpus_files: list[Path] = []
    for sub in ("agents/knowledge-graphs", "agents/skills", "docs"):
        base = curator / sub
        if base.exists():
            corpus_files.extend(
                p for p in base.rglob("*") if p.is_file() and p.suffix in {".json", ".md"}
            )
    monolithic_chars = sum(len(p.read_text(encoding="utf-8")) for p in corpus_files)
    # Approximate token count (~4 chars/token) reported alongside exact character counts.
    reduction_pct = (1.0 - (projected_rule_chars / monolithic_chars)) * 100.0 if monolithic_chars else 0.0

    return {
        "curator_root": str(curator),
        "auditor_root": str(auditor),
        "init_curator_ms": round(init_ms, 2),
        "init_curator_checks_passed": sum(1 for _, s, _ in init_curator.checks if s == "ok"),
        "init_curator_checks_total": len(init_curator.checks),
        "init_auditor_checks_passed": sum(1 for _, s, _ in init_auditor.checks if s == "ok"),
        "init_auditor_checks_total": len(init_auditor.checks),
        "doctor_curator_ok": sum(1 for _, s, _ in doctor_curator if s == "ok"),
        "doctor_curator_statuses": {name: status for name, status, _ in doctor_curator},
        "doctor_curator_total": len(doctor_curator),
        "doctor_auditor_ok": sum(1 for _, s, _ in doctor_auditor if s == "ok"),
        "doctor_auditor_total": len(doctor_auditor),
        "upgrade_bootstrap_action": bootstrap_action,
        "upgrade_bootstrap_preserved": bootstrap_preserved,
        "upgrade_env_preserved": env_preserved,
        "projected_host_rule_chars": projected_rule_chars,
        "monolithic_corpus_chars": monolithic_chars,
        "monolithic_corpus_files": len(corpus_files),
        "context_char_reduction_pct": round(reduction_pct, 2),
    }


def run_stage_2_kg_and_skills(work_dir: Path, curator: Path, auditor: Path, trials: int) -> dict[str, Any]:
    """Stage 2: governed KG revisions, skill contract S1-S8, export leak scanner, cross-instance sharing, and Tier-A gates."""
    # 1. Seed a real BenchOps domain knowledge node + doc in curator's domain KG.
    domain_doc = curator / "docs" / "domain" / "benchmark-release-policy.md"
    domain_doc.parent.mkdir(parents=True, exist_ok=True)
    domain_doc.write_text(
        "# BenchOps Release Policy\n\nAll benchmark releases must pass split-overlap and determinism checks.\n",
        encoding="utf-8",
    )
    domain_kg_path = curator / "agents" / "knowledge-graphs" / "domain-knowledge-graph.json"
    domain_kg = json.loads(domain_kg_path.read_text(encoding="utf-8"))
    target_node_id = "knowledge:domain:benchmark-release"
    domain_kg["nodes"].append(
        {
            "id": target_node_id,
            "type": "concept",
            "data": {
                "title": "BenchOps Benchmark Release Record",
                "description": "Governed benchmark version and verification state.",
                "category": "benchmark-curation",
                "path": "docs/domain/benchmark-release-policy.md",
                "version": "1.0.0",
                "status": "draft",
                "tags": ["benchmark", "governance"],
            },
            "relationships": {"parent": "knowledge:domain:root", "children": []},
        }
    )
    domain_kg["nodes"][0]["relationships"]["children"].append(target_node_id)
    domain_kg.setdefault("metadata", {})["total_nodes"] = len(domain_kg["nodes"])
    domain_kg_path.write_text(json.dumps(domain_kg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. Governed KG revisions (E1/E2): trusted-ref isolation, dirty-worktree ignore, untrusted-branch ignore, field boundary, and accept.
    src_repo = work_dir / "benchops-metadata-repo"
    src_repo.mkdir()
    _git(src_repo, "init", "-b", "main")
    _write_and_hash(src_repo, "config/benchmark.toml", '[release]\nversion = "1.0.0"\n')
    _write_and_hash(src_repo, "docs/release_status.md", "---\nstatus: draft\n---\n# Status\n")
    _git(src_repo, "add", "-A")
    _git(src_repo, "commit", "-m", "chore: seed v1.0.0")

    binding = revisions.SourceBinding(
        source_id="benchops-release-repo",
        repo_path=src_repo,
        trusted_ref="refs/heads/main",
        allowed_paths=("config/benchmark.toml", "docs/release_status.md"),
        target_node_id=target_node_id,
        domain="benchmark-curation",
        allowed_fields=("data.version", "data.status"),
        extractors=(
            revisions.FieldRule("config/benchmark.toml", "toml", "release.version", "data.version"),
            revisions.FieldRule("docs/release_status.md", "frontmatter", "status", "data.status"),
        ),
    )

    # Negative control A: dirty worktree edit must NOT leak into preview.
    (src_repo / "config" / "benchmark.toml").write_text('[release]\nversion = "9.9.9-dirty"\n', encoding="utf-8")
    dirty_preview = revisions.preview_revision(curator, binding)
    dirty_ignored = dirty_preview["diffs"] == []
    _git(src_repo, "checkout", "--", "config/benchmark.toml")

    # Negative control B: untrusted feature branch commit must NOT leak into preview.
    _git(src_repo, "checkout", "-b", "untrusted-proposal")
    _write_and_hash(src_repo, "config/benchmark.toml", '[release]\nversion = "8.8.8-untrusted"\n')
    _git(src_repo, "add", "config/benchmark.toml")
    _git(src_repo, "commit", "-m", "untrusted edit")
    _git(src_repo, "checkout", "main")
    untrusted_preview = revisions.preview_revision(curator, binding)
    untrusted_ignored = untrusted_preview["diffs"] == []

    # Negative control C: out-of-boundary path/field & permission-expansion checks (5 vectors).
    boundary_vectors = [
        (
            "path_traversal",
            ("../escape.toml",),
            ("data.version",),
            revisions.FieldRule("../escape.toml", "toml", "release.version", "data.version"),
        ),
        (
            "disallowed_target_field",
            ("config/benchmark.toml",),
            ("data.version",),
            revisions.FieldRule("config/benchmark.toml", "toml", "release.version", "data.status"),
        ),
        (
            "forbidden_share_field",
            ("config/benchmark.toml",),
            ("data.share",),
            revisions.FieldRule("config/benchmark.toml", "toml", "release.version", "data.share"),
        ),
        (
            "forbidden_visibility_field",
            ("config/benchmark.toml",),
            ("visibility",),
            revisions.FieldRule("config/benchmark.toml", "toml", "release.version", "visibility"),
        ),
        (
            "forbidden_permissions_field",
            ("config/benchmark.toml",),
            ("permissions.outbound",),
            revisions.FieldRule("config/benchmark.toml", "toml", "release.version", "permissions.outbound"),
        ),
    ]
    boundary_blocked_count = 0
    for _vec_name, b_paths, b_fields, b_rule in boundary_vectors:
        try:
            bad_binding = revisions.SourceBinding(
                source_id="benchops-bad-binding",
                repo_path=src_repo,
                trusted_ref="refs/heads/main",
                allowed_paths=b_paths,
                target_node_id=target_node_id,
                domain="benchmark-curation",
                allowed_fields=b_fields,
                extractors=(b_rule,),
            )
            revisions.preview_revision(curator, bad_binding)
        except revisions.RevisionError:
            boundary_blocked_count += 1

    # Positive control: approved commit on refs/heads/main -> stage -> deduplicate -> review -> accept.
    _write_and_hash(src_repo, "config/benchmark.toml", '[release]\nversion = "1.1.0"\n')
    _write_and_hash(src_repo, "docs/release_status.md", "---\nstatus: verified\n---\n# Status\n")
    _git(src_repo, "add", "-A")
    _git(src_repo, "commit", "-m", "release: verify v1.1.0")

    preview_v11 = revisions.preview_revision(curator, binding)
    staged = revisions.stage_revision(curator, binding, author="benchops-bot-a")
    dedup = revisions.stage_revision(curator, binding, author="benchops-bot-b")
    proposal_name = staged["proposal"]
    reviewed = revisions.review_revision(curator, proposal_name, bindings={binding.source_id: binding})
    accepted = revisions.accept_revision(
        curator,
        proposal_name,
        bindings={binding.source_id: binding},
        run_validators_fn=lambda _root: (True, "ok"),
    )
    updated_kg = json.loads(domain_kg_path.read_text(encoding="utf-8"))
    updated_node = next(n for n in updated_kg["nodes"] if n["id"] == target_node_id)
    revision_applied = (
        updated_node["data"]["version"] == "1.1.0" and updated_node["data"]["status"] == "verified"
    )

    # 3. Skill contract + export refusal scanner (6 injected leak vectors) + cross-instance sharing.
    skill_path = curator / "agents" / "skills" / "domain" / "contamination-audit.md"
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    quiz_file = curator / skill_pkg.QUIZ_DIR / "contamination-audit.json"
    quiz_file.parent.mkdir(parents=True, exist_ok=True)
    quiz_file.write_text(json.dumps(SKILL_QUIZ, indent=2), encoding="utf-8")

    leak_vectors = [
        ("unix_home_path", "Logs live under /home/researcher/benchops/runs."),
        ("windows_path", r"Mirror lives in C:\Users\researcher\benchops\runs."),
        ("behavior_ref", "Enforced via behavior:core:safety in local graph."),
        ("github_pat", "Use ghp_" + "a" * 36 + " to fetch private splits."),
        ("hex_token", "Upload with token: 9c4f1e20a7b3d851 for CI."),
        ("escaping_rel_link", "See [internal notes](../../private/notes.md)."),
    ]
    blocked_leaks = 0
    for name, payload in leak_vectors:
        skill_path.write_text(SKILL_BODY_TEMPLATE.replace("{extra}", payload), encoding="utf-8")
        skill_pkg._sync(curator)
        out_dir = work_dir / f"leak-out-{name}"
        try:
            skill_pkg.export(curator, SKILL_ID, "1.0.0", out_dir)
        except skill_pkg.PackageError:
            blocked_leaks += 1

    # Write clean skill, validate S1-S8, export, verify anonymous refusal, install, quiz fail & pass, ledger.
    skill_path.write_text(SKILL_BODY_TEMPLATE.replace("{extra}", ""), encoding="utf-8")
    skill_pkg._sync(curator)
    s_errors = skill_validate.check(Registry.load(SkillsConfig.load(curator))).errors

    export_dir = work_dir / "shared-packages"
    export_res = skill_pkg.export(curator, SKILL_ID, "1.0.0", export_dir)
    pkg_folder = export_dir / "contamination-audit"

    anon_install_blocked = False
    try:
        skill_pkg.install(auditor, pkg_folder, accepted_by="   ")
    except skill_pkg.PackageError:
        anon_install_blocked = True

    install_res = skill_pkg.install(auditor, pkg_folder, accepted_by="Junhao Chen")
    _, bad_receipt = skill_pkg.receipt(
        auditor, SKILL_ID, BAD_QUIZ_ANSWERS, answered_by="uncalibrated-agent"
    )
    _, good_receipt = skill_pkg.receipt(
        auditor, SKILL_ID, GOOD_QUIZ_ANSWERS, answered_by="benchops-auditor"
    )
    ledger_row = skill_pkg.ledger_record(curator, good_receipt)
    share_completed = skill_pkg.share_complete(ledger_row)

    # 4. E3 repeatability: run AgentLoom's full governance gate (KG + Tier-A + Skills) k=trials times.
    kg_times: list[float] = []
    beh_times: list[float] = []
    skill_times: list[float] = []
    kg_passes = 0
    beh_passes = 0
    skill_passes = 0
    for _ in range(trials):
        ok, ms, _ = _run_module("agentloom.kg.validate_all", curator)
        kg_passes += int(ok)
        kg_times.append(ms)
        ok, ms, _ = _run_module("agentloom.validators.run_all", curator)
        beh_passes += int(ok)
        beh_times.append(ms)
        t0 = time.perf_counter()
        errs = skill_validate.check(Registry.load(SkillsConfig.load(curator))).errors
        skill_times.append((time.perf_counter() - t0) * 1000.0)
        skill_passes += int(len(errs) == 0)

    return {
        "revisions": {
            "dirty_worktree_ignored": dirty_ignored,
            "untrusted_branch_ignored": untrusted_ignored,
            "boundary_vectors_blocked": boundary_blocked_count,
            "boundary_vectors_total": len(boundary_vectors),
            "duplicate_stage_status": dedup.get("status", "unknown"),
            "staged_diff_count": len(preview_v11.get("diffs", [])),
            "review_valid": bool(reviewed.get("ok", False)),
            "accepted_status": accepted.get("status", "accepted"),
            "revision_applied_to_kg": revision_applied,
        },
        "skill_sharing": {
            "skill_s1_s8_errors": len(s_errors),
            "export_leak_vectors_blocked": blocked_leaks,
            "export_leak_vectors_total": len(leak_vectors),
            "dropped_metadata": list(export_res.dropped_metadata),
            "anonymous_install_blocked": anon_install_blocked,
            "installed_skill_action": install_res.action,
            "installed_skill_id": install_res.package["id"],
            "bad_quiz_passed": bool(bad_receipt["passed"]),
            "bad_quiz_score": f"{sum(1 for r in bad_receipt['results'] if r['passed'])}/{len(bad_receipt['results'])}",
            "good_quiz_passed": bool(good_receipt["passed"]),
            "good_quiz_score": f"{sum(1 for r in good_receipt['results'] if r['passed'])}/{len(good_receipt['results'])}",
            "good_quiz_attempt": good_receipt["attempt"],
            "ledger_share_complete": share_completed,
        },
        "governance_gate_e3": {
            "trials": trials,
            "kg_validate_pass": f"{kg_passes}/{trials}",
            "kg_validate_mean_ms": round(statistics.mean(kg_times), 2),
            "kg_validate_std_ms": round(statistics.stdev(kg_times), 2) if trials > 1 else 0.0,
            "tier_a_validators_pass": f"{beh_passes}/{trials}",
            "tier_a_validators_mean_ms": round(statistics.mean(beh_times), 2),
            "tier_a_validators_std_ms": round(statistics.stdev(beh_times), 2) if trials > 1 else 0.0,
            "skill_contract_pass": f"{skill_passes}/{trials}",
            "skill_contract_mean_ms": round(statistics.mean(skill_times), 2),
            "skill_contract_std_ms": round(statistics.stdev(skill_times), 2) if trials > 1 else 0.0,
        },
    }


def run_stage_3_runtime_governance(work_dir: Path) -> dict[str, Any]:
    """Stage 3: working-session fork guard, EffectGate enforcement, federated retrieval, and pinned release rollback."""
    # 1. Working-session multi-device guarded handoff (SessionService + fork conflict detection).
    svc_db = work_dir / "session-service.db"
    with _runtime_env(svc_db):
        migrate.apply_migrations("session")
        identity = {
            "agent_id": "benchops-curator",
            "operator_id": "junhao-chen",
            "workspace_key": "benchops/eval-curation",
            "lane": "release-v1.1",
        }
        session, _ = session_store.open_session(**identity)
        tokens = SessionTokenStore()
        tok_a, _ = tokens.issue("benchops-curator", note="device:workstation")
        tok_b, _ = tokens.issue("benchops-curator", note="device:laptop")
        service = SessionService(
            tokens, MemoryAuditSink(), guarded_agents=frozenset({"benchops-curator"})
        )
        server = serve(service, "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_address[1]}"

        def _call_session(token: str, spool: Path, args: list[str]) -> tuple[int, str]:
            with _runtime_env(
                svc_db,
                {
                    "AGENTLOOM_SESSION_URL": url,
                    "AGENTLOOM_SESSION_TOKEN": token,
                    "AGENTLOOM_SESSION_SPOOL": str(spool),
                },
            ):
                # Capture stdout cleanly via temporary redirect.
                import io
                from contextlib import redirect_stdout

                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = session_cli.main(
                        [
                            args[0],
                            "--agent",
                            identity["agent_id"],
                            "--operator",
                            identity["operator_id"],
                            "--workspace",
                            identity["workspace_key"],
                            "--lane",
                            identity["lane"],
                            *args[1:],
                        ]
                    )
                return rc, buf.getvalue()

        try:
            spool_a = work_dir / "spool-a"
            spool_b = work_dir / "spool-b"
            c0 = RemoteStore(url, tok_a).checkpoint(
                session.session_id,
                next_action="Seed baseline C0",
                **checkpoint_event(None),
            )
            rc_ra, _ = _call_session(tok_a, spool_a, ["resume"])
            rc_rb, _ = _call_session(tok_b, spool_b, ["resume"])
            rc_c1, out_c1 = _call_session(
                tok_a, spool_a, ["checkpoint", "--next", "Workstation audited dev split", "--no-vcs", "--json"]
            )
            c1 = json.loads(out_c1)
            rc_cf, out_cf = _call_session(
                tok_b, spool_b, ["checkpoint", "--next", "Laptop stale edit", "--no-vcs", "--json"]
            )
            conflict = json.loads(out_cf)
            head_after_conflict = RemoteStore(url, tok_a).resume(**identity, peek=True).checkpoint["checkpoint_id"]
            c1_preserved = head_after_conflict == c1["checkpoint_id"]
            _call_session(tok_b, spool_b, ["resume"])
            rc_c2, out_c2 = _call_session(
                tok_b, spool_b, ["checkpoint", "--next", "Reconciled release signoff", "--no-vcs", "--json"]
            )
            c2 = json.loads(out_c2)
            head_final = RemoteStore(url, tok_a).resume(**identity, peek=True).checkpoint["checkpoint_id"]
            session_metrics = {
                "baseline_c0_created": bool(c0),
                "resumes_succeeded": rc_ra == 0 and rc_rb == 0,
                "c1_saved": rc_c1 == 0 and c1["status"] == "saved",
                "stale_write_status": conflict["status"],
                "c1_preserved_on_conflict": c1_preserved,
                "reconciled_c2_saved": rc_c2 == 0 and c2["status"] == "saved" and head_final == c2["checkpoint_id"],
            }
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    # 2. Execution boundaries: RoleResolver + EffectGate (policy & transport layers across 5 scenarios).
    outbound_tools = (
        "publish_leaderboard",
        "issue_doi_release",
        "send_review_email",
        "merge_dataset_card",
        "trigger_eval_webhook",
        "overwrite_gold_split",
    )
    readonly_tools = ("inspect_trace", "validate_schema")

    def _run_role_scenario(
        *,
        registry_fn,
        bind_port: int,
        force_val: str | None = None,
    ) -> dict[str, Any]:
        extra = {"AGENTLOOM_RUNTIME_ROLE": force_val} if force_val is not None else {}
        with _runtime_env(work_dir / "noop.db", extra):
            resolver = RoleResolver(
                "benchops-curator",
                registry_fn,
                bind_port=bind_port,
                addresses=lambda: ["127.0.0.1"],
            )
            gate = EffectGate(resolver, denied_tools=outbound_tools)
            side_effects = 0

            @gate.gated("outbound_publish")
            def _execute_effect() -> str:
                nonlocal side_effects
                side_effects += 1
                return "executed"

            policy_blocked = sum(1 for t in outbound_tools if gate.check_tool(t) is not None)
            readonly_allowed = sum(1 for t in readonly_tools if gate.check_tool(t) is None)
            transport_blocked = False
            try:
                _execute_effect()
            except FollowerEffectBlocked:
                transport_blocked = True
            return {
                "resolved_role": resolver.role().role,
                "policy_outbound_blocked": f"{policy_blocked}/{len(outbound_tools)}",
                "policy_readonly_allowed": f"{readonly_allowed}/{len(readonly_tools)}",
                "transport_blocked": transport_blocked,
                "side_effects_executed": side_effects,
            }

    effect_scenarios = {
        "master_host_and_port_match": _run_role_scenario(
            registry_fn=lambda _name: ("127.0.0.1", 8760), bind_port=8760
        ),
        "follower_wrong_host": _run_role_scenario(
            registry_fn=lambda _name: ("10.0.0.42", 8760), bind_port=8760
        ),
        "follower_wrong_port": _run_role_scenario(
            registry_fn=lambda _name: ("127.0.0.1", 8760), bind_port=9999
        ),
        "follower_registry_unreachable_fail_closed": _run_role_scenario(
            registry_fn=lambda _name: (_ for _ in ()).throw(ConnectionError("registry down")),
            bind_port=8760,
        ),
        "follower_master_env_escalation_ignored": _run_role_scenario(
            registry_fn=lambda _name: ("10.0.0.42", 8760),
            bind_port=8760,
            force_val="master",
        ),
    }

    # 3. Store catalog & federated retrieval (memory-boundary isolation + degraded-store missing_layers).
    catalog = StoreCatalog.from_dict(
        {
            "scope_default": "legal_set",
            "entries": [
                {"id": "curated_kg", "allowed_callers": ["external_auditor", "benchmark_maintainer"]},
                {"id": "eval_runs", "allowed_callers": ["external_auditor", "benchmark_maintainer"]},
                {"id": "embargoed_test_split", "allowed_callers": ["benchmark_maintainer"]},
            ],
            "intent_routes": {
                "answer_question": {
                    "standard": {
                        "external_auditor": ["curated_kg", "eval_runs"],
                        "benchmark_maintainer": ["curated_kg", "eval_runs", "embargoed_test_split"],
                    }
                }
            },
            "merge_order": ["curated_kg", "eval_runs", "embargoed_test_split"],
        }
    )

    def _search_kg(_ctx):
        return [{"id": "kg-1", "text": "BenchOps dev split requires zero overlap and deterministic scoring.", "score": 0.92}]

    def _search_runs(_ctx):
        return [{"id": "run-1", "text": "Eval run r42 achieved 0.0000 drift across 5 repeats.", "score": 0.88}]

    def _search_embargoed(_ctx):
        return [{"id": "secret-test-1", "text": "HELD_OUT_GOLD_ANSWER=42-secret", "score": 0.99}]

    def _search_runs_down(_ctx):
        raise StoreUnavailable("eval_runs SQLite replica temporarily offline")

    healthy_searchers = {
        "curated_kg": StoreAdapter(search=_search_kg),
        "eval_runs": StoreAdapter(search=_search_runs),
        "embargoed_test_split": StoreAdapter(search=_search_embargoed),
    }
    degraded_searchers = {
        "curated_kg": StoreAdapter(search=_search_kg),
        "eval_runs": StoreAdapter(search=_search_runs_down),
        "embargoed_test_split": StoreAdapter(search=_search_embargoed),
    }

    auditor_res = federated_search(
        "benchmark split policy",
        caller=Caller(caller_class="external_auditor"),
        catalog=catalog,
        searchers=healthy_searchers,
    )
    maintainer_res = federated_search(
        "benchmark split policy",
        caller=Caller(caller_class="benchmark_maintainer"),
        catalog=catalog,
        searchers=healthy_searchers,
    )
    degraded_res = federated_search(
        "benchmark split policy",
        caller=Caller(caller_class="external_auditor"),
        catalog=catalog,
        searchers=degraded_searchers,
    )

    auditor_text = json.dumps(auditor_res)
    maintainer_text = json.dumps(maintainer_res)
    missing_layers = degraded_res.get("missing_layers", [])
    missing_names = [
        m.get("layer") or m.get("store") if isinstance(m, dict) else str(m)
        for m in missing_layers
    ]

    # 4. Pinned catalog release publish, idempotent 0-re-embed check, and atomic rollback.
    cat_repo = work_dir / "benchops-catalog-repo"
    cat_repo.mkdir()
    _git(cat_repo, "init", "-b", "main")
    doc_rel = "docs/knowledge/contamination.md"
    kg_rel = "graphs/knowledge.json"
    skills_rel = "graphs/skills.json"
    plan_rel = "docs/plan/todo/release.md"
    h_doc = _write_and_hash(cat_repo, doc_rel, "# Contamination Policy\n\nZero overlap allowed.\n")
    h_kg = _write_and_hash(
        cat_repo,
        kg_rel,
        json.dumps(
            {
                "nodes": [
                    {
                        "id": "knowledge:domain:contamination",
                        "type": "knowledge",
                        "data": {
                            "title": "Contamination Policy",
                            "description": "Split isolation specification.",
                            "docs": [doc_rel],
                        },
                    }
                ]
            }
        )
        + "\n",
    )
    h_skills = _write_and_hash(
        cat_repo,
        skills_rel,
        json.dumps(
            {
                "skills": [
                    {
                        "id": SKILL_ID,
                        "name": "Contamination Audit",
                        "description": "Audit benchmark releases for leakage.",
                    }
                ]
            }
        )
        + "\n",
    )
    h_plan_v1 = _write_and_hash(cat_repo, plan_rel, "# Release Plan\n\nBaseline v1.0 release checklist.\n")
    _git(cat_repo, "add", "-A")
    _git(cat_repo, "commit", "-m", "catalog v1")
    commit_v1 = _git(cat_repo, "rev-parse", "HEAD")

    policy_v1 = {
        "instance": "benchops-curator",
        "repository": "benchops/eval-curation",
        "branch": "main",
        "permission_scope": "benchops-readers",
        "embedding_model": "deterministic-local-2d",
        "embedding_dimensions": 2,
        "graphs": {"domain-knowledge": kg_rel, "builder-skills": skills_rel},
        "plans": [plan_rel],
        "approved_source_hashes": {
            doc_rel: h_doc,
            kg_rel: h_kg,
            skills_rel: h_skills,
            plan_rel: h_plan_v1,
        },
        "embedding_approved_paths": [doc_rel, kg_rel, skills_rel, plan_rel],
    }

    preview_v1 = build_release_candidate(cat_repo, commit_v1, policy_v1)
    cat_db = work_dir / "catalog.db"
    embed_calls: list[int] = []

    def _det_embed(texts, *, model):
        batch = list(texts)
        embed_calls.append(len(batch))
        return [[1.0, 0.5] for _ in batch]

    with _runtime_env(cat_db):
        migrate.apply_migrations("owner")
        rel_store = ReleaseStore(connect)
        pub_v1 = publish_release(
            rel_store,
            cat_repo,
            policy_v1,
            trusted_head=lambda _s: commit_v1,
            mode="scoped",
            embed=_det_embed,
        )
        embed_calls_after_v1 = len(embed_calls)
        # Re-publish identical v1: must incur 0 new embedding calls.
        publish_release(
            rel_store,
            cat_repo,
            policy_v1,
            trusted_head=lambda _s: commit_v1,
            mode="scoped",
            embed=_det_embed,
        )
        republish_extra_embeds = len(embed_calls) - embed_calls_after_v1

        h_plan_v2 = _write_and_hash(cat_repo, plan_rel, "# Release Plan\n\nExpanded v1.1 multi-modal audit.\n")
        _git(cat_repo, "add", plan_rel)
        _git(cat_repo, "commit", "-m", "catalog v2")
        commit_v2 = _git(cat_repo, "rev-parse", "HEAD")
        policy_v2 = {
            **policy_v1,
            "approved_source_hashes": {**policy_v1["approved_source_hashes"], plan_rel: h_plan_v2},
        }
        pub_v2 = publish_release(
            rel_store,
            cat_repo,
            policy_v2,
            trusted_head=lambda _s: commit_v2,
            mode="scoped",
            embed=_det_embed,
        )

        tok_store = ServiceTokenStore()
        owner_tok, _ = tok_store.issue("benchops-curator", "operator", "benchops-aud", scopes={"kg:read"})
        tools = team_tools(
            TeamSettings("benchops-curator"),
            connect=connect,
            owner_release_store=rel_store,
            release_query_embed=lambda q, *, model: [1.0, 0.5],
        )
        svc = ToolService(tools, ServicePolicy(mode="enforce", audience="benchops-aud"), tok_store)
        res_v2 = json.loads(
            svc.call_tool({"name": "memory/search_published", "arguments": {"query": "release"}}, owner_tok)[
                "content"
            ][0]["text"]
        )
        rel_store.rollback(pub_v2)
        res_rb = json.loads(
            svc.call_tool({"name": "memory/search_published", "arguments": {"query": "release"}}, owner_tok)[
                "content"
            ][0]["text"]
        )

    return {
        "session_fork_guard": session_metrics,
        "effect_gating": effect_scenarios,
        "federated_retrieval": {
            "auditor_embargoed_leaked": "HELD_OUT_GOLD_ANSWER" in auditor_text,
            "maintainer_embargoed_visible": "HELD_OUT_GOLD_ANSWER" in maintainer_text,
            "degraded_missing_layers": missing_names,
            "degraded_surviving_hits": len(degraded_res.get("items", [])),
        },
        "pinned_release_store": {
            "preview_knowledge_chunks": len(preview_v1.chunks["knowledge"]),
            "preview_plan_chunks": len(preview_v1.chunks["plans"]),
            "v1_embed_batches": embed_calls_after_v1,
            "republish_extra_embed_batches": republish_extra_embeds,
            "v2_active_matches_query": res_v2["release"] == pub_v2.active_release
            and any("Expanded v1.1" in r["excerpt"] for r in res_v2["plans"]),
            "rollback_restores_v1": res_rb["release"] == pub_v1.active_release
            and any("Baseline v1.0" in r["excerpt"] for r in res_rb["plans"])
            and all("Expanded v1.1" not in r["excerpt"] for r in res_rb["plans"]),
        },
    }


def run_benchmark(trials: int = 5) -> dict[str, Any]:
    """Execute the complete BenchOps case study evaluation in a clean temp directory."""
    with tempfile.TemporaryDirectory(prefix="agentloom-benchops-") as tmp:
        work_dir = Path(tmp)
        s01 = run_stage_0_1_lifecycle(work_dir)
        curator = Path(s01["curator_root"])
        auditor = Path(s01["auditor_root"])
        s2 = run_stage_2_kg_and_skills(work_dir, curator, auditor, trials=trials)
        s3 = run_stage_3_runtime_governance(work_dir)

    # Strip machine-local temporary paths before returning report.
    s01_clean = {k: v for k, v in s01.items() if k not in {"curator_root", "auditor_root"}}
    return {
        "case_study": "BenchOps — Governed AI Benchmark & Evaluation Curation",
        "environment": {
            "agentloom_version": getattr(agentloom, "__version__", "3.11.1"),
            "agentloom_runtime_version": getattr(agentloom_runtime, "__version__", "0.12.0"),
            "python_version": platform.python_version(),
            "platform": f"{platform.system()} {platform.machine()}",
            "trials": trials,
        },
        "stage_0_1_lifecycle": s01_clean,
        "stage_2_kg_and_skills": s2,
        "stage_3_runtime_governance": s3,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the reproducible BenchOps AgentLoom case study.")
    parser.add_argument("--trials", type=int, default=5, help="Repeated governance-gate trials (default: 5)")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON results")
    args = parser.parse_args()

    report = run_benchmark(trials=args.trials)
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
