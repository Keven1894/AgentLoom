# Domain packs: where they come from

A [co-agenticOS](https://github.com/Keven1894/co-agenticOS) **domain pack** carries a field's governance and
skills. `agentloom init --pack <name>` installs one into an instance; `agentloom upgrade` keeps it current.
You do not need a clone of co-agenticOS for that.

```bash
agentloom init --name "My Agent" --pack general --pack scientific-visualization
```

AgentLoom downloads the co-agenticOS release it was published with, checks it, keeps a copy in a cache, and
reads the packs from there. The same instance results as from a checkout of that release.

## Where the pack files are read from

First hit wins:

1. **`--co-agenticos PATH`**, then **`AGENTLOOM_CO_AGENTICOS`**: a checkout or extracted release you point at.
   It is used exactly as it is, including changes you have not released. Nothing is downloaded.
2. **The cache**, for the release the instance uses. Its hash is checked again every time.
3. **A download** of that release, announced and verified (below).

## What a download does

```text
fetching co-agenticOS v1.2.0 from github.com ...
  74 pack files, verified (e56b096acad40545…), cached in <cache>/packs/co-agenticOS/v1.2.0
```

- **Only** `https` from `github.com` (and `codeload.github.com`, which it redirects to), within 60 seconds and 25 MB.
- **Only `domains/` is kept.** A link, a device file, an absolute path, a drive letter, a backslash or `..` in the
  archive refuses the whole archive. At most 1,000 files and 20 MB are unpacked.
- **The hash is of the extracted tree**, not of the tarball (GitHub does not promise identical archives over
  time). It must equal the hash AgentLoom ships for that release, or the one recorded in your manifest.
- **Atomic:** the release is unpacked beside the cache and renamed into place only after the hash matches, so a
  failed or interrupted run leaves nothing half-written. `init` resolves the packs before it writes anything.
- **Where:** `%LOCALAPPDATA%\agentloom\cache` on Windows, `$XDG_CACHE_HOME/agentloom` or `~/.cache/agentloom`
  elsewhere. `AGENTLOOM_CACHE_DIR` moves it. It is safe to delete.

## Which release

| Command | Release |
|---|---|
| `init` | the one this AgentLoom was published with, or `--co-agenticos-version vX.Y.Z` |
| `upgrade`, `doctor` | the one **recorded in the manifest** (`packs[].version`). They never move an instance to a newer pack on their own |
| `upgrade --co-agenticos-version vX.Y.Z` | moves the instance to that release (files you edited are kept, as always) |

A release this AgentLoom has no hash for is refused unless you pass **`--trust-new-pack-release`**. Its hash is then
recorded in the manifest (`packs[].tree_sha256`), and every later run checks against it.

## Who may download

| | May it download? |
|---|---|
| `agentloom init`, `agentloom upgrade` | yes |
| `agentloom doctor` | yes: checking a pack needs its files. It only fills the cache; it never changes the instance. Offline, or when the fetch fails, it warns `packs … not checked (could not fetch …)` as before |
| the workbench (`agentloom ui`) | **never** |

**`--offline`** (or `AGENTLOOM_OFFLINE=1`) turns downloading off everywhere. With no checkout and an empty cache,
`init --pack` then stops with a message, before writing anything.

## When the hash does not match

A mismatch is **never ignored**: the release is refused, nothing is kept, `upgrade` exits 1 and `doctor` reports
`[FAIL] packs`. A tampered cache is discarded and fetched again (or refused when offline).
