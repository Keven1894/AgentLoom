"""Temporary: how long after curl does Python see the authority?"""
import os, ssl, subprocess, time
from new_authority import FORGET, SITE, known

ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
CURL = r"C:\Windows\System32\curl.exe"


def there():
    return any(b"ISRG Root X1" in c for c, _, _ in ssl.enum_certificates("ROOT"))


for turn, (pause, curls) in enumerate([(0, 1), (0, 1), (5, 1), (5, 1), (0, 3), (5, 3)]):
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", FORGET], env=ENV, check=True, stdout=subprocess.DEVNULL)
    time.sleep(pause)
    print("turn", turn, "pause", pause, "there before:", there())
    for n in range(curls):
        t = time.time()
        code = subprocess.run([CURL, "--silent", "--show-error", "--max-time", "30", "--output", "NUL", SITE + "/mcp"]).returncode
        end = time.time()
        while not there() and time.time() - end < (12 if n == curls - 1 else 2):
            time.sleep(0.02)
        print("   curl exit %d in %.2fs; in Python's list: %s after %.2fs" % (code, end - t, there(), time.time() - end), flush=True)
    print("   trusted:", known(), flush=True)
