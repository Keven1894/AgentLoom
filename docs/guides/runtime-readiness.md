# Runtime Readiness and Worked Examples

This guide explains how to separate core framework features from optional
`agentloom-runtime` capabilities, check readiness without mutating a target
store, and rehearse two-device handoff, explicit archiving, and versioned
catalog publication on disposable data.

## Core vs. optional dependencies

Each capability can be enabled or omitted independently. Disabling optional
groups leaves the core framework and session-only workflow intact.

| Combination | Packages | Store / migrations | External services / keys | What works |
|---|---|---|---|---|
| **Core framework only** | `agentloom` | None | None | Knowledge-graph governance, Tier-A validators, skill contract, local workbench over files |
| **Session-only** | `agentloom[runtime]` (`agentloom-runtime >= 0.9.0`) | SQLite (`session` group) | None | `agentloom init`, host-rule sync, read-only `agentloom doctor`, guarded checkpoints, offline spool |
| **Indexing & explicit archives** | `agentloom[runtime]` (+ `PyMySQL` for MySQL) | `events` group (SQLite for generic index queue; MySQL required for full-text transcript archives) | None (lexical search needs no embedding key) | Transactional index queue (`index_events`), explicit `agentloom-session archive`, `index-pending`, `archive-status`, `search --lexical` |
| **Versioned catalog publishing** | `agentloom[runtime]` | `owner` group (SQLite or MySQL) | None for preview / lexical / fake embeddings; optional approved provider for scoped vector generation | Offline `release_preview`, `release_publisher`, single-release `memory/search_published`, `ReleaseStore.rollback` |
| **Business mutation receipts** *(optional)* | `agentloom[runtime]` | `business` group | None | Guarded task/message mutations with idempotency receipts (only for deployments using business tables) |

## Check Runtime readiness before a rollout

Run `agentloom doctor --offline` from the instance directory. The report checks
installed Runtime capabilities separately from the session and release schemas:

- For **SQLite**, it reads an existing migration ledger in read-only mode
  without creating a missing database or migration table.
- For a **shared database** (MySQL), it reports that the target still needs
  verification by the deployment operator.
- For a **session service**, `agentloom doctor` asks it whether it takes this
  computer's checkpoints, and names the reason when it does not. With
  `--offline`, or while session memory is switched to `dormant`, it does not ask,
  and says so.
- `agentloom upgrade` applies pending `session` migrations automatically only
  for a local SQLite store. Apply `events`, `owner`, `business`, and any
  shared-store migrations explicitly after inspection.
- `agentloom upgrade` never overwrites edited user rules or `.env` files; if an
  upstream managed file also changed, the new copy is written beside it as
  `<file>.agentloom-new`.

---

## Example 1: Independent instance, two-device handoff, conflict recovery, explicit archive, and lexical search

This walkthrough requires no existing repository, cloud service, or embedding
API key.

### 1. Create a fresh independent instance (session-only)

```bash
mkdir handoff-demo && cd handoff-demo
git init
agentloom init --name "Handoff Demo"
agentloom doctor --offline
```

`agentloom doctor --offline` reports:
- `session store` ready and `guarded checkpoints` ok on local SQLite;
- `explicit archives` warning that archives require a MySQL-backed session service;
- `catalog releases` warning that the optional `owner` schema is still pending.

### 2. Rehearse two simulated devices with guarded checkpoints

Start a disposable session service with guarded checkpoint writes enabled for
the test agent (`handoff-demo`), and issue two separate device tokens
(`device-a` and `device-b`). Give each simulated device its own
`AGENTLOOM_SESSION_SPOOL` directory so they do not share local predecessor
caches. Both shells use the same `--agent`, `--operator`, `--workspace`, and
`--lane`.

```bash
# Shared target service URL (disposable local service)
export AGENTLOOM_SESSION_URL="http://127.0.0.1:<port>"

# Shell A (device-a)
export AGENTLOOM_SESSION_TOKEN="<token-device-a>"
export AGENTLOOM_SESSION_SPOOL="/tmp/handoff-spool-a"
agentloom-session resume --agent handoff-demo --operator demo --workspace example.invalid/demo --lane handoff

# Shell B (device-b) observes the same starting checkpoint C0
export AGENTLOOM_SESSION_TOKEN="<token-device-b>"
export AGENTLOOM_SESSION_SPOOL="/tmp/handoff-spool-b"
agentloom-session resume --agent handoff-demo --operator demo --workspace example.invalid/demo --lane handoff
```

Save from Device A first, then attempt a stale write from Device B:

```bash
# Shell A advances current progress from C0 -> C1
agentloom-session checkpoint --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff \
  --next "Device A finished step 1" --no-vcs --json

# Shell B writes from stale C0 -> recorded as history_conflict, does NOT overwrite C1
agentloom-session checkpoint --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff \
  --next "Device B stale edit" --no-vcs --json
```

Recover on Device B by inspecting the conflict history, resuming `C1`, and
saving a reconciled checkpoint on top of `C1`:

```bash
# Shell B inspects both current progress and the historical conflict
agentloom-session checkpoints --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff --include-history

# Shell B resumes C1, then advances cleanly from C1 -> C3
agentloom-session resume --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff
agentloom-session checkpoint --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff \
  --next "Reconciled after reviewing Device A and conflict" --no-vcs --json
```

### 3. Explicit archive and lexical search (MySQL + `events` group)

Default checkpoints save only summaries and never scan IDE transcripts. To
rehearse explicit conversation archiving without an embedding provider, use a
disposable MySQL-backed test store with both `session` and `events` groups
applied (`agentloom-session init --group session` and
`agentloom-session init --group events`):

```bash
# 1. Archive one explicitly selected synthetic conversation matching the workspace
agentloom-session archive --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff \
  --host claude-code --ref synthetic-conv-001 --source-path /path/to/handoff-demo --json

# 2. Process the transactional index queue without embeddings (admin)
agentloom-session index-pending --json

# 3. Verify the archived transcript reports search_state = lexical_ready
agentloom-session archive-status --id <transcript-id> --json

# 4. Run lexical search (zero embedding calls)
agentloom-session search --agent handoff-demo --operator demo \
  --workspace example.invalid/demo --lane handoff --lexical "synthetic keyword" --json
```

---

## Example 2: Offline preview, fake embeddings, publish, pinned-release query, and rollback

This walkthrough uses an independent local Git repository, a disposable SQLite
(or MySQL) store with the `owner` migration group, and a deterministic in-memory
fake embedding function. No cloud database or external model key is needed.

### 1. Preview an approved Git commit offline

Create a disposable Git repository with synthetic `graphs/knowledge.json`,
`graphs/skills.json`, and `docs/plan/todo/sample.md`, commit them, and write a
reviewed policy JSON recording the exact SHA-256 of every approved file (and
listing paths approved for embeddings in `embedding_approved_paths`).

```bash
python -m agentloom_runtime.memory.release_preview \
  --repo ./catalog-repo --commit <COMMIT_SHA> --policy ./reviewed-policy.json
```

The preview reads only the pinned Git commit and policy file; it makes no
database writes and zero embedding calls.

### 2. Initialize the `owner` group and publish with fake embeddings

Install the optional release tables on a disposable store:

```bash
agentloom-session init --group owner
agentloom-session init --group owner --status
```

Publish release `v1` with an injected fake embedding provider, repeat the exact
same publication to verify vector reuse (zero source embedding calls on the
second run), publish approved `v2`, query all three layers pinned to one
release, and roll back `v2`:

```python
from agentloom_runtime.db import connect
from agentloom_runtime.kg.team import TeamSettings
from agentloom_runtime.memory.release_publisher import publish_release
from agentloom_runtime.memory.release_store import ReleaseStore
from agentloom_runtime.service import MemoryTokenStore, ServicePolicy, ToolService
from agentloom_runtime.service.team_tools import team_tools

store = ReleaseStore(connect)
embed_calls = []

def fake_embed(texts, *, model):
    embed_calls.append((list(texts), model))
    return [[1.0, 2.0] for _ in texts]

# 1. Publish v1 in scoped mode using the fake embedder
v1 = publish_release(store, repo, policy_v1, trusted_head=lambda _: commit_v1,
                     mode="scoped", embed=fake_embed)
first_run_calls = len(embed_calls)

# 2. Repeat unchanged publication -> reuses stored vectors (zero new calls)
publish_release(store, repo, policy_v1, trusted_head=lambda _: commit_v1,
                mode="scoped", embed=fake_embed)
assert len(embed_calls) == first_run_calls

# 3. Publish v2 and query knowledge, skills, and plans from one pinned release
v2 = publish_release(store, repo, policy_v2, trusted_head=lambda _: commit_v2,
                     mode="scoped", embed=fake_embed)

tokens = MemoryTokenStore()
owner_token, _ = tokens.issue("catalog-demo", "operator", "demo", scopes={"kg:read"})
tools = team_tools(TeamSettings("catalog-demo"), connect=connect,
                   owner_release_store=store,
                   release_query_embed=lambda q, *, model: [1.0, 2.0])
service = ToolService(tools, ServicePolicy(mode="enforce", audience="demo"), tokens)
res_v2 = service.call_tool({"name": "memory/search_published",
                            "arguments": {"query": "synthetic"}}, owner_token)

# 4. Roll back v2 -> subsequent queries serve v1 again
store.rollback(v2)
res_after_rollback = service.call_tool({"name": "memory/search_published",
                                        "arguments": {"query": "synthetic"}}, owner_token)
```

For lexical-only publication without any embedding provider, pass
`mode="disabled"` (CLI: `--embedding-mode disabled`) and omit
`release_query_embed`.

---

## Verifying the three installation combinations

In a clean virtual environment installed from the repository README:

1. **Session-only**: `agentloom init` → `agentloom doctor --offline` (`session`
   ready; `owner` pending; no MySQL or embedding key needed). Edit
   `agents/AGENT_BOOTSTRAP.md` and `.env`, run `agentloom upgrade`, and verify
   neither customized file is overwritten.
2. **Indexing enabled**: `agentloom-session init --group events` → run
   `index_events` queue processing (SQLite or MySQL) and, on a disposable MySQL
   test store, `archive` → `index-pending` → `archive-status` → `search --lexical`.
3. **Publishing enabled**: `agentloom-session init --group owner` → offline
   `release_preview` → `publish_release` with fake embeddings → repeat publish
   (0 source embed calls) → pinned `memory/search_published` across all three
   layers → `ReleaseStore.rollback`.
