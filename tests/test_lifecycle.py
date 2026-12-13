"""agentloom init / upgrade / doctor: the instance lifecycle and the upgrade rule."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import agentloom
from agentloom import lifecycle
from agentloom.instance import load_manifest

REPO = Path(agentloom.__file__).resolve().parents[2]


@pytest.fixture
def instance(tmp_path):
    root = tmp_path / "hello-agent"
    report = lifecycle.init(root, name="Hello Agent", domain="hydrology", layer0="none", verify=False)
    return root, report


@pytest.fixture
def templates(tmp_path, monkeypatch):
    """A private copy of the templates, so a test can play 'the framework changed'."""
    copy = tmp_path / "templates"
    shutil.copytree(lifecycle.TEMPLATES, copy)
    monkeypatch.setattr(lifecycle, "TEMPLATES", copy)
    return copy


def _actions(report) -> dict[str, str]:
    return {a.path: a.action for a in report.actions}


def test_the_bootstrap_says_who_the_agent_is_and_resumes_before_the_first_reply(tmp_path):
    """A fresh agent answered a bare "hi" without resuming when the rule only said "run it first"
    (measured: 0 of 4 runs); with this wording it resumed every time (4 of 4). Keep the wording."""
    root = tmp_path / "hello-agent"
    lifecycle.init(root, name="Hello Agent", layer0="none", verify=False)
    text = (root / "agents/AGENT_BOOTSTRAP.md").read_text(encoding="utf-8")
    who = text.index("## Who you are")
    step0 = text.index("## Step 0")
    assert who < step0, "identity comes before the resume step"
    assert "**Hello Agent** (instance `hello-agent`)" in text[who:step0]
    after = " ".join(text[step0:].split())  # line breaks are not part of the wording
    assert "before you reply to the first message (a greeting included)" in after
    assert "Your first reply has three parts" in after
    # every generated rule file carries it
    for rule in ("AGENTS.md", "CLAUDE.md", ".cursor/rules/agentloom-bootstrap.mdc"):
        body = " ".join((root / rule).read_text(encoding="utf-8").split())
        assert "## Who you are" in body and "(a greeting included)" in body, rule


def test_init_creates_a_valid_instance(tmp_path):
    root = tmp_path / "hello-agent"
    report = lifecycle.init(root, name="Hello Agent", domain="hydrology", layer0="none")
    manifest = load_manifest(root)
    assert manifest["instance"] == {"id": "hello-agent", "name": "Hello Agent",
                                    "lifecycle": "active", "domain": "hydrology"}
    assert manifest["template"]["provisioned_from"] == "agentloom init"
    for path in ("agents/AGENT_BOOTSTRAP.md", ".env.example",
                 "agents/skills/builder/skill-git-workflow.md"):
        assert (root / path).is_file()
        assert manifest["managed_files"][path]["owner"] == "framework"
    assert "Hello Agent" in (root / "agents/AGENT_BOOTSTRAP.md").read_text(encoding="utf-8")
    assert ".env" in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert all(state == "ok" for _, state, _ in report.checks), report.checks


def test_a_fresh_instance_needs_no_upgrade(instance):
    root, _ = instance
    report = lifecycle.upgrade(root, check=True)
    assert report.stale == [] and report.conflicts == []


def test_unedited_files_follow_the_framework(instance, templates):
    root, _ = instance
    (templates / "env.example").write_text("# new framework version\nAGENTLOOM_AGENT_ID={id}\n", encoding="utf-8")
    assert _actions(lifecycle.upgrade(root, check=True))[".env.example"] == "updated"
    lifecycle.upgrade(root)
    assert (root / ".env.example").read_text(encoding="utf-8").startswith("# new framework version")
    assert lifecycle.upgrade(root, check=True).stale == []


def test_edits_are_kept_while_the_framework_does_not_change(instance):
    root, _ = instance
    boot = root / "agents/AGENT_BOOTSTRAP.md"
    boot.write_text(boot.read_text(encoding="utf-8") + "\n## Our team's own step\n", encoding="utf-8")
    base = load_manifest(root)["managed_files"]["agents/AGENT_BOOTSTRAP.md"]["sha256"]
    report = lifecycle.upgrade(root)
    assert _actions(report)["agents/AGENT_BOOTSTRAP.md"] == "kept"
    hosts = {t["path"] for t in json.loads((root / ".agentloom/hostrules.json").read_text(encoding="utf-8"))["targets"]}
    assert [a for a in report.stale if a.path not in hosts] == [], "a customized file is not drift"
    # With agentloom-runtime, the generated editor files follow the edited source.
    assert all(a.action == "updated" for a in report.stale if a.path in hosts)
    assert lifecycle.upgrade(root, check=True).stale == []
    assert "Our team's own step" in boot.read_text(encoding="utf-8")
    assert load_manifest(root)["managed_files"]["agents/AGENT_BOOTSTRAP.md"]["sha256"] == base, \
        "the base stays the framework's version, never the edit"


def test_an_edited_file_is_never_overwritten_when_the_framework_changes(instance, templates):
    root, _ = instance
    boot = root / "agents/AGENT_BOOTSTRAP.md"
    edited = boot.read_text(encoding="utf-8") + "\n## Our team's own step\n"
    boot.write_text(edited, encoding="utf-8")
    lifecycle.upgrade(root)  # kept
    (templates / "AGENT_BOOTSTRAP.md").write_text("# {name}\nNew framework bootstrap.\n", encoding="utf-8")

    check = lifecycle.upgrade(root, check=True)
    assert _actions(check)["agents/AGENT_BOOTSTRAP.md"] == "conflict"
    report = lifecycle.upgrade(root)
    assert boot.read_text(encoding="utf-8") == edited, "the instance's file is untouched"
    side = root / "agents/AGENT_BOOTSTRAP.md.agentloom-new"
    assert side.read_text(encoding="utf-8") == "# Hello Agent\nNew framework bootstrap.\n"
    assert report.conflicts[0].note.endswith("AGENT_BOOTSTRAP.md.agentloom-new")
    assert "*.agentloom-new" in (root / ".gitignore").read_text(encoding="utf-8")


def test_editing_to_the_new_version_resolves_the_conflict(instance, templates):
    root, _ = instance
    (root / ".env.example").write_text("edited\n", encoding="utf-8")
    (templates / "env.example").write_text("AGENTLOOM_AGENT_ID={id}\n", encoding="utf-8")
    assert _actions(lifecycle.upgrade(root))[".env.example"] == "conflict"
    (root / ".env.example").write_text("AGENTLOOM_AGENT_ID=hello-agent\n", encoding="utf-8")
    assert _actions(lifecycle.upgrade(root))[".env.example"] == "unchanged"
    assert lifecycle.upgrade(root, check=True).stale == []


def test_a_deleted_managed_file_is_restored(instance):
    root, _ = instance
    (root / "agents/skills/builder/skill-git-workflow.md").unlink()
    assert _actions(lifecycle.upgrade(root))["agents/skills/builder/skill-git-workflow.md"] == "restored"
    assert (root / "agents/skills/builder/skill-git-workflow.md").is_file()


def test_line_endings_alone_are_not_an_edit(instance):
    root, _ = instance
    env = root / ".env.example"
    env.write_bytes(env.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert _actions(lifecycle.upgrade(root, check=True))[".env.example"] == "unchanged"


def test_an_adopted_instance_gets_only_the_files_it_recorded(tmp_path):
    root = tmp_path / "existing"
    (root / ".agentloom").mkdir(parents=True)
    (root / ".agentloom/instance.json").write_text(json.dumps(
        {"schema_version": 1, "instance": {"id": "existing"}}), encoding="utf-8")
    report = lifecycle.upgrade(root)
    assert report.actions == [], "no framework file is pushed into a repository that did not ask"
    assert not (root / "agents/AGENT_BOOTSTRAP.md").exists()


def test_init_refuses_an_existing_instance_or_graphs(instance, tmp_path):
    root, _ = instance
    with pytest.raises(SystemExit, match="agentloom upgrade"):
        lifecycle.init(root, layer0="none")
    other = tmp_path / "has-graphs"
    (other / "agents" / "knowledge-graphs").mkdir(parents=True)
    with pytest.raises(SystemExit, match="agentloom adopt"):
        lifecycle.init(other, layer0="none")
    with pytest.raises(SystemExit, match="unknown host"):
        lifecycle.init(tmp_path / "x", hosts=("emacs",), layer0="none")


def test_doctor_on_a_fresh_instance(instance):
    root, _ = instance
    checks = {name: state for name, state, _ in lifecycle.doctor(root)}
    assert checks["manifest"] == "ok" and checks["graphs"] == "ok" and checks["managed files"] == "ok"
    assert checks["kg schema + integrity"] == "ok" and checks["tier-A validators"] == "ok"


def test_general_skill_templates_match_this_repository():
    """The templates are copies of agents/skills/builder; they must not drift apart."""
    for name in lifecycle.GENERAL_SKILLS:
        shipped = (lifecycle.TEMPLATES / "skills" / "builder" / name).read_text(encoding="utf-8")
        source = (REPO / "agents" / "skills" / "builder" / name).read_text(encoding="utf-8")
        assert shipped == source, f"{name}: update src/agentloom/templates/instance/skills/builder/"


def test_a_legacy_raw_byte_hash_still_counts_as_unedited(instance, templates):
    """The first `agentloom adopt` recorded sha256 of raw bytes; a CRLF checkout of an
    unedited file must still be updated, not reported as a conflict."""
    import hashlib

    root, _ = instance
    env = root / ".env.example"
    env.write_bytes(env.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    manifest = load_manifest(root)
    manifest["managed_files"][".env.example"]["sha256"] = hashlib.sha256(env.read_bytes()).hexdigest()
    lifecycle.write_manifest(root, manifest)
    (templates / "env.example").write_text("# newer\nAGENTLOOM_AGENT_ID={id}\n", encoding="utf-8")

    report = lifecycle.upgrade(root)
    assert {a.path: a.action for a in report.actions}[".env.example"] == "updated"
    assert env.read_text(encoding="utf-8").startswith("# newer")
    assert load_manifest(root)["managed_files"][".env.example"]["sha256"] == \
        lifecycle.content_sha256(env.read_text(encoding="utf-8")), "re-recorded in the normalized form"


# --- agentloom resolve (issue #58) --------------------------------------------------------------------

BOOT = "agents/AGENT_BOOTSTRAP.md"


def _conflicted(root, templates, text="# {name}\nNew framework bootstrap.\n"):
    """An edited bootstrap plus a framework change: an upgrade conflict with its side file written."""
    boot = root / BOOT
    boot.write_text(boot.read_text(encoding="utf-8") + "\n## Our team's own step\n", encoding="utf-8")
    lifecycle.upgrade(root)  # kept
    (templates / "AGENT_BOOTSTRAP.md").write_text(text, encoding="utf-8")
    assert _actions(lifecycle.upgrade(root))[BOOT] == "conflict"
    return boot, root / f"{BOOT}.agentloom-new"


def _managed_state(root):
    return next((state, detail) for name, state, detail in lifecycle.doctor(root, offline=True)
                if name == "managed files")


def test_without_resolve_a_merged_conflict_never_goes_away(instance, templates):
    """The bug in #58: merge, delete the side file, and doctor and upgrade still report the conflict."""
    root, _ = instance
    boot, side = _conflicted(root, templates)
    side.unlink()
    assert _managed_state(root)[0] == "warn"
    assert _actions(lifecycle.upgrade(root))[BOOT] == "conflict" and side.is_file()


def test_resolve_ends_a_conflict_once_the_side_file_is_gone(instance, templates):
    root, _ = instance
    boot, side = _conflicted(root, templates)
    edited = boot.read_text(encoding="utf-8")
    side.unlink()
    assert "agentloom resolve" in _managed_state(root)[1]
    result = lifecycle.resolve(root, BOOT)
    assert (result.path, result.action) == (BOOT, "resolved")
    assert boot.read_text(encoding="utf-8") == edited, "the instance's file is not touched"
    assert _actions(lifecycle.upgrade(root, check=True))[BOOT] == "kept"
    assert _managed_state(root)[0] == "ok"
    lifecycle.upgrade(root)
    assert not side.exists(), "upgrade no longer recreates the side file"
    record = load_manifest(root)["managed_files"][BOOT]
    assert record["version"] == agentloom.__version__ and record["owner"] == "framework"


def test_resolve_refuses_while_the_side_file_is_there_unless_confirmed(instance, templates):
    root, _ = instance
    _, side = _conflicted(root, templates)
    before = json.dumps(load_manifest(root)["managed_files"][BOOT])
    result = lifecycle.resolve(root, BOOT)
    assert result.action == "refused" and side.name in result.note and "--yes" in result.note
    assert side.is_file() and json.dumps(load_manifest(root)["managed_files"][BOOT]) == before
    assert lifecycle.resolve(root, BOOT, confirm=True).action == "resolved"
    assert not side.exists()
    assert _actions(lifecycle.upgrade(root, check=True))[BOOT] == "kept"


def test_a_later_framework_change_conflicts_again_after_resolve(instance, templates):
    root, _ = instance
    _, side = _conflicted(root, templates)
    lifecycle.resolve(root, BOOT, confirm=True)
    (templates / "AGENT_BOOTSTRAP.md").write_text("# {name}\nA second framework change.\n", encoding="utf-8")
    assert _actions(lifecycle.upgrade(root))[BOOT] == "conflict"
    assert side.read_text(encoding="utf-8") == "# Hello Agent\nA second framework change.\n"


def test_resolve_does_nothing_for_a_file_that_is_not_in_conflict(instance, templates):
    root, _ = instance
    unedited = lifecycle.resolve(root, BOOT)
    assert unedited.action == "nothing" and "not in conflict" in unedited.note
    boot = root / BOOT
    boot.write_text(boot.read_text(encoding="utf-8") + "\nOur own rule.\n", encoding="utf-8")
    assert lifecycle.resolve(root, BOOT).action == "nothing", "edited, but nothing new upstream: already kept"
    (templates / "AGENT_BOOTSTRAP.md").write_text("# {name}\nChanged.\n", encoding="utf-8")
    boot.write_text("# Hello Agent\nChanged.\n", encoding="utf-8")
    assert lifecycle.resolve(root, BOOT).action == "nothing", "edited to exactly the new version"


def test_resolve_names_the_file_the_way_the_person_typed_it(instance, templates):
    root, _ = instance
    for spelling in ("agents\\AGENT_BOOTSTRAP.md", "./agents/AGENT_BOOTSTRAP.md", str(root / BOOT)):
        _, side = _conflicted(root, templates, text=f"# {{name}}\n{spelling}\n")
        assert lifecycle.resolve(root, spelling, confirm=True).action == "resolved", spelling
        assert not side.exists()


@pytest.mark.parametrize("path,fragment", [("README.md", "not a framework-managed file"),
                                           (".agentloom/instance.json", "not a framework-managed file")])
def test_resolve_refuses_a_file_the_framework_does_not_manage(instance, path, fragment):
    root, _ = instance
    with pytest.raises(SystemExit) as exc:
        lifecycle.resolve(root, path)
    assert fragment in str(exc.value)


def test_resolve_refuses_a_path_outside_the_instance(instance, tmp_path):
    root, _ = instance
    with pytest.raises(SystemExit) as exc:
        lifecycle.resolve(root, str(tmp_path / "elsewhere.md"))
    assert "outside" in str(exc.value)


def test_the_cli_resolve_and_its_hint(instance, templates, capsys):
    from agentloom import cli

    root, _ = instance
    boot, side = _conflicted(root, templates)
    assert cli.main(["upgrade", "--root", str(root)]) == 1
    assert "agentloom resolve <file>" in capsys.readouterr().out
    assert cli.main(["resolve", BOOT, "--root", str(root)]) == 1  # side file still there
    refused = capsys.readouterr().out
    assert "refused" in refused and "--yes" in refused
    assert cli.main(["resolve", BOOT, "--root", str(root), "--yes"]) == 0
    assert "resolved" in capsys.readouterr().out and not side.exists()
    assert cli.main(["upgrade", "--root", str(root), "--check"]) == 0
