"""Our programs talk UTF-8 through pipes, also where the system's own encoding is another one (Windows)."""

import json
import os
import subprocess
import sys

from agentloom import lifecycle


def test_programs_work_where_pipes_have_another_encoding(tmp_path):
    root = tmp_path / "ana"
    lifecycle.init(root, name="ana", layer0="none", verify=False)
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "en_US.ISO8859-1", "AGENTLOOM_REPO_ROOT": str(root)}
    env.pop("PYTHONIOENCODING", None)
    text = "价目表 → 客户"
    (root / "node.json").write_text(json.dumps({
        "id": "knowledge:domain:price-list", "name": text, "type": "knowledge", "description": text}, ensure_ascii=False), encoding="utf-8")

    def run(*command, given=None):
        done = subprocess.run([sys.executable, *command], cwd=root, env=env, capture_output=True, input=given)
        assert b"UnicodeEncodeError" not in done.stderr and b"UnicodeDecodeError" not in done.stderr, done.stderr.decode("utf-8", "replace")
        return done.stdout.decode("utf-8")

    # prints a character that a Windows pipe cannot carry, itself and in a program that it starts
    code = ("from agentloom.console import use_utf8; import subprocess, sys; use_utf8(); print('价目表 →', flush=True); "
            "subprocess.run([sys.executable, '-c', 'print(\"✅ 完成\")'], check=True)")
    assert run("-c", code).split("\n")[:2] == ["价目表 →", "✅ 完成"]
    assert "ana" in run("-m", "agentloom.cli", "show")
