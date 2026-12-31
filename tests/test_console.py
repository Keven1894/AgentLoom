"""Our programs talk UTF-8 through pipes, also where the system's own encoding is another one (Windows)."""

import io
import os
import subprocess
import sys

from agentloom import console, lifecycle


def test_a_terminal_keeps_its_encoding(monkeypatch):
    monkeypatch.setenv("PYTHONIOENCODING", "")
    monkeypatch.setattr(sys, "stdin", None)  # a service has none
    for name in ("stdout", "stderr"):
        monkeypatch.setattr(sys, name, io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    console.use_utf8()
    assert (sys.stdout.encoding, sys.stderr.encoding, os.environ["PYTHONIOENCODING"]) == ("cp1252", "utf-8", "")
    print("ä →", end="", flush=True)
    assert sys.stdout.buffer.getvalue() == b"\xe4 ?"


def test_programs_work_where_pipes_have_another_encoding(tmp_path):
    root = tmp_path / "ana"
    lifecycle.init(root, name="ana", layer0="none", verify=False)
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "en_US.ISO8859-1", "AGENTLOOM_REPO_ROOT": str(root)}
    env.pop("PYTHONIOENCODING", None)

    def run(*command):
        done = subprocess.run([sys.executable, *command], cwd=root, env=env, capture_output=True)
        assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
        return done.stdout.decode("utf-8")

    assert "—" in run("-m", "agentloom.kg.validate_all")
    # and a program that ours start
    (root / "second.py").write_text("print('✅ 完成')", encoding="utf-8")
    (root / "first.py").write_text("from agentloom.console import use_utf8; import subprocess, sys; use_utf8(); print('价目表 →', flush=True)\n"
                                   "subprocess.run([sys.executable, 'second.py'], check=True)", encoding="utf-8")
    assert run("first.py").splitlines() == ["价目表 →", "✅ 完成"]
