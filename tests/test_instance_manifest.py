"""Instance manifest (.agentloom/instance.json): schema, graph names, adopt, root discovery."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import agentloom
from agentloom import cli
from agentloom.instance import (
    CANONICAL_KG_FILES,
    ManifestError,
    find_manifest,
    kg_dir_for,
    kg_files_for,
    load_manifest,
    validate_manifest,
)

SRC = Path(agentloom.__file__).resolve().parents[1]


def _graph(path: Path, graph_type: str, key: str) -> None:
    path.write_text(json.dumps({"graphType": graph_type, key: []}), encoding="utf-8")


def _repo(tmp_path: Path, *, legacy: bool = False) -> Path:
    kg = tmp_path / "agents" / "knowledge-graphs"
    kg.mkdir(parents=True)
    for name, fname in CANONICAL_KG_FILES.items():
        if name == "domain-knowledge":
            continue  # this instance has no domain-knowledge graph
        if legacy and name == "domain-behaviors":
            fname = "domain-behaviors.json"
        _graph(kg / fname, name.split("-")[-1], "nodes")
    _graph(kg / "domain-docs-graph.json", "knowledge", "documents")
    (kg / "domain-docs-graph.backup_20260101.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".env").write_text("AGENTLOOM_AGENT_ID=demo-agent\n", encoding="utf-8")
    (tmp_path / "agents" / "skills" / "data-operations").mkdir(parents=True)
    (tmp_path / ".agentloom").mkdir()
    (tmp_path / ".agentloom" / "hostrules.json").write_text(json.dumps({
        "source": "agents/BOOT.md",
        "targets": [{"path": "AGENTS.md"}, {"path": ".cursor/rules/boot.mdc"}],
    }), encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("generated\n", encoding="utf-8")
    return tmp_path


def test_a_minimal_manifest_is_valid():
    validate_manifest({"schema_version": 1, "instance": {"id": "x"}})


@pytest.mark.parametrize("body, fragment", [
    ({"schema_version": 2, "instance": {"id": "x"}}, "schema_version"),
    ({"schema_version": 1}, "instance"),
    ({"schema_version": 1, "instance": {"id": "Has Spaces"}}, "instance/id"),
    ({"schema_version": 1, "instance": {"id": "x"}, "kg": {"files": {"domain-skills": 3}}}, "kg/files"),
    ({"schema_version": 1, "instance": {"id": "x"}, "surprise": True}, "surprise"),
    ({"schema_version": 1, "instance": {"id": "x"},
      "managed_files": {"AGENTS.md": {"owner": "framework", "sha256": "abc"}}}, "managed_files"),
])
def test_an_invalid_manifest_is_refused_with_every_reason(body, fragment):
    with pytest.raises(ManifestError, match=fragment):
        validate_manifest(body)


def test_comment_keys_are_allowed():
    validate_manifest({"schema_version": 1, "instance": {"id": "x"}, "_comment": "why"})


def test_graph_names_are_canonical_unless_overridden():
    assert kg_files_for(None) == CANONICAL_KG_FILES
    files = kg_files_for({"kg": {"files": {"domain-behaviors": "domain-behaviors.json",
                                           "domain-knowledge": None, "domain-docs": "d.json"}}})
    assert files["domain-behaviors"] == "domain-behaviors.json"
    assert files["domain-knowledge"] is None
    assert files["domain-docs"] == "d.json"
    assert files["builder-skills"] == CANONICAL_KG_FILES["builder-skills"]


def test_kg_dir_is_relative_to_the_root(tmp_path):
    assert kg_dir_for(tmp_path, None) == (tmp_path / "agents" / "knowledge-graphs").resolve()
    assert kg_dir_for(tmp_path, {"kg": {"dir": "models/kg"}}) == (tmp_path / "models" / "kg").resolve()


def test_find_manifest_walks_up(tmp_path):
    (tmp_path / ".agentloom").mkdir()
    (tmp_path / ".agentloom" / "instance.json").write_text("{}", encoding="utf-8")
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_manifest(deep) == tmp_path / ".agentloom" / "instance.json"


def test_adopt_describes_legacy_names_absent_and_extra_graphs(tmp_path):
    root = _repo(tmp_path, legacy=True)
    manifest = cli.build_manifest(root, instance_id=None, name=None, domain=None)
    assert manifest["instance"]["id"] == "demo-agent", "taken from AGENTLOOM_AGENT_ID in .env"
    assert manifest["kg"]["files"] == {
        "domain-knowledge": None,
        "domain-behaviors": "domain-behaviors.json",
        "domain-docs": "domain-docs-graph.json",
    }, "backup files are not graphs"
    assert manifest["skills"] == {"dir": "agents/skills", "folder_is": "category"}
    assert manifest["hosts"] == ["agents-md", "cursor"]
    assert list(manifest["managed_files"]) == ["AGENTS.md"], "only targets that exist are recorded"
    assert len(manifest["managed_files"]["AGENTS.md"]["sha256"]) == 64


def test_adopt_needs_no_overrides_for_a_canonical_repo(tmp_path):
    root = _repo(tmp_path)
    manifest = cli.build_manifest(root, instance_id="x", name=None, domain=None)
    assert manifest["kg"]["files"] == {"domain-knowledge": None, "domain-docs": "domain-docs-graph.json"}


def test_adopt_dry_run_writes_nothing_and_write_refuses_to_replace(tmp_path, capsys):
    root = _repo(tmp_path)
    target = root / ".agentloom" / "instance.json"
    assert cli.main(["adopt", "--root", str(root)]) == 0
    assert not target.exists()
    assert cli.main(["adopt", "--root", str(root), "--write"]) == 0
    assert load_manifest(root)["instance"]["id"] == "demo-agent"
    assert cli.main(["adopt", "--root", str(root), "--write"]) == 2, "existing manifest needs --force"
    assert cli.main(["adopt", "--root", str(root), "--write", "--force", "--id", "renamed"]) == 0
    assert load_manifest(root)["instance"]["id"] == "renamed"


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    env.pop("AGENTLOOM_REPO_ROOT", None)
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True)


def test_tools_run_inside_an_instance_check_that_instance(tmp_path):
    root = _repo(tmp_path, legacy=True)
    assert cli.main(["adopt", "--root", str(root), "--write"]) == 0
    sub = root / "agents"
    shown = _run(["-m", "agentloom.cli", "show"], cwd=sub)
    assert shown.returncode == 0, shown.stderr
    assert f"instance root : {root.resolve()}  (found by: manifest)" in shown.stdout
    assert "domain-knowledge   absent (declared null)" in shown.stdout
    schemas = _run(["-m", "agentloom.kg.validate_schemas"], cwd=sub)
    assert "domain-behaviors.json" in schemas.stdout, "the legacy file name is the one checked"
    assert "domain-knowledge" not in schemas.stdout, "an absent graph is skipped, not reported missing"
