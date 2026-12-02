"""Workbench W2 panels: Skills, Plans, Evaluations, Docs, and the `workbench` manifest key."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentloom import lifecycle
from agentloom.instance import MANIFEST_RELPATH, validate_manifest
from agentloom.workbench import app as wb
from agentloom.workbench import content

HDR = {wb.API_HEADER: "1"}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def instance(tmp_path_factory):
    root = tmp_path_factory.mktemp("wb2") / "hello-agent"
    lifecycle.init(root, name="Hello Agent", domain="hydrology", layer0="none", verify=False)
    _write(root / "docs/plan/todo/2026-12-01-first-plan.md", "# First plan\n\n**Status**: Draft for review\n\nSee [second](../completed/2026-11-30-second.md).\n")
    _write(root / "docs/plan/completed/2026-11-30-second.md", "# Second plan\n\nStatus: done\n")
    _write(root / "docs/evaluations/README.md", "# Evaluations\n\n| Study | Where |\n|---|---|\n| A | [report](study-a/report.md) |\n")
    _write(root / "docs/evaluations/study-a/report.md", "# Study A report\n")
    _write(root / "docs/guide.md", "# Guide\n\n![fig](figures/fig.png) [folder](sub/) [code](../src/app.py)\n")
    (root / "docs/figures").mkdir(parents=True, exist_ok=True)
    (root / "docs/figures/fig.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    _write(root / "docs/figures/drawing.svg", '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>')
    _write(root / "docs/governance/gis/governance.md", "# GIS governance\n")
    _write(root / "secrets/README.md", "# not for the workbench\n")
    _write(root / "notes.txt", "root text file\n")
    return root


def client(root: Path) -> TestClient:
    return TestClient(wb.create_app(root, port=8760), base_url="http://127.0.0.1:8760")


# --- configuration -----------------------------------------------------------------------

def test_config_defaults_and_manifest_key():
    assert content.WorkbenchConfig.from_manifest(None) == content.WorkbenchConfig()
    cfg = content.WorkbenchConfig.from_manifest({"workbench": {
        "plans_dir": "notes/plans/", "evaluations_dir": "evals", "docs_dirs": ["manual", "notes\\more"], "title": "Envita"}})
    assert (cfg.plans_dir, cfg.evaluations_dir, cfg.docs_dirs, cfg.title) == \
        ("notes/plans", "evals", ("manual", "notes/more"), "Envita")
    odd = content.WorkbenchConfig.from_manifest({"workbench": {"plans_dir": "", "docs_dirs": [], "title": "  "}})
    assert odd == content.WorkbenchConfig()


def test_the_schema_accepts_the_key_and_nothing_else_in_it():
    validate_manifest({"schema_version": 1, "instance": {"id": "x"},
                       "workbench": {"plans_dir": "p", "evaluations_dir": "e", "docs_dirs": ["d"], "title": "T"}})
    with pytest.raises(Exception):
        validate_manifest({"schema_version": 1, "instance": {"id": "x"}, "workbench": {"plan_dir": "typo"}})


def test_title_and_folders_come_from_the_manifest(tmp_path):
    root = tmp_path / "t"
    lifecycle.init(root, name="T", layer0="none", verify=False)
    manifest_path = root / MANIFEST_RELPATH
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["workbench"] = {"title": "Field Station", "plans_dir": "plans"}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    _write(root / "plans/todo/2026-01-02-a.md", "# A\n")
    c = client(root)
    o = c.get("/api/overview", headers=HDR).json()
    assert o["instance"]["title"] == "Field Station"
    assert o["workbench"]["configured"] is True and o["workbench"]["plans_dir"] == "plans"
    assert [p["path"] for p in c.get("/api/plans", headers=HDR).json()["plans"]] == ["plans/todo/2026-01-02-a.md"]


# --- the path guard ------------------------------------------------------------------------

@pytest.mark.parametrize("path", [
    "../hello-agent/docs/guide.md", "docs/../secrets/README.md", "/etc/passwd", "C:/Windows/win.ini",
    "secrets/README.md", ".agentloom/instance.json", "docs/.hidden.md", "notes.txt", "docs/guide.md\x00.png",
    "", "docs", "docs/figures/fig.png",
])
def test_doc_refuses_everything_outside_the_folders(instance, path):
    r = client(instance).get("/api/doc", params={"path": path}, headers=HDR)
    assert r.status_code == 404, path


def test_doc_reads_markdown_in_the_folders_and_at_the_root(instance):
    c = client(instance)
    d = c.get("/api/doc", params={"path": "docs/plan/todo/2026-12-01-first-plan.md"}, headers=HDR).json()
    assert d["title"] == "First plan" and "Draft for review" in d["text"]
    assert c.get("/api/doc", params={"path": "docs\\guide.md"}, headers=HDR).status_code == 200
    skill = next((instance / "agents/skills").rglob("*.md")).relative_to(instance).as_posix()
    assert c.get("/api/doc", params={"path": skill}, headers=HDR).status_code == 200
    _write(instance / "README.md", "# Root readme\n")
    assert c.get("/api/doc", params={"path": "README.md"}, headers=HDR).json()["title"] == "Root readme"


def test_a_symlink_out_of_the_folders_is_refused(instance, tmp_path):
    outside = _write(tmp_path / "outside.md", "# outside\n")
    link = instance / "docs" / "link.md"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available here")
    try:
        assert client(instance).get("/api/doc", params={"path": "docs/link.md"}, headers=HDR).status_code == 404
    finally:
        link.unlink()


def test_a_junction_out_of_the_folders_is_refused(instance, tmp_path):
    """Windows directory junctions need no special rights, unlike file symlinks."""
    winapi = pytest.importorskip("_winapi")
    if not hasattr(winapi, "CreateJunction"):
        pytest.skip("no junctions here")
    outside = tmp_path / "outside-dir"
    _write(outside / "secret.md", "# outside\n")
    junction = instance / "docs" / "junction"
    winapi.CreateJunction(str(outside), str(junction))
    try:
        assert (junction / "secret.md").is_file()
        r = client(instance).get("/api/doc", params={"path": "docs/junction/secret.md"}, headers=HDR)
        assert r.status_code == 404
    finally:
        os.rmdir(junction)


def test_large_markdown_is_not_rendered(instance, monkeypatch):
    monkeypatch.setattr(content, "MAX_MARKDOWN_BYTES", 10)
    r = client(instance).get("/api/doc", params={"path": "docs/guide.md"}, headers=HDR)
    assert r.status_code == 413 and "open it in your editor" in r.json()["error"]


def test_files_serves_images_only_and_never_runs_scripts(instance):
    c = client(instance)
    png = c.get("/files/docs/figures/fig.png")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    svg = c.get("/files/docs/figures/drawing.svg")
    assert svg.status_code == 200
    csp = svg.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "sandbox" in csp and "script-src" not in csp
    for path in ("docs/guide.md", "notes.txt", "secrets/README.md", "docs/../secrets/README.md", ".agentloom/instance.json"):
        assert c.get(f"/files/{path}").status_code == 404, path
    assert c.get("/files/docs/figures/fig.png", headers={"Host": "evil.example"}).status_code == 400


# --- panels ---------------------------------------------------------------------------------

def test_plans_from_folders(instance):
    d = client(instance).get("/api/plans", headers=HDR).json()
    assert d["source"] == "folder"
    by_path = {p["path"]: p for p in d["plans"]}
    first = by_path["docs/plan/todo/2026-12-01-first-plan.md"]
    assert (first["title"], first["date"], first["status"], first["lifecycle"]) == \
        ("First plan", "2026-12-01", "Draft for review", "todo")
    assert by_path["docs/plan/completed/2026-11-30-second.md"]["status"] == "done"
    assert [p["date"] for p in d["plans"]] == sorted((p["date"] for p in d["plans"]), reverse=True)


def test_plans_from_a_registry(tmp_path):
    root = tmp_path / "r"
    lifecycle.init(root, name="R", layer0="none", verify=False)
    _write(root / "docs/plan/todo/a.md", "# A\n")
    _write(root / "docs/plan/plan_registry.json", json.dumps({"plans": [
        {"path": "docs/plan/todo/a.md", "title": "Plan A", "date": "2026-01-01", "status": "Active",
         "lifecycle": "todo", "tags": ["x"]},
        {"path": "docs/plan/todo/a.md", "title": "duplicate chunk", "date": "2026-01-01"},
        {"path": "docs/plan/gone.md", "title": "Gone", "date": "2025-12-01", "lifecycle": "archive"},
        "not an object"]}))
    d = client(root).get("/api/plans", headers=HDR).json()
    assert d["source"] == "registry" and d["registry"] == "docs/plan/plan_registry.json"
    assert [(p["title"], p["exists"]) for p in d["plans"]] == [("Plan A", True), ("Gone", False)]


def test_a_broken_registry_falls_back_to_the_folder(tmp_path):
    root = tmp_path / "b"
    lifecycle.init(root, name="B", layer0="none", verify=False)
    _write(root / "docs/plan/todo/a.md", "# A\n")
    _write(root / "docs/plan/plan_registry.json", "{broken")
    assert client(root).get("/api/plans", headers=HDR).json()["source"] == "folder"


def test_evaluations(instance):
    d = client(instance).get("/api/evaluations", headers=HDR).json()
    assert d["readme"] == "docs/evaluations/README.md"
    assert [(r["path"], r["title"], r["folder"]) for r in d["reports"]] == \
        [("docs/evaluations/study-a/report.md", "Study A report", "study-a")]


def test_evaluations_absent(tmp_path):
    d = client(tmp_path).get("/api/evaluations", headers=HDR).json()
    assert d["exists"] is False and d["readme"] is None and d["reports"] == []


def test_docs_index_builds_in_the_background(instance):
    c = client(instance)
    d = c.get("/api/docs", headers=HDR).json()
    for _ in range(100):
        if d["state"] == "ready":
            break
        time.sleep(0.05)
        d = c.get("/api/docs", headers=HDR).json()
    assert d["state"] == "ready"
    assert "docs/guide.md" in d["files"] and not any("secrets" in f or "/." in f for f in d["files"])
    assert d["governance"] == [{"pack": "gis", "dir": "docs/governance/gis", "files": ["docs/governance/gis/governance.md"]}]
    _write(instance / "docs/new-page.md", "# New\n")
    assert "docs/new-page.md" not in c.get("/api/docs", headers=HDR).json()["files"]  # cached
    c.get("/api/docs", params={"refresh": "true"}, headers=HDR)
    for _ in range(100):
        d = c.get("/api/docs", headers=HDR).json()
        if d["state"] == "ready" and "docs/new-page.md" in d["files"]:
            break
        time.sleep(0.05)
    assert "docs/new-page.md" in d["files"]


def test_skills_of_a_fresh_instance(instance):
    d = client(instance).get("/api/skills", headers=HDR).json()
    assert d["available"] is True
    assert d["skills"] and all(s["has_file"] for s in d["skills"])
    assert d["findings"]["total"] == 0 and not any(s["problems"] for s in d["skills"])
    assert "agentloom.skills validate" in d["command"]


def test_skill_problems_are_attached_to_their_skill(tmp_path):
    root = tmp_path / "s"
    lifecycle.init(root, name="S", layer0="none", verify=False)
    _write(root / "agents/skills/domain/broken.md", "# Broken skill\n\nNo frontmatter.\n")
    graph_path = root / "agents/knowledge-graphs/domain-skills-graph.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    graph["skills"].append({"id": "skill:domain:orphan", "name": "Orphan", "type": "skill",
                            "path": "agents/skills/domain/orphan.md"})
    graph_path.write_text(json.dumps(graph), encoding="utf-8")
    d = client(root).get("/api/skills", headers=HDR).json()
    by_path = {s["path"]: s for s in d["skills"]}
    assert [p["invariant"] for p in by_path["agents/skills/domain/broken.md"]["problems"]] == ["S1"]
    orphan = next(s for s in d["skills"] if s["id"] == "skill:domain:orphan")
    assert orphan["has_file"] is False and [p["invariant"] for p in orphan["problems"]] == ["S5"]
    assert d["findings"]["total"] == 2 and d["findings"]["general"] == []


def test_skills_report_a_broken_configuration(tmp_path):
    root = tmp_path / "c"
    lifecycle.init(root, name="C", layer0="none", verify=False)
    _write(root / ".agentloom/skills.json", json.dumps({"no_such_key": 1}))
    d = client(root).get("/api/skills", headers=HDR).json()
    assert d["available"] is False and "no_such_key" in d["reason"]


def test_new_panels_are_read_only(instance):
    c = client(instance)
    before = {p.relative_to(instance).as_posix(): p.stat().st_mtime for p in instance.rglob("*")
              if p.is_file() and "__pycache__" not in p.parts}
    for path in ("/api/skills", "/api/plans", "/api/evaluations", "/api/docs"):
        assert c.get(path, headers=HDR).status_code == 200, path
        assert c.get(path).status_code == 403, path  # the API header rule covers them too
    assert c.get("/api/doc", params={"path": "docs/guide.md"}, headers=HDR).status_code == 200
    after = {p.relative_to(instance).as_posix(): p.stat().st_mtime for p in instance.rglob("*")
             if p.is_file() and "__pycache__" not in p.parts}
    assert after == before
    for method in ("POST", "PUT", "DELETE"):
        assert c.request(method, "/api/doc", params={"path": "docs/guide.md"}, headers=HDR).status_code == 405
