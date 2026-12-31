"""Fetching a pinned co-agenticOS release: verified, cached, never half-written, never from the workbench."""

from __future__ import annotations

import io
import json
import os
import socket
import tarfile
import time
from pathlib import Path

import pytest

from agentloom import lifecycle, packfetch, packs
from agentloom.instance import load_manifest

from test_packs import _co_agenticos  # the demo pack tree used by the other pack tests

TAG = "v9.9.9"


def tarball(co: Path, *, top: str = "co-agenticOS-9.9.9", extra=(), only_domains: bool = False) -> bytes:
    """A release archive of ``co``'s ``domains/`` (plus a README outside it), as GitHub makes them."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tf:
        top_dir = tarfile.TarInfo(top)
        top_dir.type = tarfile.DIRTYPE
        tf.addfile(top_dir)
        for path in sorted(co.rglob("*")):
            rel = path.relative_to(co).as_posix()
            info = tarfile.TarInfo(f"{top}/{rel}")
            if path.is_dir():
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                data = path.read_bytes()
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        if not only_domains:
            data = b"# not a pack file\n"
            info = tarfile.TarInfo(f"{top}/README.md")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        for member, payload in extra:
            tf.addfile(member, io.BytesIO(payload) if payload is not None else None)
    return buffer.getvalue()


class Net:
    def __init__(self, data: bytes):
        self.data = data
        self.calls: list[str] = []

    def __call__(self, url: str, deadline: float) -> bytes:
        self.calls.append(url)
        return self.data


@pytest.fixture
def world(tmp_path, monkeypatch):
    co = _co_agenticos(tmp_path)
    monkeypatch.delenv("AGENTLOOM_CO_AGENTICOS", raising=False)
    monkeypatch.delenv("AGENTLOOM_OFFLINE", raising=False)
    monkeypatch.setenv("AGENTLOOM_CACHE_DIR", str(tmp_path / "cache"))
    net = Net(tarball(co))
    monkeypatch.setattr(packfetch, "OPENER", net)
    monkeypatch.setattr(packfetch, "PACK_RELEASE", TAG)
    monkeypatch.setitem(packfetch.PACK_HASHES, TAG, packfetch.tree_sha256(co))
    return type("World", (), {"co": co, "net": net, "tmp": tmp_path})


def instance_files(root: Path) -> dict[str, bytes]:
    out = {}
    for base in ("docs/governance", "agents/skills/domain"):
        for p in sorted((root / base).rglob("*")):
            if p.is_file():
                out[p.relative_to(root).as_posix()] = p.read_bytes().replace(b"\r\n", b"\n")
    return out


def init(root: Path, **kw):
    return lifecycle.init(root, name="Agent", layer0="none", verify=False, packs=("demo",), **kw)


# --- resolution order --------------------------------------------------------------------------

def test_a_download_then_the_cache(world):
    first = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert first.how == "downloaded" and first.tag == TAG and len(world.net.calls) == 1
    assert world.net.calls[0].endswith(f"/archive/refs/tags/{TAG}.tar.gz")
    again = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert again.how == "cache" and len(world.net.calls) == 1  # no second download
    assert again.tree_sha256 == first.tree_sha256 == packfetch.PACK_HASHES[TAG]
    assert (first.path / packfetch.MARKER).read_text(encoding="utf-8").strip() == TAG
    assert not [p for p in first.path.parent.iterdir() if ".partial-" in p.name]
    assert not (first.path / "README.md").exists()  # only domains/ is kept; the archive's other files are not


def test_a_checkout_beats_the_cache_and_the_network(world, monkeypatch):
    packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)  # fills the cache
    world.net.calls.clear()
    by_arg = packs.resolve_co_agenticos(world.co, tag=TAG)
    assert by_arg.how == "checkout" and by_arg.path == world.co.resolve()
    monkeypatch.setenv("AGENTLOOM_CO_AGENTICOS", str(world.co))
    by_env = packs.resolve_co_agenticos(tag=TAG)
    assert by_env.how == "checkout" and world.net.calls == []


def test_an_unusable_tag_is_unavailable_not_an_error(world):
    for tag in (None, "main", "v1.2", "../v1.2.0"):
        res = packs.resolve_co_agenticos(tag=tag)
        assert res.path is None and res.how == "unavailable" and world.net.calls == []


# --- the instance that comes out ---------------------------------------------------------------

def test_a_fetched_instance_equals_one_made_from_a_checkout(world):
    fetched, checked_out = world.tmp / "fetched", world.tmp / "checkout"
    init(fetched)
    init(checked_out, co_agenticos=world.co)
    assert instance_files(fetched) == instance_files(checked_out) and instance_files(fetched)
    entry = load_manifest(fetched)["packs"][0]
    assert entry["version"] == TAG and entry["tree_sha256"] == packfetch.PACK_HASHES[TAG]
    assert "tree_sha256" not in load_manifest(checked_out)["packs"][0]  # nothing was verified there


def test_the_download_is_announced(world, capsys):
    init(world.tmp / "a")
    err = capsys.readouterr().err
    assert f"fetching co-agenticOS {TAG} from github.com" in err and "verified" in err


# --- integrity ----------------------------------------------------------------------------------

def test_a_changed_archive_is_refused_and_nothing_is_kept(world):
    """One file differs from the release whose hash ships: refused, and the cache stays empty."""
    (world.co / "domains" / "demo" / "governance.md").write_text("# Demo governance: nobody approves.", encoding="utf-8")
    world.net.data = tarball(world.co)
    res = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert res.path is None and res.integrity_failed and "refusing" in res.reason
    cache = packfetch.cached_path(TAG)
    assert not cache.exists()
    assert not (cache.parent.exists() and [p for p in cache.parent.iterdir() if p.name.startswith(".")])


def test_the_check_is_what_refuses_it(world, monkeypatch):
    """Instrument check: with the comparison removed, the changed archive is accepted."""
    (world.co / "domains" / "demo" / "governance.md").write_text("# changed\n", encoding="utf-8")
    world.net.data = tarball(world.co)
    monkeypatch.setitem(packfetch.PACK_HASHES, TAG, None)  # no expected hash: first use is trusted
    res = packs.resolve_co_agenticos(tag=TAG, trust_new=True, log=lambda s: None)
    assert res.path is not None and res.tree_sha256 != packfetch.tree_sha256(_co_agenticos(world.tmp / "other"))


def test_a_tampered_cache_is_discarded_and_fetched_again(world):
    first = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    (first.path / "domains" / "demo" / "governance.md").write_text("# tampered\n", encoding="utf-8")
    again = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert again.how == "downloaded" and len(world.net.calls) == 2
    assert again.tree_sha256 == packfetch.PACK_HASHES[TAG]
    assert "tampered" not in (again.path / "domains" / "demo" / "governance.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("at_the_last_moment", [False, True])
def test_a_release_that_another_run_cached_meanwhile_is_kept(world, monkeypatch, at_the_last_moment):
    """Two people set up on one computer, or two windows: the second must not delete what the first is reading."""
    cached = packfetch.cached_path(TAG)

    def other_run():
        packfetch.safe_extract(world.net.data, cached)
        (cached / "theirs").write_text("still here")

    if at_the_last_moment:
        replace = os.replace
        monkeypatch.setattr(packfetch.os, "replace", lambda a, b: (cached.exists() or other_run(), replace(a, b)))
        monkeypatch.setattr(packfetch.time, "sleep", lambda s: None)
    else:
        monkeypatch.setattr(packfetch, "OPENER", lambda url, deadline: (other_run(), world.net.data)[1])
    got = packfetch.obtain(TAG, packfetch.PACK_HASHES[TAG], log=lambda m: None)
    assert got.path == cached and (cached / "theirs").read_text() == "still here"
    assert packfetch.tree_sha256(cached) == got.tree_sha256 and not list(cached.parent.glob(".*partial*"))


def test_a_tampered_cache_offline_is_refused_not_used(world):
    first = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    (first.path / "domains" / "demo" / "governance.md").write_text("# tampered\n", encoding="utf-8")
    res = packs.resolve_co_agenticos(tag=TAG, offline=True, log=lambda s: None)
    assert res.path is None and "not in the cache" in res.reason


def test_a_wrong_shipped_hash_refuses_a_good_archive(world, monkeypatch):
    monkeypatch.setitem(packfetch.PACK_HASHES, TAG, "0" * 64)
    res = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert res.path is None and res.integrity_failed


# --- hostile archives ---------------------------------------------------------------------------

def _info(name, kind=tarfile.REGTYPE, size=0, link=""):
    info = tarfile.TarInfo(name)
    info.type, info.size, info.linkname = kind, size, link
    return info


HOSTILE = {
    "a symlink": lambda: [(_info("co-agenticOS-9.9.9/domains/x", tarfile.SYMTYPE, link="/etc/passwd"), None)],
    "a hard link": lambda: [(_info("co-agenticOS-9.9.9/domains/x", tarfile.LNKTYPE, link="domains/demo/README.md"), None)],
    # one file per depth, so wherever an escape would land (up to 6 folders above the staging folder) is checked
    "dot-dot": lambda: [(_info("co-agenticOS-9.9.9/domains/" + "../" * depth + f"escape_{depth}.txt", size=1), b"x")
                        for depth in range(2, 9)],
    "an absolute path": lambda: [(_info("/etc/escape.txt", size=1), b"x")],
    "a drive letter": lambda: [(_info("C:/escape.txt", size=1), b"x")],
    "a backslash": lambda: [(_info("co-agenticOS-9.9.9\\domains\\escape.txt", size=1), b"x")],
    "a second top folder": lambda: [(_info("other/domains/x.md", size=1), b"x")],
    "a device": lambda: [(_info("co-agenticOS-9.9.9/domains/dev", tarfile.CHRTYPE), None)],
    "too many members": lambda: [(_info(f"co-agenticOS-9.9.9/domains/many/{i}.md", size=1), b"x")
                                 for i in range(packfetch.MAX_MEMBERS + 1)],
    "too much data": lambda: [(_info("co-agenticOS-9.9.9/domains/big.bin", size=packfetch.MAX_UNPACKED_BYTES + 1),
                               b"\0" * (packfetch.MAX_UNPACKED_BYTES + 1))],
}


@pytest.mark.parametrize("kind", sorted(HOSTILE))
def test_a_hostile_archive_is_refused_and_writes_nothing(world, kind):
    world.net.data = tarball(world.co, extra=HOSTILE[kind]())
    res = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert res.path is None and not res.integrity_failed and res.reason  # refused, with a reason
    cache = packfetch.cached_path(TAG)
    assert not cache.exists()
    assert not [p for p in cache.parent.iterdir() if p.name.startswith(".")] if cache.parent.exists() else True
    escaped = [p for p in world.tmp.parent.rglob("escape*.txt")]  # in this test's folder or any above it
    assert escaped == [], escaped


def test_an_archive_without_domains_and_an_unreadable_one_are_refused(world):
    world.net.data = tarball(world.co, only_domains=False, top="x")[:50]  # truncated
    assert packs.resolve_co_agenticos(tag=TAG, log=lambda s: None).path is None
    empty = io.BytesIO()
    with tarfile.open(fileobj=empty, mode="w:gz") as tf:
        data = b"hi"
        info = tarfile.TarInfo("co-agenticOS-9.9.9/README.md")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    world.net.data = empty.getvalue()
    res = packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert res.path is None and "no domains/" in res.reason
    assert not packfetch.cached_path(TAG).exists()


def test_only_https_from_github_is_fetched():
    for url in ("http://github.com/x", "https://example.org/x", "https://github.com.evil.example/x", "file:///etc/passwd"):
        with pytest.raises(packfetch.FetchError):
            packfetch._check_url(url)
    packfetch._check_url("https://github.com/Keven1894/co-agenticOS/archive/refs/tags/v1.2.0.tar.gz")
    packfetch._check_url("https://codeload.github.com/Keven1894/co-agenticOS/tar.gz/v1.2.0")


def test_an_interrupted_run_leaves_nothing_and_old_leftovers_are_swept(world):
    parent = packfetch.cached_path(TAG).parent
    parent.mkdir(parents=True)
    stale = parent / f".{TAG}.partial-old"
    stale.mkdir()
    (stale / "x").write_text("x")
    os.utime(stale, (time.time() - 7200, time.time() - 7200))
    fresh = parent / f".{TAG}.partial-recent"
    fresh.mkdir()
    packs.resolve_co_agenticos(tag=TAG, log=lambda s: None)
    assert not stale.exists() and fresh.exists()  # an hour-old leftover goes; a recent one may be another run's


# --- offline, doctor, the workbench -------------------------------------------------------------

def test_offline_never_opens_a_socket(world, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a socket was opened")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(packfetch, "OPENER", packfetch.default_opener)  # the real downloader, which must not run
    res = packs.resolve_co_agenticos(tag=TAG, offline=True)
    assert res.path is None and "downloads are off" in res.reason
    monkeypatch.setenv("AGENTLOOM_OFFLINE", "1")
    assert packs.resolve_co_agenticos(tag=TAG).path is None
    with pytest.raises(SystemExit, match="none could be obtained"):
        init(world.tmp / "a")


def test_doctor_fetches_a_missing_pack_and_offline_it_only_warns(world):
    root = world.tmp / "agent"
    init(root)
    import shutil

    shutil.rmtree(packfetch.cached_path(TAG))
    world.net.calls.clear()
    checks = {name: (state, detail) for name, state, detail in lifecycle.doctor(root, offline=True)}
    assert checks["packs"][0] == "warn" and "not checked" in checks["packs"][1] and world.net.calls == []
    checks = {name: (state, detail) for name, state, detail in lifecycle.doctor(root)}
    assert checks["packs"][0] == "ok" and f"checked against co-agenticOS {TAG}" in checks["packs"][1]
    assert len(world.net.calls) == 1
    assert packfetch.cached_path(TAG).is_dir()


def test_doctor_changes_nothing_in_the_instance(world):
    root = world.tmp / "agent"
    init(root)
    import shutil

    shutil.rmtree(packfetch.cached_path(TAG))
    before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()
              and ".agentloom/local.db" not in p.as_posix()}
    lifecycle.doctor(root)
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()
             and ".agentloom/local.db" not in p.as_posix()}
    assert before == after


def test_the_workbench_path_never_downloads(world):
    root = world.tmp / "agent"
    init(root)
    import shutil

    shutil.rmtree(packfetch.cached_path(TAG))
    world.net.calls.clear()
    report = lifecycle.upgrade(root, check=True, session_store=False, fetch=False)
    assert world.net.calls == [] and "not checked" in report.packs
    from agentloom.workbench import app

    source = Path(app.__file__).read_text(encoding="utf-8")
    assert "fetch=False" in source  # the workbench's own call says so


# --- releases this AgentLoom has no hash for ---------------------------------------------------------

def test_an_unknown_release_needs_an_explicit_trust(world, monkeypatch):
    monkeypatch.delitem(packfetch.PACK_HASHES, TAG)
    res = packs.resolve_co_agenticos(tag=TAG)
    assert res.path is None and "--trust-new-pack-release" in res.reason and world.net.calls == []
    with pytest.raises(SystemExit, match="--trust-new-pack-release"):
        init(world.tmp / "a")


def test_trust_on_first_use_records_the_hash_and_later_runs_check_it(world, monkeypatch):
    monkeypatch.delitem(packfetch.PACK_HASHES, TAG)
    root = world.tmp / "agent"
    init(root, trust_new=True)
    recorded = load_manifest(root)["packs"][0]["tree_sha256"]
    assert len(recorded) == 64
    report = lifecycle.upgrade(root, check=True, session_store=False)  # the recorded hash is enough, no flag
    assert "checked against" in report.packs and not report.pack_error

    # the release is now served with one file changed: the recorded hash refuses it
    import shutil

    shutil.rmtree(packfetch.cached_path(TAG))
    (world.co / "domains" / "demo" / "governance.md").write_text("# different\n", encoding="utf-8")
    world.net.data = tarball(world.co)
    report = lifecycle.upgrade(root, check=True, session_store=False)
    assert report.pack_error and "refusing" in report.packs
    from agentloom import cli

    assert cli.main(["upgrade", "--check", "--root", str(root)]) == 1
    checks = {name: state for name, state, _ in lifecycle.doctor(root)}
    assert checks["packs"] == "fail"


def test_upgrade_can_move_an_instance_to_another_release(world, monkeypatch):
    root = world.tmp / "agent"
    init(root)
    new_tag = "v9.9.10"
    monkeypatch.setitem(packfetch.PACK_HASHES, new_tag, packfetch.tree_sha256(world.co))
    lifecycle.upgrade(root, to_version=new_tag, session_store=False)
    entry = load_manifest(root)["packs"][0]
    assert entry["version"] == new_tag and entry["tree_sha256"] == packfetch.PACK_HASHES[new_tag]


def test_the_cli_offline_flag_refuses_before_writing(world):
    from agentloom import cli

    with pytest.raises(SystemExit, match="none could be obtained"):
        cli.main(["init", str(world.tmp / "a"), "--pack", "demo", "--offline", "--layer0", "none"])
    assert world.net.calls == [] and not (world.tmp / "a").exists()


def test_the_release_this_agentloom_ships_with_is_in_its_hash_table():
    from agentloom.packfetch import PACK_HASHES as real_hashes, PACK_RELEASE as real_release, TAG_RE

    assert TAG_RE.match(real_release) and real_release in real_hashes and len(real_hashes[real_release]) == 64


@pytest.mark.skipif(not os.environ.get("AGENTLOOM_TEST_NETWORK"), reason="set AGENTLOOM_TEST_NETWORK=1 to download")
def test_the_real_release_matches_the_hash_that_ships(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTLOOM_CACHE_DIR", str(tmp_path / "cache"))
    got = packfetch.obtain(packfetch.PACK_RELEASE, packfetch.PACK_HASHES[packfetch.PACK_RELEASE], log=lambda s: None)
    assert got.how == "downloaded" and got.tree_sha256 == packfetch.PACK_HASHES[packfetch.PACK_RELEASE]
    assert (got.path / "domains" / "scientific-visualization" / "skills" / "figure-provenance-record" / "SKILL.md").is_file()
