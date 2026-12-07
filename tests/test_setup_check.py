"""The new-computer preflight (scripts/check_setup.py) and the setup guide `agentloom init` writes."""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import agentloom
from agentloom import lifecycle
from agentloom.instance import load_manifest

SCRIPT = "scripts/check_setup.py"
DOC = "docs/setup-check.md"
SECRET = "als_THIS_SECRET_VALUE_MUST_NEVER_BE_PRINTED_123456"


def _load(root: Path):
    """The instance's own copy of the script, imported as a module."""
    spec = importlib.util.spec_from_file_location("instance_check_setup", root / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _states(results) -> dict:
    return {label: state for state, label, _ in results}


def _message(results, label) -> str:
    return next(msg for _, lab, msg in results if lab == label)


@pytest.fixture
def instance(tmp_path):
    root = tmp_path / "hello-agent"
    lifecycle.init(root, name="Hello Agent", layer0="none", verify=False)
    return root


@pytest.fixture
def partner(tmp_path):
    root = tmp_path / "partner-agent"
    lifecycle.init(root, name="Partner Agent", layer0="none", verify=False,
                   team_of="lab-owner", service_url="https://lab.example.org/mcp")
    return root


def test_init_writes_the_preflight_and_the_guide_as_managed_files(instance):
    manifest = load_manifest(instance)
    for path in (SCRIPT, DOC):
        assert (instance / path).is_file()
        assert manifest["managed_files"][path]["owner"] == "framework"
    guide = (instance / DOC).read_text(encoding="utf-8")
    assert "Set up Hello Agent on a new computer" in guide
    assert "AGENTLOOM_AGENT_ID=hello-agent" in guide
    assert f"/tags/v{agentloom.__version__}.tar.gz" in guide
    for placeholder in ("{name}", "{id}", "{owner}", "{agentloom_version}", "{service_url}"):
        assert placeholder not in guide, placeholder


def test_the_guide_never_tells_anyone_to_pip_install_the_wrong_package(instance):
    guide = (instance / DOC).read_text(encoding="utf-8")
    for line in guide.splitlines():
        if "pip install" in line:
            assert "agentloom[runtime] @ https://github.com/" in line or "never" in line, line


def test_a_partner_guide_names_the_owner_and_the_token_and_a_solo_guide_does_not(instance, partner):
    team = (partner / DOC).read_text(encoding="utf-8")
    assert "partner in the team of `lab-owner`" in team and "AGENTLOOM_MCP_TOKEN" in team
    solo = (instance / DOC).read_text(encoding="utf-8")
    assert "AGENTLOOM_MCP_TOKEN" not in solo and "team of" not in solo
    assert "agentloom:team" not in team and "agentloom:team" not in solo, "markers are not left in the file"


def test_the_bootstrap_sends_a_new_computer_to_the_preflight_without_loosening_the_resume_rule(instance):
    text = " ".join((instance / "agents/AGENT_BOOTSTRAP.md").read_text(encoding="utf-8").split())
    assert "before you reply to the first message (a greeting included)" in text
    assert "python3 scripts/check_setup.py" in text and "docs/setup-check.md" in text
    assert text.index("is `agentloom-session resume`") < text.index("scripts/check_setup.py"), \
        "the measured resume wording comes first; the cold-start branch is additive"
    for rule in ("AGENTS.md", "CLAUDE.md", ".cursor/rules/agentloom-bootstrap.mdc"):
        assert "scripts/check_setup.py" in (instance / rule).read_text(encoding="utf-8"), rule


def test_the_script_uses_only_the_standard_library_and_old_syntax(instance):
    """It must run on a computer that has nothing installed yet, on any Python 3.8+."""
    tree = ast.parse((instance / SCRIPT).read_text(encoding="utf-8"), feature_version=(3, 8))
    allowed = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [(node.module or "").split(".")[0]]
        for name in names:
            assert name not in ("agentloom", "agentloom_runtime"), "it runs before they are installed"
            if allowed is not None:
                assert name in allowed, f"{name} is not in the standard library"


def test_on_a_bare_computer_it_fails_and_names_the_step_but_never_prints_a_secret(instance):
    (instance / ".env").write_text(
        f"AGENTLOOM_AGENT_ID=hello-agent\nAGENTLOOM_SESSION_URL=https://s.example.org\n"
        f"AGENTLOOM_SESSION_TOKEN={SECRET}\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(instance / SCRIPT)], capture_output=True, text=True, cwd=str(instance))
    out = done.stdout + done.stderr
    assert done.returncode == 1
    assert "[FAIL] .venv" in out and "docs/setup-check.md" in out
    assert "never `pip install agentloom`" in out
    assert SECRET not in out and "THIS_SECRET" not in out


def test_a_missing_env_is_reported(instance):
    check = _load(instance)
    results = check.check_env(instance, load_manifest(instance), environ={})
    assert _states(results) == {".env": "FAIL"}
    assert "docs/setup-check.md" in _message(results, ".env")


def test_a_local_sqlite_instance_needs_only_its_id_and_says_memory_stays_here(instance):
    check = _load(instance)
    (instance / ".env").write_text("AGENTLOOM_AGENT_ID=hello-agent\nAGENTLOOM_DB_DRIVER=sqlite\n", encoding="utf-8")
    results = check.check_env(instance, load_manifest(instance), environ={})
    assert _states(results) == {".env": "ok"}
    assert "stays on this computer" in _message(results, ".env")


def test_no_session_store_at_all_is_a_failure_because_the_runtime_would_default_to_mysql_and_crash(instance):
    check = _load(instance)
    (instance / ".env").write_text("AGENTLOOM_AGENT_ID=hello-agent\n", encoding="utf-8")
    results = check.check_env(instance, load_manifest(instance), environ={})
    assert _states(results) == {".env": "FAIL"}
    assert "AGENTLOOM_DB_DRIVER=sqlite" in _message(results, ".env")
    # the other ways to name a store are all accepted
    for line in ("DATABASE_URL=sqlite:///.agentloom/local.db", "DATABASE_URL=mysql://u:p@h/db"):
        (instance / ".env").write_text("AGENTLOOM_AGENT_ID=hello-agent\n" + line + "\n", encoding="utf-8")
        assert _states(check.check_env(instance, load_manifest(instance), environ={})) == {".env": "ok"}


def test_the_wrong_agent_id_is_caught(instance):
    check = _load(instance)
    (instance / ".env").write_text("AGENTLOOM_AGENT_ID=someone-else\n", encoding="utf-8")
    results = check.check_env(instance, load_manifest(instance), environ={})
    assert _states(results)[".env"] == "FAIL"
    assert "'someone-else'" in _message(results, ".env") and "'hello-agent'" in _message(results, ".env")


def test_a_session_service_needs_a_token_that_looks_like_one(instance):
    check = _load(instance)
    env = instance / ".env"
    env.write_text("AGENTLOOM_AGENT_ID=hello-agent\nAGENTLOOM_SESSION_URL=https://s.example.org\n", encoding="utf-8")
    assert "AGENTLOOM_SESSION_TOKEN is empty" in _message(
        check.check_env(instance, load_manifest(instance), environ={}), ".env")
    env.write_text("AGENTLOOM_AGENT_ID=hello-agent\nAGENTLOOM_SESSION_URL=https://s.example.org\n"
                   "AGENTLOOM_SESSION_TOKEN=not-a-token\n", encoding="utf-8")
    message = _message(check.check_env(instance, load_manifest(instance), environ={}), ".env")
    assert "does not start with 'als_'" in message and "not-a-token" not in message


def test_a_mysql_store_needs_its_connection_keys(instance):
    check = _load(instance)
    (instance / ".env").write_text("AGENTLOOM_AGENT_ID=hello-agent\nAGENTLOOM_DB_DRIVER=mysql\n"
                                   "AGENTLOOM_DB_HOST=db\n", encoding="utf-8")
    message = _message(check.check_env(instance, load_manifest(instance), environ={}), ".env")
    for key in ("AGENTLOOM_DB_NAME", "AGENTLOOM_DB_USER", "AGENTLOOM_DB_PASSWORD"):
        assert key in message
    assert "AGENTLOOM_DB_HOST" not in message


def test_a_partner_needs_the_team_token_and_the_message_names_the_variable_not_a_value(partner):
    check = _load(partner)
    manifest = load_manifest(partner)
    (partner / ".env").write_text("AGENTLOOM_AGENT_ID=partner-agent\nAGENTLOOM_DB_DRIVER=sqlite\n"
                                  "AGENTLOOM_MCP_TOKEN=\n", encoding="utf-8")
    results = check.check_env(partner, manifest, environ={})
    assert _states(results)[".env"] == "FAIL"
    assert "AGENTLOOM_MCP_TOKEN is empty" in _message(results, ".env") and "lab-owner" in _message(results, ".env")
    (partner / ".env").write_text(f"AGENTLOOM_AGENT_ID=partner-agent\nAGENTLOOM_DB_DRIVER=sqlite\n"
                                  f"AGENTLOOM_MCP_TOKEN={SECRET}\n", encoding="utf-8")
    results = check.check_env(partner, manifest, environ={})
    assert _states(results) == {".env": "ok"}
    assert SECRET not in repr(results)


def test_a_token_exported_in_the_shell_counts_and_a_differing_one_is_warned_about(partner):
    check = _load(partner)
    manifest = load_manifest(partner)
    (partner / ".env").write_text("AGENTLOOM_AGENT_ID=partner-agent\nAGENTLOOM_DB_DRIVER=sqlite\n", encoding="utf-8")
    assert _states(check.check_env(partner, manifest, environ={"AGENTLOOM_MCP_TOKEN": "from-shell"})) == {".env": "ok"}
    (partner / ".env").write_text("AGENTLOOM_AGENT_ID=partner-agent\nAGENTLOOM_DB_DRIVER=sqlite\n"
                                  "AGENTLOOM_MCP_TOKEN=from-file\n", encoding="utf-8")
    results = check.check_env(partner, manifest, environ={"AGENTLOOM_MCP_TOKEN": "from-shell"})
    assert _states(results) == {".env": "ok", "shell env": "warn"}
    assert "AGENTLOOM_MCP_TOKEN" in _message(results, "shell env")
    assert "from-shell" not in repr(results) and "from-file" not in repr(results)


def test_the_python_floor():
    spec = importlib.util.spec_from_file_location("tmpl_check", lifecycle.TEMPLATES / SCRIPT)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    assert _states(check.check_python((3, 12, 1), has_uv=False)) == {"python": "ok"}
    assert _states(check.check_python((3, 9, 6), has_uv=True)) == {"python": "warn"}
    assert _states(check.check_python((3, 9, 6), has_uv=False)) == {"python": "FAIL"}


def test_the_python_that_counts_is_the_venv_one_when_it_exists(tmp_path):
    spec = importlib.util.spec_from_file_location("tmpl_check3", lifecycle.TEMPLATES / SCRIPT)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    # no .venv: this interpreter is what we have
    assert check.interpreter_version(tmp_path) == tuple(sys.version_info[:3])
    # a .venv python wins over the interpreter running the script (an old system python is fine)
    fake = check.venv_bin(tmp_path, "python")
    fake.parent.mkdir(parents=True)
    fake.write_text("#!/bin/sh\necho 3 12 4\n")
    fake.chmod(0o755)
    assert check.interpreter_version(tmp_path) == (3, 12, 4)
    # a broken .venv python falls back instead of crashing
    fake.write_text("#!/bin/sh\nexit 1\n")
    assert check.interpreter_version(tmp_path) == tuple(sys.version_info[:3])


def test_windows_looks_for_scripts_not_bin(tmp_path):
    spec = importlib.util.spec_from_file_location("tmpl_check2", lifecycle.TEMPLATES / SCRIPT)
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    assert check.venv_bin(tmp_path, "agentloom-session", "Windows") == tmp_path / ".venv/Scripts/agentloom-session.exe"
    assert check.venv_bin(tmp_path, "agentloom-session", "Darwin") == tmp_path / ".venv/bin/agentloom-session"


def test_an_installed_but_older_framework_is_a_warning_naming_both_versions(instance, monkeypatch):
    check = _load(instance)
    manifest = load_manifest(instance)
    manifest["framework"] = {"agentloom": "99.0.0", "agentloom_runtime": "99.0.0"}
    for name in ("python", "agentloom-session", "agentloom"):
        path = check.venv_bin(instance, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    class Done:
        returncode, stdout = 0, "3.9.0 0.8.0\n"

    monkeypatch.setattr(check.subprocess, "run", lambda *a, **k: Done())
    results = check.check_packages(instance, manifest)
    assert _states(results) == {"packages": "warn"}
    message = _message(results, "packages")
    assert "agentloom 3.9.0" in message and "99.0.0" in message and "agentloom-runtime 0.8.0" in message


def test_matching_versions_are_ok(instance, monkeypatch):
    check = _load(instance)
    manifest = load_manifest(instance)
    manifest["framework"] = {"agentloom": "3.9.0", "agentloom_runtime": "0.8.0"}
    for name in ("python", "agentloom-session", "agentloom"):
        path = check.venv_bin(instance, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    class Done:
        returncode, stdout = 0, "3.9.0 0.8.0\n"

    monkeypatch.setattr(check.subprocess, "run", lambda *a, **k: Done())
    assert _states(check.check_packages(instance, manifest)) == {"packages": "ok"}


def test_upgrade_updates_the_script_while_it_is_unedited_and_keeps_an_edit(instance, monkeypatch, tmp_path):
    import shutil

    copy = tmp_path / "templates"
    shutil.copytree(lifecycle.TEMPLATES, copy)
    monkeypatch.setattr(lifecycle, "TEMPLATES", copy)
    (copy / "scripts" / "check_setup.py").write_text("# a newer preflight\n", encoding="utf-8")
    actions = {a.path: a.action for a in lifecycle.upgrade(instance, check=True).actions}
    assert actions[SCRIPT] == "updated" and actions[DOC] == "unchanged"
    lifecycle.upgrade(instance)
    assert (instance / SCRIPT).read_text(encoding="utf-8") == "# a newer preflight\n"

    (instance / DOC).write_text("our own setup notes\n", encoding="utf-8")
    assert {a.path: a.action for a in lifecycle.upgrade(instance).actions}[DOC] == "kept"
    assert (instance / DOC).read_text(encoding="utf-8") == "our own setup notes\n"


def test_an_instance_that_did_not_record_the_files_is_not_given_them(tmp_path):
    """`upgrade` never pushes new framework files into an existing instance on its own."""
    import json

    root = tmp_path / "existing"
    (root / ".agentloom").mkdir(parents=True)
    (root / ".agentloom/instance.json").write_text(json.dumps(
        {"schema_version": 1, "instance": {"id": "existing"}}), encoding="utf-8")
    lifecycle.upgrade(root)
    assert not (root / SCRIPT).exists() and not (root / DOC).exists()
