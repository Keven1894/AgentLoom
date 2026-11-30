"""Tests for agentloom.skills: the skill contract, registry invariants S1-S8, and sync."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentloom import REPO_ROOT
from agentloom.skills import sync as skill_sync
from agentloom.skills import validate as skill_validate
from agentloom.skills.cli import main as cli_main
from agentloom.skills.config import SkillsConfig
from agentloom.skills.registry import Registry

SKILL = """---
name: {name}
description: {desc}
metadata:
  id: skill:{role}:{name}
  category: tools
  status: production
  audience: builder
{extra}---

# Skill: {title}

Body.
"""


def write_skill(root: Path, role: str, name: str, *, desc="Do a thing. Use when a thing is needed.",
                folder: str | None = None, extra: str = "", title: str | None = None) -> Path:
    p = root / "agents" / "skills" / (folder or role) / f"skill-{name}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(SKILL.format(name=name, desc=desc, role=role, extra=extra, title=title or name.title()),
                 encoding="utf-8")
    return p


def write_graph(root: Path, role: str, nodes: list[dict]) -> Path:
    p = root / "agents" / "knowledge-graphs" / f"{role}-skills-graph.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"graphType": "skills", "role": role,
            "skills": [{"id": f"skill:{role}:root", "type": "root", "name": "root"}] + nodes}
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return p


def node(role: str, name: str, **kw) -> dict:
    n = {"id": f"skill:{role}:{name}", "type": "skill", "path": f"agents/skills/{role}/skill-{name}.md",
         "parent": f"skill:{role}:root", "links": {}}
    n.update(kw)
    return n


def errors(root: Path) -> list[tuple[str, str]]:
    return skill_validate.check(Registry.load(SkillsConfig.load(root))).errors


def invariants(root: Path) -> set[str]:
    return {inv for inv, _ in errors(root)}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A clean two-role repository, synced so every invariant holds."""
    write_skill(tmp_path, "builder", "propose-node")
    write_graph(tmp_path, "builder", [node("builder", "propose-node")])
    write_graph(tmp_path, "domain", [])
    reg = Registry.load(SkillsConfig.load(tmp_path))
    skill_sync.apply(reg, skill_sync.plan(reg))
    return tmp_path


def test_clean_repo_has_no_violations(repo):
    assert errors(repo) == []


def test_s1_missing_frontmatter(repo):
    (repo / "agents/skills/builder/skill-bare.md").write_text("# Bare\n", encoding="utf-8")
    assert "S1" in invariants(repo)


def test_s2_name_not_kebab_and_duplicate(repo):
    write_skill(repo, "builder", "Bad_Name")
    assert "S2" in invariants(repo)
    other = repo / "agents/skills/builder/skill-copy.md"
    other.write_text((repo / "agents/skills/builder/skill-propose-node.md").read_text(encoding="utf-8"),
                     encoding="utf-8")
    assert any("used by 2 files" in m for _, m in errors(repo))


def test_s2_description_too_long(repo):
    write_skill(repo, "builder", "wordy", desc="x" * 1100)
    assert any("description longer" in m for _, m in errors(repo))


def test_s3_folder_must_equal_role(repo):
    write_skill(repo, "builder", "misplaced", folder="domain")
    assert "S3" in invariants(repo)


def test_s3_folder_is_category(tmp_path):
    (tmp_path / ".agentloom").mkdir()
    (tmp_path / ".agentloom/skills.json").write_text(json.dumps({"folder_is": "category"}), encoding="utf-8")
    write_skill(tmp_path, "builder", "x", folder="tools")
    write_graph(tmp_path, "builder", [node("builder", "x", path="agents/skills/tools/skill-x.md")])
    write_graph(tmp_path, "domain", [])
    reg = Registry.load(SkillsConfig.load(tmp_path))
    skill_sync.apply(reg, skill_sync.plan(reg))
    assert errors(tmp_path) == []


def test_s4_id_without_node_is_reported_and_sync_creates_it(repo):
    write_skill(repo, "builder", "new-skill")
    assert "S8" in invariants(repo)  # no node yet: sync would create it
    reg = Registry.load(SkillsConfig.load(repo))
    pl = skill_sync.plan(reg)
    assert [n["id"] for _, n in pl.node_creates] == ["skill:builder:new-skill"]
    skill_sync.apply(reg, pl)
    assert errors(repo) == []
    g = json.loads((repo / "agents/knowledge-graphs/builder-skills-graph.json").read_text(encoding="utf-8"))
    created = next(n for n in g["skills"] if n["id"] == "skill:builder:new-skill")
    assert created["parent"] == "skill:builder:root" and created["status"] == "production"


def test_s4_node_path_mismatch(repo):
    g = repo / "agents/knowledge-graphs/builder-skills-graph.json"
    data = json.loads(g.read_text(encoding="utf-8"))
    data["skills"][1]["path"] = "agents/skills/builder/elsewhere.md"
    g.write_text(json.dumps(data), encoding="utf-8")
    assert {"S4", "S5"} <= invariants(repo)


def test_s5_missing_capability(repo):
    write_skill(repo, "builder", "runs-code", extra="  capabilities:\n  - src/missing.py\n")
    reg = Registry.load(SkillsConfig.load(repo))
    skill_sync.apply(reg, skill_sync.plan(reg))
    assert any("capability 'src/missing.py'" in m for _, m in errors(repo))


def test_s6_pointers_generated_and_drift_detected(repo):
    (repo / ".agentloom").mkdir()
    (repo / ".agentloom/skills.json").write_text(json.dumps({"pointer_dirs": [".cursor/skills"]}),
                                                  encoding="utf-8")
    write_skill(repo, "builder", "activated", extra="  host_activation: true\n")
    reg = Registry.load(SkillsConfig.load(repo))
    skill_sync.apply(reg, skill_sync.plan(reg))
    ptr = repo / ".cursor/skills/activated/SKILL.md"
    assert ptr.is_file() and "agents/skills/builder/skill-activated.md" in ptr.read_text(encoding="utf-8")
    assert len(ptr.read_text(encoding="utf-8").splitlines()) <= 25
    assert errors(repo) == []
    ptr.write_text(ptr.read_text(encoding="utf-8") + "hand edit\n", encoding="utf-8")
    assert "S6" in invariants(repo)


def test_s6_stale_generated_pointer_removed_but_hand_made_kept(repo):
    (repo / ".agentloom").mkdir()
    (repo / ".agentloom/skills.json").write_text(json.dumps({"pointer_dirs": [".cursor/skills"]}),
                                                  encoding="utf-8")
    write_skill(repo, "builder", "gone", extra="  host_activation: true\n")
    reg = Registry.load(SkillsConfig.load(repo))
    skill_sync.apply(reg, skill_sync.plan(reg))
    hand = repo / ".cursor/skills/hand-made/SKILL.md"
    hand.parent.mkdir(parents=True)
    hand.write_text("---\nname: hand-made\ndescription: mine\n---\n", encoding="utf-8")
    write_skill(repo, "builder", "gone")  # activation switched off
    reg = Registry.load(SkillsConfig.load(repo))
    pl = skill_sync.plan(reg)
    assert [p.parent.name for p in pl.pointer_removes] == ["gone"]
    skill_sync.apply(reg, pl)
    assert not (repo / ".cursor/skills/gone").exists() and hand.is_file()


def test_s7_duplicate_id_and_bad_type(repo):
    g = repo / "agents/knowledge-graphs/domain-skills-graph.json"
    data = json.loads(g.read_text(encoding="utf-8"))
    data["skills"].append(node("builder", "propose-node"))
    data["skills"].append({"id": "skill:domain:odd", "type": "mcp-tool"})
    g.write_text(json.dumps(data), encoding="utf-8")
    msgs = [m for inv, m in errors(repo) if inv == "S7"]
    assert any("used by 2 nodes" in m for m in msgs) and any("mcp-tool" in m for m in msgs)


def test_s8_node_drift_and_cli_check(repo, capsys):
    p = repo / "agents/skills/builder/skill-propose-node.md"
    p.write_text(p.read_text(encoding="utf-8").replace("Do a thing.", "Do another thing."), encoding="utf-8")
    assert "S8" in invariants(repo)
    assert cli_main(["sync", "--check", "--root", str(repo)]) == 1
    assert cli_main(["sync", "--root", str(repo)]) == 0
    assert cli_main(["sync", "--check", "--root", str(repo)]) == 0
    assert cli_main(["validate", "--root", str(repo)]) == 0


def test_unknown_config_key_is_a_configuration_error(tmp_path):
    (tmp_path / ".agentloom").mkdir()
    (tmp_path / ".agentloom/skills.json").write_text(json.dumps({"skils_dir": "x"}), encoding="utf-8")
    assert cli_main(["validate", "--root", str(tmp_path)]) == 2


def test_this_repository_validates():
    """AgentLoom's own skills are the reference fixtures."""
    reg = Registry.load(SkillsConfig.load(REPO_ROOT))
    assert len(reg.files) >= 6
    assert skill_validate.check(reg).errors == []
    assert skill_sync.plan(reg).empty
