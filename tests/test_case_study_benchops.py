"""Regression test for the reproducible BenchOps case study harness."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from agentloom import lifecycle

pytestmark = pytest.mark.skipif(
    not lifecycle.runtime_available(),
    reason="agentloom-runtime is not installed",
)

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "case_studies" / "benchops_repro.py"


def _load_harness():
    spec = importlib.util.spec_from_file_location("benchops_repro", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_benchops_case_study_harness_reproduces_all_governance_invariants():
    harness = _load_harness()
    report = harness.run_benchmark(trials=2)

    s01 = report["stage_0_1_lifecycle"]
    assert s01["init_curator_checks_passed"] == s01["init_curator_checks_total"]
    assert s01["init_auditor_checks_passed"] == s01["init_auditor_checks_total"]
    assert s01["upgrade_bootstrap_action"] == "kept"
    assert s01["upgrade_bootstrap_preserved"] is True
    assert s01["upgrade_env_preserved"] is True
    assert s01["context_char_reduction_pct"] > 50.0

    rev = report["stage_2_kg_and_skills"]["revisions"]
    assert rev["dirty_worktree_ignored"] is True
    assert rev["untrusted_branch_ignored"] is True
    assert rev["boundary_vectors_blocked"] == rev["boundary_vectors_total"] == 5
    assert rev["duplicate_stage_status"] == "deduplicated"
    assert rev["staged_diff_count"] == 2
    assert rev["review_valid"] is True
    assert rev["revision_applied_to_kg"] is True

    share = report["stage_2_kg_and_skills"]["skill_sharing"]
    assert share["skill_s1_s8_errors"] == 0
    assert share["export_leak_vectors_blocked"] == share["export_leak_vectors_total"] == 6
    assert "governed_by" in share["dropped_metadata"]
    assert share["anonymous_install_blocked"] is True
    assert share["bad_quiz_passed"] is False
    assert share["bad_quiz_score"] == "0/4"
    assert share["good_quiz_passed"] is True
    assert share["good_quiz_score"] == "4/4"
    assert share["ledger_share_complete"] is True

    gate = report["stage_2_kg_and_skills"]["governance_gate_e3"]
    assert gate["kg_validate_pass"] == "2/2"
    assert gate["tier_a_validators_pass"] == "2/2"
    assert gate["skill_contract_pass"] == "2/2"

    sess = report["stage_3_runtime_governance"]["session_fork_guard"]
    assert sess["c1_saved"] is True
    assert sess["stale_write_status"] == "history_conflict"
    assert sess["c1_preserved_on_conflict"] is True
    assert sess["reconciled_c2_saved"] is True

    effects = report["stage_3_runtime_governance"]["effect_gating"]
    assert effects["master_host_and_port_match"]["resolved_role"] == "master"
    assert effects["master_host_and_port_match"]["policy_outbound_blocked"] == "0/6"
    assert effects["master_host_and_port_match"]["side_effects_executed"] == 1
    for key in (
        "follower_wrong_host",
        "follower_wrong_port",
        "follower_registry_unreachable_fail_closed",
        "follower_master_env_escalation_ignored",
    ):
        assert effects[key]["resolved_role"] == "follower"
        assert effects[key]["policy_outbound_blocked"] == "6/6"
        assert effects[key]["policy_readonly_allowed"] == "2/2"
        assert effects[key]["transport_blocked"] is True
        assert effects[key]["side_effects_executed"] == 0

    fed = report["stage_3_runtime_governance"]["federated_retrieval"]
    assert fed["auditor_embargoed_leaked"] is False
    assert fed["maintainer_embargoed_visible"] is True
    assert fed["degraded_missing_layers"] == ["eval_runs"]
    assert fed["degraded_surviving_hits"] >= 1

    rel = report["stage_3_runtime_governance"]["pinned_release_store"]
    assert rel["republish_extra_embed_batches"] == 0
    assert rel["v2_active_matches_query"] is True
    assert rel["rollback_restores_v1"] is True
