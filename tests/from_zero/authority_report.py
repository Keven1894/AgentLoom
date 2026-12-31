"""Temporary: why does Windows not fetch the authority?"""
import os, ssl, subprocess, time
from new_authority import SITE, known

ENV = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
CURL = r"C:\Windows\System32\curl.exe"


def run(*cmd, last=40):
    t = time.time()
    r = subprocess.run(cmd, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
    lines = r.stdout.decode("utf-8", "replace").splitlines()
    print("$", cmd[-1][:150].replace("\n", " "), "-> exit", r.returncode, "in %.1fs" % (time.time() - t))
    print("\n".join("   " + x[:220] for x in lines[-last:]), flush=True)


def ps(text, last=40):
    run("powershell", "-NoProfile", "-NonInteractive", "-Command", text, last=last)


def look(title):
    print("==", title)
    run(CURL, "-v", "--max-time", "30", "--output", "NUL", "--no-progress-meter", SITE + "/mcp", last=14)
    for store in ("ROOT", "CA"):
        found = [c for c, _, _ in ssl.enum_certificates(store)]
        print("   Python sees", len(found), "in", store, "of these ISRG:", sum(b"ISRG Root X1" in c for c in found), "X1,",
              sum(b"Root YR" in c for c in found), "YR")
    print("   Python trusts the site:", known(), flush=True)


KEYS = r"""foreach ($k in 'HKLM:\Software\Policies\Microsoft\SystemCertificates\AuthRoot',
 'HKLM:\Software\Microsoft\SystemCertificates\AuthRoot\AutoUpdate') { $k; if (Test-Path $k) { $i = Get-Item $k
 foreach ($n in $i.Property) { $v = $i.GetValue($n); if ($v -is [byte[]]) { "  $n : $($v.Length) bytes" } else { "  $n : $v" } } } else { '  no such key' } }"""
ps(KEYS)
look("as the test left it")
ps(r"""$c = New-Object Net.Sockets.TcpClient('valid.x1.test-certs.letsencrypt.org', 443)
$s = New-Object Net.Security.SslStream($c.GetStream(), $false, { param($o, $cert, $chain, $e) "errors: $e" | Out-Host
 $chain.ChainElements | ForEach-Object { "  $($_.Certificate.Subject) [$($_.Certificate.Thumbprint)] $($_.ChainElementStatus.Status)" | Out-Host }; $true })
$s.AuthenticateAsClient('valid.x1.test-certs.letsencrypt.org')""")
run("certutil", "-verifyCTL", "AuthRoot", "CABD2A79A1076A31F21D253635CB039D4329A5E8", last=12)
ps("Restart-Service cryptsvc -Force; (Get-Service cryptsvc).Status")
look("after a restart of the certificate service")
ps(r"""$k = 'HKLM:\Software\Microsoft\SystemCertificates\AuthRoot\AutoUpdate'
if (Test-Path $k) { Remove-Item $k -Recurse }; Restart-Service cryptsvc -Force""")
look("after its cached list is gone too")
ps(KEYS)
