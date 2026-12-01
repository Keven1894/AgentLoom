"""Tier-A validator clinerules_must_match_system_prompt_kg_node: host rule files match their source."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import agentloom

VALIDATOR = Path(agentloom.__file__).resolve().parent / "validators" / "clinerules_must_match_system_prompt_kg_node.py"
REPO = Path(agentloom.__file__).resolve().parents[2]


def _run(root: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ, AGENTLOOM_REPO_ROOT=str(root), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(VALIDATOR)], env=env, capture_output=True,
                          text=True, encoding="utf-8")


def test_nothing_to_check_without_a_manifest(tmp_path):
    done = _run(tmp_path)
    assert done.returncode == 0 and "nothing to check" in done.stdout


def test_drift_is_caught_with_a_diff(tmp_path):
    pytest.importorskip("agentloom_runtime.hostrules")
    from agentloom_runtime.hostrules import load_manifest, sync

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "prompt.md").write_text(
        "intro\n<!-- BEGIN-PROMPT -->\nBe careful.\n<!-- END-PROMPT -->\n", encoding="utf-8")
    (tmp_path / ".agentloom").mkdir()
    manifest = tmp_path / ".agentloom" / "hostrules.json"
    manifest.write_text(json.dumps({"source": "docs/prompt.md",
                                    "targets": [{"path": "out/prompt.md", "section": "PROMPT"}]}),
                        encoding="utf-8")
    sync(load_manifest(manifest, root=tmp_path))
    assert _run(tmp_path).returncode == 0

    (tmp_path / "out" / "prompt.md").write_text("hand edit\n", encoding="utf-8")
    done = _run(tmp_path)
    assert done.returncode == 1
    assert "[VIOLATION] out/prompt.md is stale" in done.stdout and "-hand edit" in done.stdout


def test_this_repository_projects_the_builder_prompt():
    """The Cline prompt is a hostrules row whose section id equals load_system_prompt's version."""
    from agentloom.agent.kg_context import load_system_prompt

    data = json.loads((REPO / ".agentloom" / "hostrules.json").read_text(encoding="utf-8"))
    row = data["targets"][0]
    assert row["path"] == ".clinerules/01-builder-agent-prompt.md" and row["section"] == "PROMPT"
    _, version = load_system_prompt()
    generated = (REPO / ".clinerules" / "01-builder-agent-prompt.md").read_text(encoding="utf-8")
    assert f"section-sha1: {version}" in generated
