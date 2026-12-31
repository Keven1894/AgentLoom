"""Temporary: where does Windows put the authority, and which way of asking makes Python see it?"""
import os, ssl, subprocess, time, urllib.request, winreg
from new_authority import FORGET, SITE

ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
CURL = r"C:\Windows\System32\curl.exe"
X1 = "CABD2A79A1076A31F21D253635CB039D4329A5E8"
HOST = SITE.split("//")[1]


def ps(text, show=False):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", text], env=ENV, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if show or r.returncode:
        print("   ps exit", r.returncode, r.stdout.decode("utf-8", "replace")[-2500:], flush=True)


def state():
    out = []
    for name, hive in (("LM", winreg.HKEY_LOCAL_MACHINE), ("CU", winreg.HKEY_CURRENT_USER)):
        for store in ("AuthRoot", "Root", "CA"):
            try:
                winreg.CloseKey(winreg.OpenKey(hive, r"Software\Microsoft\SystemCertificates\%s\Certificates\%s" % (store, X1)))
                out.append(name + "/" + store)
            except OSError:
                pass
    seen = [t if t is True else sorted(t) for c, _, t in ssl.enum_certificates("ROOT") if b"ISRG Root X1" in c]
    try:
        urllib.request.urlopen(SITE, timeout=20).close()
        ok = "trusted"
    except Exception as exc:
        ok = str(exc)[:110]
    return "registry %s | python list %s | %s" % (out, seen, ok)


def sample(seconds):
    start, last = time.time(), None
    while time.time() - start < seconds:
        now = state()
        if now != last:
            print("   +%.2fs %s" % (time.time() - start, now), flush=True)
            last = now
        time.sleep(0.1)


def curl(*more):
    r = subprocess.run([CURL, "--silent", "--show-error", "--max-time", "30", "--output", "NUL", *more, SITE + "/mcp"])
    print("   curl", more, "exit", r.returncode)


CHAIN = r"""$t = New-Object Net.Sockets.TcpClient('%s', 443)
$s = New-Object Net.Security.SslStream($t.GetStream(), $false); $s.AuthenticateAsClient('%s')
$c = New-Object Security.Cryptography.X509Certificates.X509Certificate2($s.RemoteCertificate)
$x = New-Object Security.Cryptography.X509Certificates.X509Chain($%s); "$($x.Build($c)) $($x.ChainStatus.Status)"
$x.ChainElements | %% { $_.Certificate.Subject }"""
WAYS = [
    ("curl", lambda: curl()), ("curl", lambda: curl()), ("curl without a revocation check", lambda: curl("--ssl-no-revoke")),
    ("two curls, 3 s apart", lambda: (curl(), time.sleep(3), curl())),
    ("Invoke-WebRequest", lambda: ps("try { (Invoke-WebRequest -UseBasicParsing %s).StatusCode } catch { $_.Exception.Message }" % SITE, True)),
    (".NET chain, user", lambda: ps(CHAIN % (HOST, HOST, "false"), True)),
    (".NET chain, machine", lambda: ps(CHAIN % (HOST, HOST, "true"), True)),
]
print("before anything:", state(), flush=True)
for name, ask in WAYS:
    print("==", name)
    ps(FORGET)
    print("   forgotten:", state(), flush=True)
    ask()
    sample(5)
ps("Get-WinEvent -FilterHashtable @{LogName='Application'; ProviderName='Microsoft-Windows-CAPI2'; StartTime=(Get-Date).AddMinutes(-15)} "
   "-ErrorAction SilentlyContinue | ForEach-Object { \"$($_.TimeCreated.ToString('HH:mm:ss.fff')) $($_.Id) \" + $_.Message.Substring(0, [Math]::Min(170, $_.Message.Length)) }", True)
