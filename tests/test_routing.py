"""Synthetic tests for pure workspace-to-instance routing and explanation (D1)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from agentloom import cli, routing


def _git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def _init_repo(path: Path, remote: str | None = None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.name", "Synthetic")
    _git(path, "config", "user.email", "fixture")
    (path / "README.md").write_text("# Synthetic\n", encoding="utf-8")
    _git(path, "add", "README.md")
    _git(path, "commit", "-qm", "init")
    if remote:
        _git(path, "remote", "add", "origin", remote)
    return path


def _write_registry(path: Path, text: str) -> routing.Registry:
    path.write_text(text, encoding="utf-8")
    return routing.load_registry(path)


def test_normalize_remote_strips_scheme_credentials_port_and_git_suffix():
    host = "Example.Invalid"
    https_url = "https://token:secret" + "@" + f"{host}:8443/org/repo.git"
    ssh_url = "git" + "@" + f"{host}:org/repo.git"
    assert routing.normalize_remote(https_url) == "example.invalid/org/repo"
    assert routing.normalize_remote(ssh_url) == "example.invalid/org/repo"
    assert routing.normalize_remote(None) is None


def test_remote_root_matches_separate_clones_and_linked_worktree(tmp_path):
    inst_repo = _init_repo(tmp_path / "inst", "https://example.invalid/org/inst.git")
    proj_a = _init_repo(tmp_path / "clone-a", "https://example.invalid/org/proj.git")
    proj_b = _init_repo(tmp_path / "clone-b", "git" + "@" + "example.invalid:org/proj.git")
    wt = tmp_path / "proj-worktree"
    _git(proj_a, "worktree", "add", "-q", "-b", "feat", str(wt))

    reg = _write_registry(
        tmp_path / "instances.toml",
        f"""
version = 1
[defaults]
unbound = "dormant"

[instances.alpha]
repo = "{inst_repo}"
workspace = "example.invalid/org/inst"
domains = ["instance", "research"]
domain_policy = "isolate"

[[roots]]
remote = "example.invalid/org/proj"
instance = "alpha"
domain = "research"
""",
    )
    for target in (proj_a, proj_b, wt):
        res = routing.resolve(target, reg)
        assert res.mode == "active"
        assert res.instance == "alpha" and res.domain == "research"
        assert res.session_workspace == "example.invalid/org/inst"
        assert res.cwd_workspace == "example.invalid/org/proj"
        assert any("session workspace must be pinned" in w for w in res.warnings)
    assert routing.resolve(wt, reg).worktree_of == str(proj_a.resolve())


def test_symlink_alias_and_remote_root_beating_catch_all_parent(tmp_path):
    inst_repo = _init_repo(tmp_path / "inst", "https://example.invalid/org/inst.git")
    parent = tmp_path / "workspace"
    proj = _init_repo(parent / "proj", "https://example.invalid/org/proj.git")
    alias = tmp_path / "proj-alias"
    alias.symlink_to(proj)

    reg = _write_registry(
        tmp_path / "instances.toml",
        f"""
version = 1
[defaults]
unbound = "dormant"

[instances.alpha]
repo = "{inst_repo}"
workspace = "example.invalid/org/inst"
domains = ["general", "biz"]
domain_policy = "label"

[[roots]]
path = "{parent}"
instance = "alpha"
domain = "general"

[[roots]]
remote = "example.invalid/org/proj"
instance = "alpha"
domain = "biz"
""",
    )
    r_real = routing.resolve(proj, reg)
    r_alias = routing.resolve(alias, reg)
    assert r_real.domain == "biz" and r_alias.domain == "biz"
    assert r_real.path == r_alias.path
    assert str(parent) in r_real.shadowed_roots


def test_conflicts_and_exclusions_fail_closed_to_dormant(tmp_path):
    inst_repo = _init_repo(tmp_path / "inst", "https://example.invalid/org/inst.git")
    dup_dir = tmp_path / "dup"
    dup_dir.mkdir()
    mismatch = _init_repo(tmp_path / "mismatch", "https://example.invalid/org/actual.git")
    excluded_dir = _init_repo(tmp_path / "parent" / "partner", "https://example.invalid/org/partner.git")

    reg = _write_registry(
        tmp_path / "instances.toml",
        f"""
version = 1
[defaults]
unbound = "dormant"

[instances.alpha]
repo = "{inst_repo}"
workspace = "example.invalid/org/inst"
domains = ["general", "biz"]
domain_policy = "isolate"

[[roots]]
path = "{dup_dir}"
instance = "alpha"
domain = "general"

[[roots]]
path = "{dup_dir}"
instance = "alpha"
domain = "biz"

[[roots]]
path = "{mismatch}"
remote = "example.invalid/org/expected"
instance = "alpha"
domain = "biz"

[[roots]]
path = "{tmp_path / 'parent'}"
instance = "alpha"
domain = "general"

[[roots]]
remote = "example.invalid/org/partner"
exclude = true
note = "partner checkout"
""",
    )
    r_dup = routing.resolve(dup_dir, reg)
    assert r_dup.mode == "dormant" and r_dup.reason.startswith("conflict:")

    r_mis = routing.resolve(mismatch, reg)
    assert r_mis.mode == "dormant" and r_mis.reason.startswith("conflict:")

    r_exc = routing.resolve(excluded_dir, reg)
    assert r_exc.mode == "dormant" and r_exc.reason.startswith("excluded:")


def test_multi_root_domain_policy_isolate_vs_label_and_cross_instance(tmp_path):
    inst_a = _init_repo(tmp_path / "inst-a", "https://example.invalid/org/inst-a.git")
    inst_b = _init_repo(tmp_path / "inst-b", "https://example.invalid/org/inst-b.git")
    d_biz = tmp_path / "d-biz"
    d_res = tmp_path / "d-res"
    d_b = tmp_path / "d-b"
    d_unb = tmp_path / "d-unbound"
    for p in (d_biz, d_res, d_b, d_unb):
        p.mkdir()

    def make_reg(policy: str) -> routing.Registry:
        return _write_registry(
            tmp_path / f"reg-{policy}.toml",
            f"""
version = 1
[defaults]
unbound = "dormant"

[instances.alpha]
repo = "{inst_a}"
workspace = "example.invalid/org/inst-a"
domains = ["biz", "research"]
domain_policy = "{policy}"

[instances.beta]
repo = "{inst_b}"
workspace = "example.invalid/org/inst-b"
domains = ["ops"]
domain_policy = "isolate"

[[roots]]
path = "{d_biz}"
instance = "alpha"
domain = "biz"
mode = "active"

[[roots]]
path = "{d_res}"
instance = "alpha"
domain = "research"
mode = "incognito"

[[roots]]
path = "{d_b}"
instance = "beta"
domain = "ops"
""",
        )

    iso_reg = make_reg("isolate")
    mode_iso, _, why_iso = routing.resolve_many([d_biz, d_res], iso_reg)
    assert mode_iso == "dormant" and "isolated domains" in why_iso

    lbl_reg = make_reg("label")
    mode_lbl, _, why_lbl = routing.resolve_many([d_biz, d_res], lbl_reg)
    assert mode_lbl == "incognito" and "labels only" in why_lbl

    mode_cross, _, _ = routing.resolve_many([d_biz, d_b], lbl_reg)
    assert mode_cross == "dormant"

    mode_unb, _, _ = routing.resolve_many([d_biz, d_unb], lbl_reg)
    assert mode_unb == "dormant"


def test_cli_route_status_flags_tracked_targets_without_polluting_project_git(tmp_path, capsys):
    inst_repo = _init_repo(tmp_path / "inst", "https://example.invalid/org/inst.git")
    proj = _init_repo(tmp_path / "proj", "https://example.invalid/org/proj.git")
    (proj / "AGENTS.md").write_text("# tracked project file\n", encoding="utf-8")
    _git(proj, "add", "AGENTS.md")
    _git(proj, "commit", "-qm", "track agents")
    before_status = _git(proj, "status", "--porcelain")
    assert before_status == ""

    reg_path = tmp_path / "instances.toml"
    _write_registry(
        reg_path,
        f"""
version = 1
[defaults]
unbound = "dormant"

[instances.alpha]
repo = "{inst_repo}"
workspace = "example.invalid/org/inst"
domains = ["instance", "biz"]
domain_policy = "isolate"

[[roots]]
remote = "example.invalid/org/proj"
instance = "alpha"
domain = "biz"
""",
    )
    rc = cli.main(["route", "status", str(proj), "--registry", str(reg_path), "--session-mode", "incognito", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["routed_mode"] == "active"
    assert data["effective_mode"] == "incognito"
    assert data["roots"][0]["session_workspace"] == "example.invalid/org/inst"
    assert data["roots"][0]["tracked_router_targets"] == ["AGENTS.md"]
    # Project git stays completely untouched
    assert _git(proj, "status", "--porcelain") == ""
