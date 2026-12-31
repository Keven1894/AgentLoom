"""Windows: a computer that has never met the server's certificate authority can still register with it.

Windows fetches an authority when a program of its own first needs it; Python sees only those that are there. GitHub's
machines know them all and are told not to fetch any, so this one forgets Let's Encrypt and goes back to what Windows does
by itself. That needs administrator rights and changes the machine: it runs only there, never on somebody's computer.
"""

from __future__ import annotations

import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://valid.x1.test-certs.letsencrypt.org"  # kept by Let's Encrypt for such tests
SCRIPT = Path(__file__).resolve().parents[2] / "src/agentloom/templates/instance/scripts/enroll_device.py"
FORGET = """$ErrorActionPreference = 'Stop'
foreach ($store in 'Root', 'AuthRoot') {
  Get-ChildItem "Cert:\\LocalMachine\\$store" | Where-Object Subject -match 'ISRG|Internet Security Research Group' |
    ForEach-Object { Write-Output "forgets $($_.Subject)"; Remove-Item $_.PSPath -ErrorAction SilentlyContinue }
}
$policy = 'HKLM:\\Software\\Policies\\Microsoft\\SystemCertificates\\AuthRoot'
if ((Get-ItemProperty $policy -ErrorAction SilentlyContinue).DisableRootAutoUpdate) {
  Remove-ItemProperty $policy DisableRootAutoUpdate; Write-Output 'fetches authorities again'
}"""


def known() -> bool:
    try:
        urllib.request.urlopen(SITE, timeout=60, context=ssl.create_default_context()).close()  # Python keeps its first one
    except urllib.error.URLError as exc:
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            raise
        return False
    return True


def register(env: dict) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", FORGET], check=True, env=env)
    assert not known(), "this machine still knows the authority, so this proves nothing"
    for _ in range(4):
        done = subprocess.run([sys.executable, str(SCRIPT), "--device", "laptop", "--member", "ana", "--server", SITE],
                              stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        print(done.stdout, done.stderr, flush=True)
        if "answered HTTP" in done.stderr or "CERTIFICATE_VERIFY_FAILED" in done.stderr:
            break  # anything else is the network or the site: ask again
        time.sleep(5)
    assert "answered HTTP" in done.stderr, "the script did not get past the certificate"  # no team server there, but an answer
    assert known(), "Windows did not store the authority, so the next program would fail"


def main() -> int:
    if os.name != "nt" or os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("only for GitHub's Windows machines: it removes certificate authorities")
    # Started from PowerShell 7, Windows PowerShell inherits its module path and then has no Cert: drive.
    env = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    for _ in range(5):  # finds a way that works only sometimes
        register(env)
    print("A new Windows computer can register.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
