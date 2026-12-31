"""Temporary: which way of asking makes Windows store the authority, how often?"""
import os, ssl, subprocess, sys, time
sys.path.insert(0, "src/agentloom/templates/instance/scripts")
import enroll_device
from new_authority import FORGET, SITE, known

ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
SHELL = ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
FETCH = enroll_device.FETCH


def roots():
    return {c for c, _, _ in ssl.enum_certificates("ROOT")}


def names(certs):
    return sorted(n for c in certs for n in ("ISRG Root X1", "ISRG Root X2", "Root YR", "Root YE") if n.encode() in c) or len(certs)


def shell(text):
    subprocess.run(SHELL + [text], env=dict(os.environ, AGENTLOOM_FETCH=SITE + "/mcp"), stdin=subprocess.DEVNULL)


WAYS = {"curl": lambda: subprocess.run(["C:/Windows/System32/curl.exe", "--silent", "--output", "NUL", SITE + "/mcp"]),
        "PowerShell, ends at once": lambda: shell(FETCH.rsplit("\n", 1)[0]),
        "PowerShell, stays a second": lambda: shell(FETCH)}
for gap in (6, 0):
    for name, ask in WAYS.items():
        out = []
        for _ in range(4):
            subprocess.run(SHELL + [FORGET], env=ENV, check=True, stdout=subprocess.DEVNULL)
            before = roots()
            ask()
            new = roots() - before
            try:
                out.append((names(new), known()))
            except OSError as exc:
                out.append((names(new), str(exc)[:40]))
            time.sleep(gap)
        print("RESULT gap", gap, name, out, flush=True)
