"""Temporary: which way of asking makes Windows store the authority, how often?"""
import os, ssl, subprocess, sys
sys.path.insert(0, "src/agentloom/templates/instance/scripts")
import enroll_device
from new_authority import FORGET, SITE

ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
SHELL = ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
FETCH = enroll_device.FETCH


def there():
    return any(b"ISRG Root X1" in c for c, _, _ in ssl.enum_certificates("ROOT"))


def shell(text):
    subprocess.run(SHELL + [text], env=dict(os.environ, AGENTLOOM_FETCH=SITE + "/mcp"), stdin=subprocess.DEVNULL)


WAYS = {"curl": lambda: subprocess.run(["C:/Windows/System32/curl.exe", "--silent", "--output", "NUL", SITE + "/mcp"]),
        "PowerShell, ends at once": lambda: shell(FETCH.rsplit("\n", 1)[0]),
        "PowerShell, stays a second": lambda: shell(FETCH)}
for name, ask in WAYS.items():
    found = []
    for _ in range(10):
        subprocess.run(SHELL + [FORGET], env=ENV, check=True, stdout=subprocess.DEVNULL)
        assert not there()
        ask()
        found.append(there())
    print(name, sum(found), "of", len(found), flush=True)
