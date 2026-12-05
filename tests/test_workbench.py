"""The workbench (`agentloom ui`): safety rules, read-only behaviour, and the panels' data."""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentloom import cli, lifecycle
from agentloom.instance import load_manifest
from agentloom.workbench import app as wb
from agentloom.workbench import serve
from agentloom.workbench.graphs import load_graphs

STATIC = Path(wb.__file__).resolve().parent / "static"
HDR = {wb.API_HEADER: "1"}


@pytest.fixture(scope="module")
def instance(tmp_path_factory):
    root = tmp_path_factory.mktemp("wb") / "hello-agent"
    lifecycle.init(root, name="Hello Agent", domain="hydrology", layer0="none", verify=False)
    return root


def client(root: Path, port: int | None = 8760) -> TestClient:
    return TestClient(wb.create_app(root, port=port), base_url=f"http://127.0.0.1:{port or 8760}")


def _tree(root: Path) -> dict[str, float]:
    return {p.relative_to(root).as_posix(): p.stat().st_mtime for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


# --- rule 1: loopback only ------------------------------------------------------------

@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "::", "example.org"])
def test_a_non_loopback_bind_is_refused(host, instance, capsys):
    assert serve(instance, host=host, port=8761, open_browser=False) == 2
    assert "refusing" in capsys.readouterr().err


def test_the_cli_refuses_too(instance):
    assert cli.main(["ui", "--root", str(instance), "--host", "0.0.0.0", "--no-browser"]) == 2


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "[::1]"])
def test_loopback_binds_are_accepted(host):
    assert wb.is_loopback_bind(host)


# --- rule 2: Host header ----------------------------------------------------------------

@pytest.mark.parametrize("header,port,ok", [
    ("127.0.0.1:8760", 8760, True), ("localhost:8760", 8760, True), ("[::1]:8760", 8760, True),
    ("localhost", 8760, True), ("LOCALHOST:8760", 8760, True),
    ("127.0.0.1:9999", 8760, False), ("evil.example:8760", 8760, False), ("evil.example", None, False),
    ("127.0.0.1.evil.example", None, False), ("", None, False), ("[::2]:8760", 8760, False),
])
def test_host_rule(header, port, ok):
    assert wb.host_allowed(header, port) is ok


def test_a_foreign_host_gets_400(instance):
    c = client(instance)
    for path in ("/", "/api/overview", "/static/js/app.js"):
        r = c.get(path, headers={"Host": "evil.example:8760", **HDR})
        assert r.status_code == 400, path


# --- rule 3: no CORS, no API docs, API header -----------------------------------------------

def test_no_cors_and_no_api_docs(instance):
    c = client(instance)
    r = c.get("/api/overview", headers={"Origin": "https://evil.example", **HDR})
    assert r.status_code == 200
    assert not any(k.lower().startswith("access-control-") for k in r.headers)
    pre = c.options("/api/overview", headers={"Origin": "https://evil.example",
                                              "Access-Control-Request-Method": "GET",
                                              "Access-Control-Request-Headers": wb.API_HEADER})
    assert "access-control-allow-origin" not in {k.lower() for k in pre.headers}
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404, path


def test_the_api_needs_its_header(instance):
    c = client(instance)
    assert c.get("/api/overview").status_code == 403
    assert c.get("/api/checks").status_code == 403
    assert c.get("/api/cite").status_code == 403
    assert c.get("/").status_code == 200  # the page itself does not


def test_security_headers(instance):
    r = client(instance).get("/")
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp and "unsafe-eval" not in csp
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"


# --- rule 4: read-only --------------------------------------------------------------------

@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_writes_are_refused(method, instance):
    c = client(instance)
    for path in ("/", "/api/overview", "/api/proposals", "/static/index.html"):
        assert c.request(method, path, headers=HDR).status_code == 405, (method, path)


def test_reading_every_panel_changes_nothing(instance):
    before = _tree(instance)
    c = client(instance)
    for path in ("/", "/api/health", "/api/overview", "/api/cite", "/api/kg", "/api/proposals",
                 "/api/timeline"):
        assert c.get(path, headers=HDR).status_code == 200, path
    assert _tree(instance) == before
    assert not (instance / ".agentloom" / "local.db").exists()


def test_the_overview_does_not_open_the_session_store(instance, monkeypatch):
    calls = []
    monkeypatch.setattr(lifecycle, "_layer0_migrations", lambda *a, **k: calls.append(a) or "")
    assert client(instance).get("/api/overview", headers=HDR).status_code == 200
    assert calls == []


# --- rule 5 and offline: the page loads only its own files ---------------------------------

def test_the_page_loads_nothing_from_the_network():
    for path in STATIC.rglob("*"):
        if path.is_file() and path.suffix in (".html", ".js", ".css") and "vendor" not in path.parts:
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", text), path
            assert not re.search(r"""(import|fetch)\s*\(?\s*["']https?://""", text), path
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for src in re.findall(r'src="([^"]+)"', html) + re.findall(r'href="([^"#]+)"', html):
        assert src.startswith("/static/"), src
        assert (STATIC / src.removeprefix("/static/")).is_file(), src
    assert "<script>" not in html and "onclick=" not in html  # CSP: no inline script


def test_vendored_files_are_served_and_packaged(instance):
    c = client(instance)
    for name in ("cytoscape.min.js", "marked.umd.js", "purify.min.js"):
        assert c.get(f"/static/vendor/{name}").status_code == 200, name
    pyproject = (Path(lifecycle.__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    for pattern in ('"workbench/static/*"', '"workbench/static/js/*"', '"workbench/static/vendor/*"'):
        assert pattern in pyproject


# --- panel data ------------------------------------------------------------------------------

def test_overview_of_a_fresh_instance(instance):
    o = client(instance).get("/api/overview", headers=HDR).json()
    assert o["instance"]["name"] == "Hello Agent"
    assert o["manifest"]["present"] is True
    assert o["framework"]["agentloom"]["installed"]
    assert {g["name"] for g in o["graphs"] if g["present"]} >= {"builder-skills", "domain-skills", "master"}
    assert o["managed_files"]["available"] is True
    assert o["managed_files"]["conflicts"] == 0 and o["managed_files"]["stale"] == 0
    assert o["totals"]["nodes"] > 0


def test_overview_without_a_manifest(tmp_path):
    o = client(tmp_path).get("/api/overview", headers=HDR).json()
    assert o["manifest"]["present"] is False
    assert o["managed_files"]["available"] is False


def test_checks_run_on_demand(instance):
    rows = client(instance).get("/api/checks", headers=HDR).json()
    assert [r["check"] for r in rows] == ["kg schema + integrity", "tier-A validators", "skill contract"]


def test_proposals_and_timeline(tmp_path):
    root = tmp_path / "p"
    lifecycle.init(root, name="P", layer0="none", verify=False)
    folder = root / "agents" / "knowledge-graphs" / "proposals"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "20261201-101500-time-format.json").write_text(
        json.dumps({"id": "knowledge:domain:time-format", "type": "knowledge"}), encoding="utf-8")
    (folder / "UPDATE_LOG_20261201_proposal_time-format.md").write_text(
        "# Propose time format\n\n## Justification\n\nUse ISO 8601.\n\n## Other\n", encoding="utf-8")
    (folder / "UPDATE_LOG_20261130_accept_older.md").write_text("# Accept older\n", encoding="utf-8")
    c = client(root)
    items = c.get("/api/proposals", headers=HDR).json()
    assert len(items) == 1
    p = items[0]
    assert p["node_id"] == "knowledge:domain:time-format"
    assert p["update_log_filename"] == "UPDATE_LOG_20261201_proposal_time-format.md"
    assert p["commands"]["accept"] == "python -m agentloom.kg.accept_proposal --proposal 20261201-101500-time-format.json"
    assert "--reject" in p["commands"]["reject"] and "--dry-run" in p["commands"]["dry_run"]
    timeline = c.get("/api/timeline", headers=HDR).json()
    assert [(e["date"], e["kind"]) for e in timeline] == [("2026-12-01", "proposal"), ("2026-11-30", "accept")]
    assert c.get("/api/overview", headers=HDR).json()["totals"]["pending_proposals"] == 1


# --- graph reader -----------------------------------------------------------------------------

def _write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")


def test_reader_handles_the_shapes_instances_use(tmp_path):
    """Shapes from a long-running instance: renamed and extra graphs, a declared-absent
    graph, nodes under ``documents``, fields under ``data``, top-level from/to edges,
    ``contains``, ``links``, a master without ``rootNodeId``, a duplicate id, bad JSON."""
    kg = tmp_path / "agents" / "knowledge-graphs"
    manifest = {"kg": {"files": {"domain-knowledge": None, "domain-behaviors": "domain-behaviors.json",
                                 "domain-docs": "domain-docs-graph.json", "domain-broken": "broken.json"}}}
    _write(kg / "builder-knowledge-graph.json", {"nodes": [
        {"id": "sys:root", "type": "component", "data": {"title": "Root", "category": "system"},
         "relationships": {"parent": None, "children": ["sys:a"]}},
        {"id": "sys:a", "type": "component", "data": {"title": "A", "description": "about a"},
         "relationships": {"parent": "sys:root"}}]})
    _write(kg / "builder-skills-graph.json", {"skills": [
        {"id": "skill:b:root", "name": "Skills", "type": "root", "parent": None},
        {"id": "skill:b:x", "name": "X", "parent": "skill:b:root", "links": {"guided_by": ["sys:a", "missing"]}}]})
    _write(kg / "builder-behaviors-graph.json", {"behaviors": []})
    _write(kg / "domain-skills-graph.json", {
        "skills": [{"id": "skills-root", "name": "Root", "type": "root", "contains": ["cat-a"]},
                   {"id": "cat-a", "name": "Cat A", "type": "category"}],
        "category_structure": [{"from": "cat-a", "to": "skill-1", "type": "contains"}],
        "workflows": [{"name": "w", "skills_sequence": ["cat-a"]}]})
    _write(kg / "domain-behaviors.json", {"behaviors": [{"id": "beh-1", "name": "B"}],
                                          "edges": [{"from": "beh-1", "to": "cat-a", "type": "applies_to"}]})
    _write(kg / "domain-docs-graph.json", {"documents": [
        {"id": "docs-root", "name": "Docs", "type": "root", "contains": ["cat-a"]},
        {"id": "cat-a", "name": "Duplicate id from another graph"}],
        "fix_history": [{"date": "2026-11-25", "summary": "not a node"}]})
    _write(kg / "broken.json", "{not json")
    _write(kg / "master-graph.json", {"project": "Inst", "roles": [
        {"id": "builder", "graphs": [{"id": "builder-knowledge"}]},
        {"id": "domain", "graphs": [{"id": "domain-docs"}, {"id": "domain-skills"}]}]})

    g = load_graphs(tmp_path, manifest)
    by_name = {x.name: x for x in g.graphs}
    assert by_name["domain-knowledge"].file is None and not by_name["domain-knowledge"].present
    assert by_name["domain-docs"].nodes == 2 and by_name["domain-broken"].error
    assert g.duplicate_ids == ["cat-a"]
    nodes = {n["id"]: n for n in g.nodes}
    assert nodes["sys:a"]["label"] == "A" and nodes["sys:a"]["description"] == "about a"
    assert nodes["sys:root"]["category"] == "system"
    assert nodes["docs-root"]["array"] == "documents" and nodes["docs-root"]["role"] == "domain"
    assert "master:root" in nodes and nodes["master:root"]["label"] == "Inst"
    edges = {(e["source"], e["target"], e["label"]) for e in g.edges}
    assert ("sys:root", "sys:a", "child") in edges
    assert ("skill:b:root", "skill:b:x", "child") in edges
    assert ("skill:b:x", "sys:a", "guided_by") in edges
    assert ("skills-root", "cat-a", "contains") in edges
    assert ("beh-1", "cat-a", "applies_to") in edges
    assert ("master:root", "sys:root", "contains") in edges and ("master:root", "docs-root", "contains") in edges
    assert not any("missing" in e or "skill-1" in e for e in edges)  # unknown ids dropped
    assert len(edges) == len(g.edges)  # no duplicates


def test_reader_matches_a_fresh_instance(instance):
    g = load_graphs(instance, load_manifest(instance))
    assert not [x for x in g.graphs if x.error]
    assert g.nodes and not g.duplicate_ids


# --- the deprecated dashboard module ------------------------------------------------------------

def test_the_old_dashboard_module_serves_the_workbench(instance, monkeypatch):
    monkeypatch.setenv("AGENTLOOM_REPO_ROOT", str(instance))
    sys.modules.pop("agentloom.dashboard.app", None)
    with pytest.warns(DeprecationWarning, match="agentloom ui"):
        mod = importlib.import_module("agentloom.dashboard.app")
    c = TestClient(mod.app, base_url="http://127.0.0.1:8000")
    assert c.get("/api/overview", headers=HDR).json()["instance"]["name"] == "Hello Agent"
