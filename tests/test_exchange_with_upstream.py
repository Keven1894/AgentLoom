"""What comes from upstream after init: news, opt-in skills, pack knowledge and rules, files of the same name."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from agentloom import cli, lifecycle, news, packfetch
from agentloom.instance import load_manifest

PAGE = """---
name: {name}
title: {title}
description: {description}
metadata:
  category: privacy
  priority: high
  related: ["skill:domain:labels"]
---

# {title}

{body} See [the skill](../skills/labels/SKILL.md).
"""
SKILL = """---
name: labels
description: Put a label on an item. Use when somebody wants to share.
metadata:
  status: seed
  code: agentloom-team share
---

# Labels

Follow [the rule](../../behaviors/ask-first.md) and [the model](../../knowledge/label-model.md).
"""
RULE, MODEL = "docs/governance/demo/behaviors/ask-first.md", "docs/governance/demo/knowledge/label-model.md"
LABELS = "agents/skills/domain/labels.md"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _rule(co, body="Ask before sharing."):
    _write(co / "domains/demo/behaviors/ask-first.md",
           PAGE.format(name="ask-first", title="Ask First", description="Nobody shares without a yes.", body=body))


@pytest.fixture
def co(tmp_path):
    co = tmp_path / "co"
    pack = co / "domains" / "demo"
    _write(pack / "governance.md", "# Demo governance\n")
    _write(pack / "skills/labels/SKILL.md", SKILL)
    _write(pack / "knowledge/label-model.md", PAGE.format(name="label-model", title="Label Model",
                                                          description="How labels work.", body="Four labels."))
    _rule(co)
    return co


@pytest.fixture
def bare(tmp_path):
    root = tmp_path / "agent"
    lifecycle.init(root, name="Agent", layer0="none", verify=False)
    return root


@pytest.fixture
def root(tmp_path, co):
    root = tmp_path / "agent"
    lifecycle.init(root, name="Agent", layer0="none", verify=False, packs=("demo",), co_agenticos=co)
    return root


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t", *args], check=True, capture_output=True)


def _commit(root):
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "x")


def _actions(report):
    return {a.path: a.action for a in report.actions}


def _graph(root, name, key):
    data = json.loads((root / f"agents/knowledge-graphs/{name}-graph.json").read_text(encoding="utf-8"))
    return {n["id"]: n for n in data[key]}


def _accept(root, name):
    done = subprocess.run([sys.executable, "-m", "agentloom.kg.accept_proposal", "--root", str(root), "--proposal", name],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


# --- packs carry knowledge and rules ----------------------------------------------------------------

def test_a_packs_pages_arrive_but_only_a_person_puts_them_in_the_graph(root, co):
    assert "[the skill](../../../../agents/skills/domain/labels.md)" in (root / RULE).read_text(encoding="utf-8")
    assert "[the rule](../../../docs/governance/demo/behaviors/ask-first.md)" in (root / LABELS).read_text(encoding="utf-8")
    assert "code: agentloom-team share" in (root / LABELS).read_text(encoding="utf-8")
    assert "behavior:domain:ask-first" not in _graph(root, "domain-behaviors", "behaviors")
    waiting = lifecycle.upgrade(root, check=True, co_agenticos=co).proposals
    assert len(waiting) == 2
    for name in waiting:
        _accept(root, name)
    node = _graph(root, "domain-behaviors", "behaviors")["behavior:domain:ask-first"]
    assert (node["path"], node["enforcement"], node["priority"]) == (RULE, "soft", "high")
    assert _graph(root, "domain-knowledge", "nodes")["knowledge:domain:label-model"]["data"]["path"] == MODEL
    after = lifecycle.upgrade(root, co_agenticos=co)
    assert after.proposals == [] and after.stale == []


def test_a_proposal_is_filed_once_and_not_again_after_a_no(root, co):
    assert len(lifecycle.upgrade(root, co_agenticos=co).proposals) == 2
    folder = root / "agents/knowledge-graphs/proposals"
    rejected = next(folder.glob("*-ask-first.json"))
    subprocess.run([sys.executable, "-m", "agentloom.kg.accept_proposal", "--root", str(root), "--proposal", rejected.name,
                    "--reject", "not here"], check=True, capture_output=True)
    assert lifecycle.upgrade(root, co_agenticos=co).proposals == [next(folder.glob("*-label-model.json")).name]


def test_a_changed_rule_waits_for_a_yes_while_a_changed_page_does_not(root, co):
    before = (root / RULE).read_text(encoding="utf-8")
    _rule(co, "Share everything at once.")
    page = co / "domains/demo/knowledge/label-model.md"
    page.write_text(page.read_text(encoding="utf-8").replace("Four labels", "Five labels"), encoding="utf-8")
    report = lifecycle.upgrade(root, co_agenticos=co)
    assert _actions(report)[RULE] == "review" and _actions(report)[MODEL] == "updated"
    assert (root / RULE).read_text(encoding="utf-8") == before, "the rule in force is the one a person agreed to"
    assert lifecycle.resolve(root, RULE, co_agenticos=co, confirm=True).action == "refused", "it asks for a decision"
    assert lifecycle.resolve(root, RULE, co_agenticos=co, use="mine").action == "resolved"
    assert _actions(lifecycle.upgrade(root, co_agenticos=co))[RULE] == "kept"
    assert lifecycle.resolve(root, RULE, co_agenticos=co, use="upstream", confirm=True).action == "resolved"
    assert "Share everything" in (root / RULE).read_text(encoding="utf-8")
    assert lifecycle.upgrade(root, co_agenticos=co).stale == []


@pytest.mark.parametrize("old, new", [("name: ask-first", "name: other"), ("title: Ask First\n", "")])
def test_a_page_without_proper_front_matter_is_refused(root, co, old, new):
    path = co / "domains/demo/behaviors/ask-first.md"
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    assert cli.main(["upgrade", "--root", str(root), "--co-agenticos", str(co)]) == 2


# --- a file of the same name ------------------------------------------------------------------------

@pytest.fixture
def own(bare, co):
    """The instance wrote the skill and the rule first; then they went upstream and come back in a pack."""
    _write(bare / LABELS, "---\nname: labels\ndescription: Ours. Use when sharing.\nmetadata:\n  id: skill:domain:labels\n"
                          "  category: general\n  status: development\n  audience: domain\n---\n\n# Labels\n\nOurs.\n")
    _write(bare / "docs/rules/ask.md", "# Ask first\n\nOurs.\n")
    subprocess.run([sys.executable, "-m", "agentloom.kg.propose_node", "--root", str(bare), "--type", "behavior", "--slug",
                    "ask-first", "--title", "Ask", "--justification", "ours", "--source-context", "here", "--path",
                    "docs/rules/ask.md"], check=True, capture_output=True)
    _accept(bare, next((bare / "agents/knowledge-graphs/proposals").glob("*-ask-first.json")).name)
    _commit(bare)
    lifecycle.upgrade(bare, co_agenticos=co, add_packs=("demo",))
    return bare


def test_the_same_name_is_one_conflict_where_the_instance_keeps_it(own, co):
    actions = _actions(lifecycle.upgrade(own, check=True, co_agenticos=co))
    assert actions[LABELS] == actions["docs/rules/ask.md"] == "conflict"
    assert RULE not in actions and not (own / RULE).exists(), "no second copy beside the instance's own"
    assert "Ours." in (own / LABELS).read_text(encoding="utf-8")


def test_use_upstream_ends_it_and_the_next_upgrade_is_quiet(own, co):
    for path in (LABELS, "docs/rules/ask.md"):
        assert lifecycle.resolve(own, path, use="upstream", co_agenticos=co).action == "resolved"
        assert not (own / f"{path}.agentloom-new").exists()
    report = lifecycle.upgrade(own, co_agenticos=co)
    assert report.stale == [] and report.conflicts == []
    assert "Ours." not in (own / LABELS).read_text(encoding="utf-8")
    assert dict((n, s) for n, s, _ in lifecycle.run_checks(own)) == {
        "kg schema + integrity": "ok", "tier-A validators": "ok", "skill contract": "ok"}


def test_use_mine_keeps_it_until_upstream_changes(own, co):
    assert lifecycle.resolve(own, LABELS, use="mine", co_agenticos=co).action == "resolved"
    assert _actions(lifecycle.upgrade(own, co_agenticos=co))[LABELS] == "kept"
    _write(co / "domains/demo/skills/labels/SKILL.md", SKILL + "\nMore.\n")
    assert _actions(lifecycle.upgrade(own, co_agenticos=co))[LABELS] == "conflict"


def test_upstream_does_not_replace_text_git_does_not_have(own, co):
    path = own / LABELS
    path.write_text(path.read_text(encoding="utf-8") + "\nNot committed.\n", encoding="utf-8")
    refused = lifecycle.resolve(own, LABELS, use="upstream", co_agenticos=co)
    assert refused.action == "refused" and "Not committed." in path.read_text(encoding="utf-8")


def test_a_file_of_the_same_name_needs_a_decision(own, co, monkeypatch):
    with pytest.raises(SystemExit, match="--use upstream or --use mine"):
        lifecycle.resolve(own, LABELS, co_agenticos=co)
    assert cli.main(["resolve", LABELS, "--root", str(own), "--use", "mine", "--co-agenticos", str(co)]) == 0


# --- what is new ------------------------------------------------------------------------------------

def test_a_new_built_in_skill_is_named_and_installed_only_when_asked(bare):
    path = "agents/skills/builder/skill-share-skill.md"
    manifest = load_manifest(bare)
    del manifest["managed_files"][path]
    lifecycle.write_manifest(bare, manifest)
    (bare / path).unlink()
    report = lifecycle.upgrade(bare)
    assert not (bare / path).exists() and any("share-skill" in line for line in report.news)
    with pytest.raises(SystemExit, match="not a built-in skill"):
        lifecycle.upgrade(bare, add=("nope",))
    assert _actions(lifecycle.upgrade(bare, add=("share-skill",)))[path] == "created"
    assert lifecycle.upgrade(bare).news == []


def test_an_older_pack_release_is_reported(root, co, monkeypatch):
    manifest = load_manifest(root)
    manifest["packs"][0]["version"] = "v1.0.0"
    monkeypatch.setattr(packfetch, "PACK_RELEASE", "v1.10.0")
    assert "co-agenticOS v1.10.0 is out" in lifecycle.framework_news(manifest)[0]
    manifest["packs"][0]["version"] = "v1.10.0"
    assert lifecycle.framework_news(manifest) == []


def test_a_pack_that_cannot_be_added_changes_nothing(bare, co):
    before = (bare / ".agentloom/instance.json").read_text(encoding="utf-8")
    assert cli.main(["upgrade", "--root", str(bare), "--add-pack", "nope", "--co-agenticos", str(co)]) == 2
    assert (bare / ".agentloom/instance.json").read_text(encoding="utf-8") == before


def test_news_lists_newer_releases_and_survives_having_no_network(root, monkeypatch, capsys):
    monkeypatch.setenv("AGENTLOOM_OFFLINE", "1")
    data = news.news(root, fetch=lambda repo: "v99.0.0")
    assert {r["name"]: r["newer"] for r in data["releases"]}["agentloom"] is True

    def broken(repo):
        raise OSError("no network")

    data = news.news(root, fetch=broken)
    assert not any(r["newer"] for r in data["releases"]) and "could not check" in news.format_news(data)
    assert cli.main(["news", "--root", str(root), "--offline"]) == 0
    assert "not checked (offline)" in capsys.readouterr().out
