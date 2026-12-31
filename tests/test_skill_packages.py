"""Skill packages (C1): export, install with acceptance, quiz receipt, ledger, upgrade, uninstall."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentloom import lifecycle
from agentloom.instance import load_manifest
from agentloom.skills import cli
from agentloom.skills import packages as pkg
from agentloom.skills import validate as skill_validate
from agentloom.skills.config import SkillsConfig
from agentloom.skills.registry import Registry

SKILL_ID = "skill:domain:figure-check"
SKILL = """---
name: figure-check
description: Check a figure before it leaves the team. Use when a figure states a result.
metadata:
  id: skill:domain:figure-check
  category: visualization
  status: development
  audience: domain
  governed_by: behavior:core:safety
  independence: B1
---

# Skill: Figure Check

## Procedure

1. Re-run the plotting script against the cited data version and compare: at most 1,000 points may differ by 0.5%.
2. Run the palette through a colour-vision check; the minimum contrast ratio is 4.5.
3. Write the provenance record with `figure-record write` before the figure is shared.
{extra}
"""
QUIZ = {
    "checked_by": "reviewer-agent",
    "questions": [
        {"question": "How many points may differ when the plot is re-run, and by how much?",
         "facts": ["1000 points", "0.5%"]},
        {"question": "What minimum contrast ratio must the palette reach?", "facts": ["4.5"]},
        {"question": "Which command writes the provenance record?", "facts": ["figure-record write"]},
    ],
}
GOOD_ANSWERS = """1. At most 1000 points may differ, by 0.5% at most.
2. The contrast ratio must be at least 4.5.
3. Run `Figure-Record Write` before sharing.
"""


def make_instance(root: Path, iid: str) -> Path:
    lifecycle.init(root, name=iid.title(), instance_id=iid, layer0="none", verify=False)
    return root


def add_skill(root: Path, extra: str = "", quiz: dict | None = QUIZ) -> None:
    path = root / "agents/skills/domain/figure-check.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SKILL.replace("{extra}", extra), encoding="utf-8")
    if quiz is not None:
        q = root / pkg.QUIZ_DIR / "figure-check.json"
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_text(json.dumps(quiz), encoding="utf-8")
    pkg._sync(root)


def errors(root: Path) -> list:
    return skill_validate.check(Registry.load(SkillsConfig.load(root))).errors


@pytest.fixture
def pair(tmp_path):
    a = make_instance(tmp_path / "sharer", "sharer")
    b = make_instance(tmp_path / "receiver", "receiver")
    add_skill(a)
    return a, b, tmp_path / "out"


def test_export_writes_a_self_contained_package(pair):
    a, _, out = pair
    res = pkg.export(a, SKILL_ID, "1.0.0", out)
    folder = out / "figure-check"
    package = json.loads((folder / pkg.PACKAGE_FILE).read_text(encoding="utf-8"))
    text = (folder / "SKILL.md").read_text(encoding="utf-8")
    assert package["source"]["instance"] == "sharer" and package["version"] == "1.0.0"
    assert package["files"]["SKILL.md"] == pkg._sha(text)
    assert "governed_by" in res.dropped_metadata and "behavior:" not in text  # behaviors are not shared
    assert "independence: B1" in text  # evidence labels travel
    raw = json.dumps(package)
    assert "figure-record write" not in raw and "0.5%" not in raw  # the quiz key travels hashed
    assert pkg.load_ledger(a)["exports"][0]["version"] == "1.0.0"


@pytest.mark.parametrize("extra,why", [
    ("See C:\\Users\\someone\\figures\\run.py.", "machine path"),
    ("Data lives in /home/alice/data.", "machine path"),
    ("Follows behavior:core:safety.", "behavior reference"),
    ("Use token: 8f2e9a71c0d34b5e for the API.", "credential"),
    ("Key ghp_" + "a" * 36 + " is here.", "credential"),
    ("See [the guide](../../docs/guide.md).", "leaves the package"),
])
def test_export_refuses_unshareable_text(tmp_path, extra, why):
    a = make_instance(tmp_path / "a", "a")
    add_skill(a, extra=extra)
    with pytest.raises(pkg.PackageError, match=why):
        pkg.export(a, SKILL_ID, "1.0.0", tmp_path / "out")
    assert not (tmp_path / "out").exists() and pkg.load_ledger(a)["exports"] == []


A = "Ab3dE6gH9jK2mN5pQ8sT1vW4xY7z"  # put together here, so that no secret scanner stops at this file


@pytest.mark.parametrize("secret", [
    "aws_secret_access_key = " + A + "/" + A[:11], "DB_PASSWORD=Hunter2-Garden", '"api_key": "' + A + '"', "gl" + "pat-" + A[:20],
    "gl" + "pat-" + A + ".01." + A[:9], "AI" + "za" + (A + A)[:35], "ASIA" + "IOSFODNN7ABCDEFG", "als" + "_" + A,
    "Bearer ey" + "JhbGciOiJIUzI1NiJ9.ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0." + A,
    "mysql://root:Hunter2-Garden@db.example.org/prod", "redis://:Hunter2@cache.example.org",
    "密码：Hunter2-Garden", "数据库密码是 Hunter2-Garden。", "令牌: " + A, "Token：" + A,
])
def test_a_credential_is_found_and_not_shown(secret):
    [problem] = pkg.scan_text("First line.\nUse " + secret)
    assert problem.startswith("line 2: looks like a credential")
    assert "Hunt" not in problem and A[:4] not in problem


@pytest.mark.parametrize("text", [
    "api_key = os.environ['SERVICE_KEY']", "const token = process.env.SERVICE_TOKEN", 'API_KEY = "your-key-goes-here"',
    "DB_PASSWORD=${DB_PASSWORD}", "password: <ask the owner>", "mysql://user:password@db.example.org/prod",
    "postgres://app:${DB_PASSWORD}@db.example.org", "https://example.org:8443/a@b", "max_tokens: 100000000", "key: a-long-setting-name",
    "tokenizer: cl100k_base_long", "密码：请向管理员索取，不要写进文件", "密钥由管理员保管", "The secret is that it is simple.",
])
def test_what_only_talks_about_credentials_passes(text):
    assert pkg.scan_text(text) == []


def test_the_refusals_are_what_stops_them(tmp_path, monkeypatch):
    """Instrument check: with the scan removed, the bad package exports."""
    a = make_instance(tmp_path / "a", "a")
    add_skill(a, extra="See C:\\Users\\someone\\run.py.")
    monkeypatch.setattr(pkg, "scan_text", lambda text: [])
    pkg.export(a, SKILL_ID, "1.0.0", tmp_path / "out")
    assert "C:\\Users" in (tmp_path / "out/figure-check/SKILL.md").read_text(encoding="utf-8")


def test_link_base_rewrites_links_to_public_urls(tmp_path):
    a = make_instance(tmp_path / "a", "a")
    add_skill(a, extra="See [the guide](../../../docs/guide.md#top).")
    pkg.export(a, SKILL_ID, "1.0.0", tmp_path / "out", link_base="https://example.org/repo/blob/main")
    text = (tmp_path / "out/figure-check/SKILL.md").read_text(encoding="utf-8")
    assert "(https://example.org/repo/blob/main/docs/guide.md#top)" in text


@pytest.mark.parametrize("quiz,why", [
    (None, "no quiz"),
    ({**QUIZ, "checked_by": ""}, "checked_by"),
    ({**QUIZ, "questions": QUIZ["questions"][:2]}, "3 to 5 questions"),
    ({**QUIZ, "questions": QUIZ["questions"][:2] + [{"question": "Colour?", "facts": ["magenta"]}]},
     "not in the skill text"),
    ({**QUIZ, "questions": QUIZ["questions"][:2] + [{"question": "Is it 4.5?", "facts": ["4.5"]}]},
     "gives away"),
])
def test_export_requires_a_checked_quiz(tmp_path, quiz, why):
    a = make_instance(tmp_path / "a", "a")
    add_skill(a, quiz=quiz)
    with pytest.raises(pkg.PackageError, match=why):
        pkg.export(a, SKILL_ID, "1.0.0", tmp_path / "out")


def test_install_requires_a_named_person(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    before = (b / ".agentloom/instance.json").read_text(encoding="utf-8")
    with pytest.raises(pkg.PackageError, match="named person"):
        pkg.install(b, out / "figure-check", accepted_by="  ")
    assert (b / ".agentloom/instance.json").read_text(encoding="utf-8") == before
    assert not (b / "agents/skills/domain/figure-check.md").exists()


def test_install_records_and_validates(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    res = pkg.install(b, out / "figure-check", accepted_by="Dana Reviewer")
    assert res.action == "installed" and res.path == "agents/skills/domain/figure-check.md"
    entry = load_manifest(b)["skill_packages"][0]
    assert entry["accepted_by"] == "Dana Reviewer" and entry["source"] == "sharer" and entry["quiz"] == "pending"
    text = (b / res.path).read_text(encoding="utf-8")
    assert "shared_from: sharer" in text and "package_version: 1.0.0" in text
    assert not [e for e in errors(b) if "figure-check" in e[1]]  # S1-S8 hold for the installed skill
    graph = json.loads((b / "agents/knowledge-graphs/domain-skills-graph.json").read_text(encoding="utf-8"))
    assert any(n.get("id") == SKILL_ID for n in graph["skills"])


def test_a_changed_package_is_refused(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    skill = out / "figure-check/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nextra\n", encoding="utf-8")
    with pytest.raises(pkg.PackageError, match="hash"):
        pkg.install(b, out / "figure-check", accepted_by="Dana")


def test_a_local_skill_of_the_same_name_is_not_overwritten(pair):
    a, b, out = pair
    add_skill(b, quiz=None)
    pkg.export(a, SKILL_ID, "1.0.0", out)
    with pytest.raises(pkg.PackageError, match="not installed from a package"):
        pkg.install(b, out / "figure-check", accepted_by="Dana")


def test_quiz_receipt_and_ledger(pair, tmp_path):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    pkg.install(b, out / "figure-check", accepted_by="Dana")
    assert pkg.questions(b, SKILL_ID) == [q["question"] for q in QUIZ["questions"]]

    path, failed = pkg.receipt(b, SKILL_ID, "1. 1000 points\n2. 4.5\n3. I do not know", answered_by="recv-agent")
    assert not failed["passed"] and [r["passed"] for r in failed["results"]] == [False, True, False]
    assert load_manifest(b)["skill_packages"][0]["quiz"] == "failed"
    row = pkg.ledger_record(a, failed)
    assert row["quiz"] == "failed" and not pkg.share_complete(row)

    path, data = pkg.receipt(b, SKILL_ID, GOOD_ANSWERS, answered_by="recv-agent")
    assert data["passed"] and data["attempt"] == 2 and data["accepted_by"] == "Dana"
    row = pkg.ledger_record(a, json.loads(path.read_text(encoding="utf-8")))
    assert pkg.share_complete(row) and row["recipient"] == "receiver" and row["answered_by"] == "recv-agent"
    assert [r["complete"] for r in pkg.ledger_rows(a)] == [True]

    with pytest.raises(pkg.PackageError, match="not this instance"):
        pkg.ledger_record(b, data)  # the receiver did not share it
    with pytest.raises(pkg.PackageError, match="was not exported"):
        pkg.ledger_record(a, {**data, "version": "9.9.9"})


def test_answers_as_json_list(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    pkg.install(b, out / "figure-check", accepted_by="Dana")
    answers = json.dumps(["1,000 points, 0.5%", "4.5", "figure-record write"])
    assert pkg.receipt(b, SKILL_ID, answers, answered_by="x")[1]["passed"]


def test_upgrade_stale_and_local_edits(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    pkg.install(b, out / "figure-check", accepted_by="Dana")
    pkg.ledger_record(a, pkg.receipt(b, SKILL_ID, GOOD_ANSWERS, answered_by="x")[1])

    add_skill(a, extra="4. Keep the record beside the figure.")
    pkg.export(a, SKILL_ID, "1.1.0", out / "v2")
    assert [r["stale"] for r in pkg.ledger_rows(a)] == [True]
    assert len(pkg.ledger_rows(a, stale=True)) == 1

    installed = b / "agents/skills/domain/figure-check.md"
    installed.write_text(installed.read_text(encoding="utf-8") + "\nLocal note.\n", encoding="utf-8")
    res = pkg.install(b, out / "v2/figure-check", accepted_by="Dana")
    assert res.action == "conflict" and "Local note." in installed.read_text(encoding="utf-8")
    assert (b / "agents/skills/domain/figure-check.md.agentloom-new").is_file()
    assert load_manifest(b)["skill_packages"][0]["version"] == "1.0.0"

    res = pkg.install(b, out / "v2/figure-check", accepted_by="Dana", force=True)
    assert res.action == "upgraded" and load_manifest(b)["skill_packages"][0]["version"] == "1.1.0"
    with pytest.raises(pkg.PackageError, match="not newer"):
        pkg.install(b, out / "figure-check", accepted_by="Dana")
    with pytest.raises(pkg.PackageError, match="higher version"):
        pkg.export(a, SKILL_ID, "1.0.5", out / "v3")


def test_uninstall(pair):
    a, b, out = pair
    pkg.export(a, SKILL_ID, "1.0.0", out)
    pkg.install(b, out / "figure-check", accepted_by="Dana")
    pkg.ledger_record(a, pkg.receipt(b, SKILL_ID, GOOD_ANSWERS, answered_by="x")[1])
    path, data = pkg.uninstall(b, SKILL_ID)
    assert not (b / "agents/skills/domain/figure-check.md").exists()
    assert load_manifest(b).get("skill_packages") == []
    graph = json.loads((b / "agents/knowledge-graphs/domain-skills-graph.json").read_text(encoding="utf-8"))
    assert not any(n.get("id") == SKILL_ID for n in graph["skills"])
    assert not [e for e in errors(b) if "figure-check" in e[1]]
    pkg.ledger_record(a, data)
    row = pkg.ledger_rows(a)[0]
    assert row["uninstalled"] and not row["complete"] and not row["stale"]


def test_cli_round_trip(pair, tmp_path, capsys):
    a, b, out = pair
    assert cli.main(["quiz", "check", SKILL_ID, "--root", str(a)]) == 0
    assert cli.main(["export", SKILL_ID, "--version", "1.0.0", "--out", str(out), "--root", str(a)]) == 0
    with pytest.raises(SystemExit):  # --accepted-by is required by the parser too
        cli.main(["install", str(out / "figure-check"), "--root", str(b)])
    assert cli.main(["install", str(out / "figure-check"), "--accepted-by", "Dana", "--root", str(b)]) == 0
    answers = tmp_path / "answers.md"
    answers.write_text("1. no idea\n2. no\n3. no\n", encoding="utf-8")
    assert cli.main(["receipt", SKILL_ID, "--answers", str(answers), "--answered-by", "x", "--root", str(b)]) == 1
    answers.write_text(GOOD_ANSWERS, encoding="utf-8")
    assert cli.main(["receipt", SKILL_ID, "--answers", str(answers), "--answered-by", "x", "--root", str(b)]) == 0
    receipt = b / ".agentloom/receipts/figure-check-1.0.0.json"
    assert cli.main(["ledger", "record", str(receipt), "--root", str(a)]) == 0
    capsys.readouterr()
    assert cli.main(["ledger", "list", "--root", str(a)]) == 0
    assert "complete" in capsys.readouterr().out
    assert cli.main(["export", "skill:domain:nope", "--version", "1.0.0", "--out", str(out), "--root", str(a)]) == 1


FOREIGN = SKILL.replace("skill:domain:figure-check", "skill:development:figure-check").replace(
    "audience: domain", "audience: builder")


def test_a_category_style_id_is_installed_under_the_receivers_role(tmp_path):
    """One instance names skills by category (skill:development:x), another by role
    (skill:builder:x): install gives the skill a local id and keeps the sharer's id."""
    a = make_instance(tmp_path / "sharer", "sharer")
    b = make_instance(tmp_path / "receiver", "receiver")
    src = a / "agents/skills/development/figure-check.md"
    src.parent.mkdir(parents=True)
    src.write_text(FOREIGN.replace("{extra}", ""), encoding="utf-8")
    (a / pkg.QUIZ_DIR).mkdir(parents=True, exist_ok=True)
    (a / pkg.QUIZ_DIR / "figure-check.json").write_text(json.dumps(QUIZ), encoding="utf-8")
    foreign_id = "skill:development:figure-check"
    pkg.export(a, foreign_id, "1.0.0", tmp_path / "out")

    res = pkg.install(b, tmp_path / "out/figure-check", accepted_by="Dana")
    assert res.path == "agents/skills/builder/figure-check.md"
    text = (b / res.path).read_text(encoding="utf-8")
    assert "id: skill:builder:figure-check" in text and f"source_id: {foreign_id}" in text
    entry = load_manifest(b)["skill_packages"][0]
    assert entry["id"] == foreign_id and entry["local_id"] == "skill:builder:figure-check"
    assert not [e for e in errors(b) if "figure-check" in e[1]]

    for asked in (foreign_id, "skill:builder:figure-check"):  # either id finds it
        assert pkg.questions(b, asked) == [q["question"] for q in QUIZ["questions"]]
    _, data = pkg.receipt(b, "skill:builder:figure-check", GOOD_ANSWERS, answered_by="x")
    assert data["id"] == foreign_id and data["passed"]
    assert pkg.share_complete(pkg.ledger_record(a, data))  # the sharer's ledger matches its own id

    _, gone = pkg.uninstall(b, "skill:builder:figure-check")
    graph = json.loads((b / "agents/knowledge-graphs/builder-skills-graph.json").read_text(encoding="utf-8"))
    assert gone["id"] == foreign_id and not any(n.get("id") == "skill:builder:figure-check" for n in graph["skills"])


def test_refusals_name_the_whole_reference(tmp_path):
    a = make_instance(tmp_path / "a", "a")
    add_skill(a, extra="Follows behavior:builder:notebook-editing here.", quiz=None)
    with pytest.raises(pkg.PackageError) as exc:
        pkg.export(a, SKILL_ID, "1.0.0", tmp_path / "out")
    assert "behavior:builder:notebook-editing" in str(exc.value) and "share-skill procedure" in str(exc.value)
