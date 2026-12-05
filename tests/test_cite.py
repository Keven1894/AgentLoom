"""How to cite what an instance uses: ``agentloom cite``, the workbench's /api/cite, and the DOI table."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentloom import cite, cli, lifecycle
from agentloom.workbench import app as wb

HDR = {wb.API_HEADER: "1"}
REPO = Path(__file__).resolve().parents[1]
DOI = re.compile(r"^10\.5281/zenodo\.\d+$")

MANIFEST = {
    "framework": {"agentloom": "3.6.0", "agentloom_runtime": "0.7.1"},
    "packs": [
        {"id": "general", "source": "co-agenticOS", "version": "v1.2.0"},
        {"id": "scientific-visualization", "source": "co-agenticOS", "version": "v1.2.0"},
    ],
}


def _collect(manifest=MANIFEST, agentloom="3.6.0", runtime="0.7.1"):
    return cite.collect(manifest, agentloom_version=agentloom, runtime_version=runtime)


# --- which software, which version, which DOI ---------------------------------------------

def test_an_instance_cites_the_framework_the_runtime_and_the_pack_release():
    got = {c.software.key: c for c in _collect()}
    assert list(got) == ["agentloom", "agentloom-runtime", "co-agenticOS"]
    assert (got["agentloom"].version, got["agentloom"].doi) == ("3.6.0", "10.5281/zenodo.24848494")
    assert (got["agentloom-runtime"].version, got["agentloom-runtime"].doi) == ("0.7.1", "10.5281/zenodo.24846592")
    assert (got["co-agenticOS"].version, got["co-agenticOS"].doi) == ("1.2.0", "10.5281/zenodo.24815414")
    assert got["co-agenticOS"].packs == ("general", "scientific-visualization")
    assert all(c.exact for c in got.values())


def test_without_an_instance_only_the_framework_is_cited():
    got = cite.collect(None, agentloom_version="3.6.0", runtime_version=None)
    assert [c.software.key for c in got] == ["agentloom"]


def test_the_installed_runtime_is_cited_and_the_manifest_is_the_fallback():
    assert _collect(runtime="0.7.0")[1].version == "0.7.0"          # installed wins
    assert _collect(runtime=None)[1].version == "0.7.1"             # not installed: what the manifest records
    no_runtime = {"packs": []}
    assert [c.software.key for c in _collect(no_runtime, runtime=None)] == ["agentloom"]


def test_a_leading_v_is_ignored():
    assert cite.citation_for("agentloom", "v3.6.0").doi == "10.5281/zenodo.24848494"
    assert cite.citation_for("co-agenticOS", "V1.2.0").version == "1.2.0"


def test_packs_are_grouped_by_release_and_other_sources_are_ignored():
    manifest = {"packs": [
        {"id": "general", "source": "co-agenticOS", "version": "v1.2.0"},
        {"id": "gis", "source": "co-agenticOS", "version": "v1.3.0"},
        {"id": "x", "source": "somewhere-else", "version": "v9.9.9"},
        {"id": "no-version", "source": "co-agenticOS"},
    ]}
    packs = [c for c in _collect(manifest) if c.software.key == "co-agenticOS"]
    assert [(c.version, c.packs) for c in packs] == [("1.2.0", ("general",)), ("1.3.0", ("gis",))]


def test_a_version_without_a_doi_falls_back_to_the_concept_doi_and_says_so():
    c = cite.citation_for("agentloom", "9.9.9")
    assert (c.doi, c.exact) == (cite.SOFTWARE["agentloom"].concept_doi, False)
    got = _collect(agentloom="9.9.9")
    assert "concept DOI" in cite.bibtex(got)
    assert len(cite.notes(got)) == 1 and "AgentLoom 9.9.9" in cite.notes(got)[0]
    assert cite.notes(_collect()) == []


def test_a_withdrawn_release_is_never_cited():
    # agentloom-runtime v0.6.1 was withdrawn (record 24838458); the table must not offer it.
    assert "0.6.1" in cite.WITHDRAWN["agentloom-runtime"]
    for key, withdrawn in cite.WITHDRAWN.items():
        assert not withdrawn & set(cite.VERSION_DOIS[key])
    assert all("24838458" not in doi for doi, _ in cite.VERSION_DOIS["agentloom-runtime"].values())
    assert cite.citation_for("agentloom-runtime", "0.6.1").exact is False


# --- the three formats ---------------------------------------------------------------------

def test_bibtex():
    text = cite.bibtex(_collect())
    keys = re.findall(r"^@software\{(\w+),", text, re.M)
    assert keys == ["guan_agentloom_3_6_0", "guan_agentloom_runtime_0_7_1", "guan_co_agenticos_1_2_0"]
    assert text.count("{") == text.count("}")
    first = text.split("\n\n")[0]
    assert first == (
        "@software{guan_agentloom_3_6_0,\n"
        "  author = {Guan, Boyuan (Keven)},\n"
        "  title = {{AgentLoom: Executable Governance Framework for Builder Agents}},\n"
        "  year = {2026},\n"
        "  version = {3.6.0},\n"
        "  publisher = {Zenodo},\n"
        "  doi = {10.5281/zenodo.24848494},\n"
        "  url = {https://doi.org/10.5281/zenodo.24848494}\n"
        "}")


def test_bibtex_keys_are_safe_for_odd_versions():
    key = re.search(r"@software\{(\S+?),", cite.bibtex([cite.citation_for("agentloom", "3.7.0.dev0+g1a2b")])).group(1)
    assert re.fullmatch(r"\w+", key)


def test_apa():
    first = cite.apa(_collect()).split("\n\n")[0]
    assert first == ("Guan, B. (Keven). (2026). AgentLoom: Executable Governance Framework for Builder Agents "
                     "(Version 3.6.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.24848494")


def test_the_methods_sentence_names_everything_with_its_doi():
    assert cite.methods(_collect()) == (
        "This work used AgentLoom v3.6.0 (Guan, 2026; https://doi.org/10.5281/zenodo.24848494) for governed agent "
        "workflows, AgentLoom Runtime v0.7.1 (Guan, 2026; https://doi.org/10.5281/zenodo.24846592) for session "
        "memory, and the co-agenticOS general and scientific-visualization domain packs v1.2.0 "
        "(Guan, 2026; https://doi.org/10.5281/zenodo.24815414) for domain governance.")


def test_the_methods_sentence_with_one_and_two_parts():
    only = cite.methods(cite.collect(None, agentloom_version="3.6.0", runtime_version=None))
    assert only == ("This work used AgentLoom v3.6.0 (Guan, 2026; https://doi.org/10.5281/zenodo.24848494) "
                    "for governed agent workflows.")
    one_pack = cite.methods(_collect({"packs": [{"id": "general", "source": "co-agenticOS", "version": "v1.2.0"}]},
                                     runtime=None))
    assert "the co-agenticOS general domain pack v1.2.0" in one_pack and " and the co-agenticOS" in one_pack


def test_an_unknown_format_is_refused():
    with pytest.raises(ValueError, match="unknown citation format"):
        cite.render(_collect(), "ris")


# --- the table ------------------------------------------------------------------------------

def test_the_table_is_well_formed():
    assert set(cite.VERSION_DOIS) <= set(cite.SOFTWARE)
    for key, versions in cite.VERSION_DOIS.items():
        for version, (doi, year) in versions.items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), (key, version)
            assert DOI.match(doi) and re.fullmatch(r"20\d\d", year), (key, version)
    dois = [doi for v in cite.VERSION_DOIS.values() for doi, _ in v.values()]
    dois += [s.concept_doi for s in cite.SOFTWARE.values()]
    assert len(dois) == len(set(dois)), "a DOI appears twice"
    assert all(DOI.match(s.concept_doi) for s in cite.SOFTWARE.values())


@pytest.mark.skipif(not (REPO / "CITATION.cff").is_file(), reason="needs a checkout, not an installed package")
def test_the_table_agrees_with_citation_cff():
    """A release PR carries the concept DOI (the version has no DOI yet); the citation PR after the
    release switches CITATION.cff to the version DOI *and* adds it to the table. Forgetting the table
    makes this fail."""
    cff = (REPO / "CITATION.cff").read_text(encoding="utf-8")
    version = re.search(r'^version: "?([\d.]+)"?\s*$', cff, re.M).group(1)
    doi = re.search(r"^doi: (\S+)\s*$", cff, re.M).group(1)
    assert doi == cite.citation_for("agentloom", version).doi, f"CITATION.cff {version}: {doi}"
    assert f'title: "{cite.SOFTWARE["agentloom"].title}"' in cff


# --- the command ----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def instance(tmp_path_factory):
    root = tmp_path_factory.mktemp("cite") / "hello-agent"
    lifecycle.init(root, name="Hello Agent", domain="hydrology", layer0="none", verify=False)
    return root


def test_the_command_prints_each_format(instance, capsys):
    for fmt, marker in (("bibtex", "@software{guan_agentloom_"), ("apa", "[Computer software]"),
                        ("methods", "This work used AgentLoom v")):
        assert cli.main(["cite", "--format", fmt, "--root", str(instance)]) == 0
        out = capsys.readouterr().out
        assert marker in out, fmt
    assert cli.main(["cite", "--root", str(instance)]) == 0
    assert capsys.readouterr().out.startswith("@software{")      # BibTeX is the default


def test_notes_go_to_stderr_so_stdout_can_be_pasted(instance, capsys, monkeypatch):
    monkeypatch.setattr(cite, "__version__", "9.9.9")
    assert cli.main(["cite", "--format", "methods", "--root", str(instance)]) == 0
    out = capsys.readouterr()
    assert "AgentLoom v9.9.9" in out.out and "note" not in out.out
    assert "No DOI is recorded yet for AgentLoom 9.9.9" in out.err


def test_the_command_writes_nothing(instance, capsys):
    before = sorted(p.relative_to(instance).as_posix() for p in instance.rglob("*") if p.is_file())
    cli.main(["cite", "--root", str(instance)])
    capsys.readouterr()
    assert before == sorted(p.relative_to(instance).as_posix() for p in instance.rglob("*") if p.is_file())


def test_an_invalid_manifest_is_reported(tmp_path, capsys):
    (tmp_path / ".agentloom").mkdir()
    (tmp_path / ".agentloom" / "instance.json").write_text("{not json", encoding="utf-8")
    assert cli.main(["cite", "--root", str(tmp_path)]) == 2
    assert "not readable JSON" in capsys.readouterr().err


def test_the_command_works_without_an_instance(tmp_path, capsys):
    assert cli.main(["cite", "--format", "apa", "--root", str(tmp_path)]) == 0
    assert "AgentLoom: Executable Governance Framework" in capsys.readouterr().out


# --- the workbench --------------------------------------------------------------------------

def _client(root: Path) -> TestClient:
    return TestClient(wb.create_app(root, port=8760), base_url="http://127.0.0.1:8760")


def test_the_workbench_serves_the_same_text_as_the_command(instance, capsys):
    body = _client(instance).get("/api/cite", headers=HDR).json()
    assert set(body["formats"]) == set(cite.FORMATS)
    for fmt in cite.FORMATS:
        assert cli.main(["cite", "--format", fmt, "--root", str(instance)]) == 0
        assert capsys.readouterr().out.strip() == body["formats"][fmt]
    assert body["components"][0]["name"] == "AgentLoom"


def test_the_overview_has_the_copy_buttons():
    js = (Path(wb.__file__).resolve().parent / "static" / "js" / "overview.js").read_text(encoding="utf-8")
    assert "/api/cite" in js and "Copy ${label}" in js
    assert "['bibtex', 'BibTeX']" in js and "['methods', 'Methods sentence']" in js
