"""Fetching a pinned co-agenticOS release, verified, into a local cache.

``agentloom init --pack`` and ``upgrade`` read domain packs from a co-agenticOS tree. When no checkout is
given, this module supplies one: it downloads the release archive for a tag, keeps only ``domains/``, checks a
hash of what it extracted, and caches the result. Design: docs/guides/packs.md.

* **What is downloaded.** ``https://github.com/Keven1894/co-agenticOS/archive/refs/tags/<tag>.tar.gz``. Only
  ``https``, only ``github.com`` and ``codeload.github.com`` (GitHub redirects between them), a total time limit,
  and a size limit.
* **What is extracted.** Allow-listed, not "extract then look": only regular files and directories; a link, a
  device, an absolute path, a drive letter, a backslash or a ``..`` anywhere refuses the whole archive; only paths
  under ``<top>/domains/`` are written; at most 1,000 members and 20 MB.
* **What is checked.** The SHA-256 of the extracted tree (sorted relative paths and file hashes), not of the
  tarball: GitHub does not promise byte-identical archives over time. The expected hash ships in ``PACK_HASHES``
  for the releases this AgentLoom knows, or comes from the instance manifest.
* **Where it goes.** ``<cache>/co-agenticOS/<tag>/``: extracted into a temporary folder beside it and renamed into
  place only after the hash matches, so a failed or interrupted run leaves nothing half-written. A cached tree is
  re-hashed before each use.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

REPO = "Keven1894/co-agenticOS"
URL = "https://github.com/" + REPO + "/archive/refs/tags/{tag}.tar.gz"
ALLOWED_HOSTS = frozenset({"github.com", "codeload.github.com"})
TAG_RE = re.compile(r"^v\d+\.\d+\.\d+$")
MARKER = ".agentloom-release"

MAX_MEMBERS = 1000
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
CONNECT_TIMEOUT_S = 10
TOTAL_TIMEOUT_S = 60

# The co-agenticOS release this AgentLoom was released with, and the tree hash of each release it knows.
PACK_RELEASE = "v1.5.0"
PACK_HASHES = {
    "v1.2.0": "e56b096acad40545a491578e6344fa5ad93128bc260bed886cae44d83637d45e",
    "v1.3.0": "882c6fa75aef381bf1a98cf991b6a01d058de0c1326f7c61a96178f6fb6f8d09",
    "v1.4.0": "bbb913448eb847fae8d936044e3ff6c624b3dc87b791710628692cc0c1404511",
    "v1.5.0": "5aec4cef92141e1646fd67297571671484f0ec29a1a47e61da79d94181b4a5ff",
}


class FetchError(ValueError):
    """The release could not be obtained (offline, refused, timed out, malformed)."""


class IntegrityError(FetchError):
    """What was obtained is not what was expected. Never ignored."""


def log_to_stderr(message: str) -> None:
    print(message, file=sys.stderr)


def cache_root() -> Path:
    override = os.environ.get("AGENTLOOM_CACHE_DIR", "").strip()
    if override:
        return Path(override)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "agentloom" / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "agentloom"


def cached_path(tag: str) -> Path:
    return cache_root() / "packs" / "co-agenticOS" / tag


def tree_sha256(root: Path) -> str:
    """SHA-256 over the sorted ``(relative path, file SHA-256)`` of every file under ``root/domains``."""
    base = Path(root) / "domains"
    digest = hashlib.sha256()
    entries = sorted((p.relative_to(root).as_posix(), p) for p in base.rglob("*") if p.is_file())
    for rel, path in entries:
        digest.update(f"{rel}\0{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode("utf-8"))
    return digest.hexdigest()


# --- download ------------------------------------------------------------------------------

def _check_url(url: str) -> None:
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise FetchError(f"refusing to fetch {url!r}: only https from {', '.join(sorted(ALLOWED_HOSTS))}")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_opener(url: str, deadline: float) -> bytes:
    """Download ``url`` (checked), within ``deadline`` (a ``time.monotonic()`` value) and the size limit."""
    _check_url(url)
    from agentloom import __version__

    request = urllib.request.Request(url, headers={"User-Agent": f"agentloom/{__version__}"})
    opener = urllib.request.build_opener(_CheckedRedirects)
    chunks: list[bytes] = []
    total = 0
    try:
        with opener.open(request, timeout=CONNECT_TIMEOUT_S) as response:
            while True:
                if time.monotonic() > deadline:
                    raise FetchError(f"timed out after {TOTAL_TIMEOUT_S} s")
                chunk = response.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise FetchError(f"the download is larger than {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB")
                chunks.append(chunk)
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001 - urllib raises a wide family; the caller needs one message
        raise FetchError(f"{type(exc).__name__}: {exc}") from None
    return b"".join(chunks)


OPENER: Callable[[str, float], bytes] = default_opener  # replaced in tests


# --- extraction ----------------------------------------------------------------------------

def _clean_parts(name: str) -> list[str]:
    if not name or name.startswith(("/", "\\")) or "\\" in name or re.match(r"^[A-Za-z]:", name):
        raise FetchError(f"the archive has an unsafe path: {name!r}")
    parts = name.rstrip("/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise FetchError(f"the archive has an unsafe path: {name!r}")
    return parts


def safe_extract(data: bytes, destination: Path) -> int:
    """Write ``domains/`` from a release archive into ``destination``; returns the number of files written."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    try:
        archive = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise FetchError(f"the download is not a readable archive: {exc}") from None
    written = 0
    with archive:
        members = archive.getmembers()
        if len(members) > MAX_MEMBERS:
            raise FetchError(f"the archive has more than {MAX_MEMBERS} members")
        top: Optional[str] = None
        total = 0
        plan = []
        for member in members:
            parts = _clean_parts(member.name)
            if not (member.isfile() or member.isdir()):
                raise FetchError(f"the archive has a link or special file: {member.name!r}")
            top = top or parts[0]
            if parts[0] != top:
                raise FetchError("the archive has more than one top-level folder")
            if len(parts) < 2 or parts[1] != "domains":
                continue  # not a pack file: ignored, never written
            if member.isfile():
                total += member.size
                if total > MAX_UNPACKED_BYTES:
                    raise FetchError(f"the archive unpacks to more than {MAX_UNPACKED_BYTES // (1024 * 1024)} MB")
            plan.append((member, parts[1:]))
        for member, rel in plan:
            target = (root.joinpath(*rel)).resolve()
            try:
                target.relative_to(root)
            except ValueError:
                raise FetchError(f"the archive would write outside its folder: {member.name!r}") from None
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                target.write_bytes(source.read() if source else b"")
                written += 1
    if written == 0:
        raise FetchError("the archive has no domains/ folder: this is not a co-agenticOS release")
    return written


# --- obtaining a release -------------------------------------------------------------------

def _retrying(action: Callable[[], None], attempts: int = 12, pause: float = 0.25) -> None:
    """Run ``action``, retrying while Windows holds a just-written folder (virus scanner, indexer)."""
    for attempt in range(attempts):
        try:
            action()
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(pause)


def _remove(path: Path) -> None:
    def go() -> None:
        if path.exists():
            shutil.rmtree(path)

    try:
        _retrying(go)
    except OSError:
        pass  # a leftover folder is swept on a later run; it is never used


def _sweep_partials(parent: Path, max_age_s: float = 3600.0) -> None:
    """Remove staging folders that an interrupted run left behind."""
    now = time.time()
    for leftover in parent.glob(".*.partial-*"):
        try:
            if now - leftover.stat().st_mtime > max_age_s:
                _remove(leftover)
        except OSError:
            continue


def _digest(path: Path) -> str:
    """The hash of the tree at ``path``, or ``""`` when there is none that can be read."""
    try:
        return tree_sha256(path) if path.is_dir() else ""
    except OSError:
        return ""


@dataclass
class Obtained:
    path: Path
    tree_sha256: str
    how: str  # "cache" | "downloaded"


def obtain(tag: str, expected_sha256: Optional[str], *, offline: bool = False,
           log: Callable[[str], None] = log_to_stderr) -> Obtained:
    """The verified tree for ``tag``: from the cache, else downloaded (unless ``offline``).

    ``expected_sha256`` is the tree hash it must have. ``None`` means the release is trusted on first use: the
    hash that was seen is returned for the caller to record.
    """
    if not TAG_RE.match(tag or ""):
        raise FetchError(f"{tag!r} is not a release tag (vX.Y.Z)")
    cached = cached_path(tag)
    if cached.is_dir():
        digest = _digest(cached)
        if digest and (expected_sha256 is None or digest == expected_sha256):
            return Obtained(cached, digest, "cache")
        log(f"the cached co-agenticOS {tag} does not match its hash; discarding it")
        _remove(cached)
    if offline:
        raise FetchError(f"co-agenticOS {tag} is not in the cache ({cached}) and downloads are off")

    log(f"fetching co-agenticOS {tag} from github.com ...")
    data = OPENER(URL.format(tag=tag), time.monotonic() + TOTAL_TIMEOUT_S)
    cached.parent.mkdir(parents=True, exist_ok=True)
    _sweep_partials(cached.parent)
    staging = Path(tempfile.mkdtemp(prefix=f".{tag}.partial-", dir=cached.parent))
    try:
        files = safe_extract(data, staging)
        digest = tree_sha256(staging)
        if expected_sha256 is not None and digest != expected_sha256:
            raise IntegrityError(
                f"co-agenticOS {tag} does not match the expected hash (got {digest[:16]}…, "
                f"expected {expected_sha256[:16]}…): refusing it")
        (staging / MARKER).write_text(tag + "\n", encoding="utf-8")
        # Another run may put the same release there meanwhile and read it: that one stays. Only a wrong one is removed.
        there = cached.exists()
        if _digest(cached) != digest:
            if there:
                _remove(cached)
            try:
                _retrying(lambda: os.replace(staging, cached))
            except OSError as exc:
                if _digest(cached) != digest:
                    raise FetchError(f"could not move the verified release into the cache: {exc}") from None
        _remove(staging)
    except BaseException:
        _remove(staging)
        raise
    log(f"  {files} pack files, verified ({digest[:16]}…), cached in {cached}")
    return Obtained(cached, digest, "downloaded")
