"""agentloom init --pack: co-agenticOS domain packs in an instance."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentloom import lifecycle, packs
from agentloom.instance import load_manifest
from agentloom.skills.contract import split_frontmatter

SKILL = """---
name: {name}
description: Do one {name} job carefully. Use when the job is needed.
metadata:
  pack: demo
  status: {status}
  generality: domain
  independence: B0
  portability: P0
---

# {title}

Follow the [pack governance](../../governance.md) and the [core rules](../../../../core/governance/README.md).
"""


def _co_agenticos(tmp_path: Path) -> Path:
    co = tmp_path / "co-agenticOS"
    pack = co / "domains" / "demo"
    (pack / "skills" / "survey").mkdir(parents=True)
    (pack / "evaluation").mkdir()
    (pack / "README.md").write_text(
        "# Demo pack\n\nSee [governance](governance.md), [the survey skill](skills/survey/SKILL.md), "
        "[the rubric](evaluation/rubric.md) and [examples](examples/README.md).\n", encoding="utf-8")
    (pack / "governance.md").write_text("# Demo governance\n\nGate: a named person approves.\n", encoding="utf-8")
    (pack / "evaluation" / "rubric.md").write_text("# Rubric\n", encoding="utf-8")
    (pack / "skills" / "survey" / "SKILL.md").write_text(
        SKILL.format(name="survey", status="seed", title="Survey"), encoding="utf-8")
    (co / "domains" / "legacy").mkdir()
    (co / "domains" / "legacy" / "abstract.md").write_text("old format\n", encoding="utf-8")
    return co


@pytest.fixture
def setup(tmp_path):
    co = _co_agenticos(tmp_path)
    root = tmp_path / "agent"
    lifecycle.init(root, name="Agent", layer0="none", verify=False, packs=("demo",), co_agenticos=co)
    return root, co


def test_pack_files_land_and_skills_are_mapped(setup):
    root, _ = setup
    for path in ("docs/governance/demo/README.md", "docs/governance/demo/governance.md",
                 "docs/governance/demo/evaluation/rubric.md", "agents/skills/domain/survey.md"):
        assert (root / path).is_file(), path
    fm, body = split_frontmatter((root / "agents/skills/domain/survey.md").read_text(encoding="utf-8"))
    assert fm["metadata"] == {
        "id": "skill:domain:survey", "category": "demo", "status": "draft", "audience": "domain",
        "pack_status": "seed", "source": "co-agenticOS/domains/demo/skills/survey",
        "generality": "domain", "independence": "B0", "portability": "P0",
    }
    assert "# Survey" in body
    manifest = load_manifest(root)
    assert [p["id"] for p in manifest["packs"]] == ["demo"]
    assert manifest["managed_files"]["agents/skills/domain/survey.md"]["generator"] == "pack:demo"
    graph = json.loads((root / "agents/knowledge-graphs/domain-skills-graph.json").read_text(encoding="utf-8"))
    assert "skill:domain:survey" in {n["id"] for n in graph["skills"]}, "skills sync gave it a node"


def test_links_point_at_the_copies_or_at_the_pack_repository(setup):
    root, _ = setup
    readme = (root / "docs/governance/demo/README.md").read_text(encoding="utf-8")
    assert "](governance.md)" in readme
    assert "](../../../agents/skills/domain/survey.md)" in readme
    assert "](evaluation/rubric.md)" in readme
    assert f"]({packs.REPO_URL}/domains/demo/examples/README.md)" in readme
    skill = (root / "agents/skills/domain/survey.md").read_text(encoding="utf-8")
    assert "](../../../docs/governance/demo/governance.md)" in skill
    assert f"]({packs.REPO_URL}/core/governance/README.md)" in skill


def test_the_skill_contract_holds(setup):
    root, _ = setup
    checks = dict((name, state) for name, state, _ in lifecycle.run_checks(root))
    assert checks["skill contract"] == "ok"


@pytest.mark.parametrize("pack, message", [("nope", "no pack 'nope'"), ("legacy", "not been restructured")])
def test_unusable_packs_are_refused_before_anything_is_written(tmp_path, pack, message):
    co = _co_agenticos(tmp_path)
    root = tmp_path / "agent"
    with pytest.raises(packs.PackError, match=message):
        lifecycle.init(root, layer0="none", verify=False, packs=(pack,), co_agenticos=co)
    assert not root.exists()


def test_a_pack_needs_a_tree_it_can_obtain(tmp_path, monkeypatch):
    """With no checkout, the release is downloaded; offline and with an empty cache there is nothing to read."""
    monkeypatch.delenv("AGENTLOOM_CO_AGENTICOS", raising=False)
    monkeypatch.setenv("AGENTLOOM_OFFLINE", "1")
    monkeypatch.setenv("AGENTLOOM_CACHE_DIR", str(tmp_path / "cache"))
    with pytest.raises(SystemExit, match="none could be obtained"):
        lifecycle.init(tmp_path / "agent", layer0="none", verify=False, packs=("demo",))
    assert not (tmp_path / "agent").exists()  # resolved before anything is written


def test_upgrade_follows_a_new_pack_version(setup):
    root, co = setup
    skills = co / "domains" / "demo" / "skills"
    (skills / "survey" / "SKILL.md").write_text(
        SKILL.format(name="survey", status="in use", title="Survey v2"), encoding="utf-8")
    (skills / "map").mkdir()
    (skills / "map" / "SKILL.md").write_text(SKILL.format(name="map", status="seed", title="Map"), encoding="utf-8")

    actions = {a.path: a.action for a in lifecycle.upgrade(root, check=True, co_agenticos=co).actions}
    assert actions["agents/skills/domain/survey.md"] == "updated"
    assert actions["agents/skills/domain/map.md"] == "created", "a skill added upstream arrives"
    lifecycle.upgrade(root, co_agenticos=co)
    fm, _ = split_frontmatter((root / "agents/skills/domain/survey.md").read_text(encoding="utf-8"))
    assert fm["metadata"]["status"] == "development"
    assert lifecycle.upgrade(root, check=True, co_agenticos=co).stale == []


def test_an_edited_pack_skill_is_never_overwritten(setup):
    root, co = setup
    mine = root / "agents/skills/domain/survey.md"
    edited = mine.read_text(encoding="utf-8") + "\n## Our field notes\n"
    mine.write_text(edited, encoding="utf-8")
    (co / "domains/demo/skills/survey/SKILL.md").write_text(
        SKILL.format(name="survey", status="established", title="Survey v3"), encoding="utf-8")
    report = lifecycle.upgrade(root, co_agenticos=co)
    assert {a.path: a.action for a in report.actions}["agents/skills/domain/survey.md"] == "conflict"
    assert mine.read_text(encoding="utf-8") == edited
    assert (root / "agents/skills/domain/survey.md.agentloom-new").is_file()


def test_without_the_checkout_packs_are_reported_not_retired(setup, monkeypatch):
    root, _ = setup
    monkeypatch.delenv("AGENTLOOM_CO_AGENTICOS", raising=False)
    report = lifecycle.upgrade(root, check=True)
    assert "not checked" in report.packs
    assert report.retired == []
