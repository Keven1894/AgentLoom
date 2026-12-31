# Module 4: Working Sessions & Four-Tier Retrieval

**Who this is for:** Daily users switching machines or IDEs, agent builders, and developers configuring AgentLoom's four-tier memory and retrieval pipeline (`agentloom-runtime`).

---

## 1. Daily Layer 0 Workflows (Cross-Machine, Cross-IDE Continuity)

Editor chat history is trapped inside one IDE on one machine. **Layer 0** (`agentloom-session`) stores terse, host-neutral checkpoints keyed by `(agent_id, operator_id, workspace_key, lane)` — where `workspace_key` comes from the Git remote URL, not a local path.

### Standard session rhythm

```bash
# 1. Start of every session (automatic when AGENTS.md / editor rules are synced)
agentloom-session resume

# 2. Before stopping or after completing a milestone
agentloom-session checkpoint \
  --next "Run migration 024 on staging, then verify /health" \
  --plan "docs/plan/todo/my-plan.md" \
  --decision "Keep SQLite for single-user local dev; promote to MySQL for team archive"

# 3. When a work stream is finished (so it stops looking active)
agentloom-session park
```

### Working on parallel tasks (`--lane`)

Never overwrite an active thread when starting an unrelated side task:

```bash
agentloom-session open --lane hotfix-auth --title "Fix token expiry edge case"
agentloom-session checkpoint --lane hotfix-auth --next "Add unit test for expired token"
agentloom-session park --lane hotfix-auth
agentloom-session list        # view all open lanes
agentloom-session tree        # inspect ASCII session fork lineage
```

### Handling multi-machine banners

When you run `agentloom-session resume`, two distinct banners can appear — they mean **opposite** things:

![Layer 0 cross-machine session resume and contention branching workflow](assets/diagrams/m4-session-resume.png)

| Banner | What It Means | What to Do |
|---|---|---|
| **`HOST SWITCH`** | The last checkpoint came from another machine that is now quiet (a clean handoff). | Continue the same thread, **or** branch this machine onto its own session with `agentloom-session open --fork-from <id> --reason host_switch`. |
| **`ANOTHER MACHINE IS WORKING HERE`** | Another machine is actively working in this session *right now* (contention). | Do **not** fork over them (`SessionInUseError` blocks accidental displacement). Open a separate lane: `agentloom-session open --lane <name> --title "..."`. |

---

## 2. Choosing Your Layer 0 Storage Backend

Configure one of three backends in your instance's `.env` (never committed):

| Backend | Setup in `.env` | Checkpoints & Lanes | Transcript Archive & Hybrid Search | Cross-Machine Sync |
|---|---|---|---|---|
| **1. Local SQLite** *(default from `agentloom init`)* | `AGENTLOOM_DB_DRIVER=sqlite` | Yes (`.agentloom/local.db`) | No (MySQL-only) | Single machine |
| **2. Team Session Service** *(recommended for teams)* | `AGENTLOOM_SESSION_URL=https://...` + `AGENTLOOM_SESSION_TOKEN=...` | Yes | Yes (when service runs on MySQL) | Yes — zero DB passwords on clients |
| **3. Direct MySQL 8+** | `AGENTLOOM_DB_HOST`, `NAME`, `USER`, `PASSWORD` (or `DATABASE_URL`) | Yes | Yes | Yes |

### Archiving & recalling past conversations (MySQL / Session Service)

```bash
agentloom-session archive --all      # read-only capture of local IDE transcripts (credentials redacted)
agentloom-session index --all        # build prose windows + optional vector embeddings
agentloom-session search "token rotation policy"
agentloom-session replay --ref <source_ref> --around 42
```

For dynamic mid-session recall inside Cursor, Claude Code, or other MCP-capable editors, run the local MCP server:

```bash
agentloom-session-mcp                # exposes session_search, session_get_context, session_get_checkpoint, session_get_lineage
```

---

## 3. The Four Memory Tiers (Why They Stay Separate)

Putting stable design rules, live task status, chat transcripts, and old planning notes into one vector database causes stale plans to override live status and internal chats to leak into external replies. AgentLoom separates memory into **four distinct tiers**:

![Memory hierarchy](../assets/figures/g06-memory-hierarchy.png)

| Tier | Answers | Authority Rule | Who May Read |
|---|---|---|---|
| **Tier 0 — Working Session** | *"Where did we leave off?"* / *"When did we discuss X?"* | Resume pointer & verbatim archive (never canonical design) | Operator / Builder callers only |
| **Tier 1 — Curated Knowledge** | *"What is the accepted architecture or procedure?"* | Canon after `propose → review → accept` | Builder & Domain callers (filtered by partition) |
| **Tier 2 — Management State & Messages** | *"What is X working on right now?"* / *"Why did task Y change?"* | Live relational tables are source of truth for current status; message embeddings hold narrative | Scoped by caller identity & per-person rules |
| **Tier 3 — Plans & Provenance** | *"Did we plan this before?"* | Historical provenance until promoted into Tier 1 | Builder & Domain callers |

---

## 4. Syncing Authored Knowledge to Searchable Indexes

Files are the **authoring source** (git-versioned, human-edited); database tables are the **execution index** queried at runtime. Sync is strictly **one-way (`files → DB`)**.

### Tier 1 — Curated Knowledge Graph (`knowledge_embeddings`)

Works on both **local SQLite** and **MySQL**:

```bash
python -m agentloom_runtime.kg.sync.rebuild              # dry-run diff
python -m agentloom_runtime.kg.sync.rebuild --commit     # embed & write to DB
python -m agentloom_runtime.kg.sync.rebuild --commit --no-embed  # offline lexical-only sync
python -m agentloom_runtime.kg.sync.validate             # exit 1 on any drift
```

### Tier 2 & Tier 3 Writers (`agentloom-runtime v0.7.0+`)

`agentloom_runtime.memory` also provides generic chunking and embedding sync writers for Tier 2 messages (`message_sync`) and Tier 3 plans (`plan_sync`), backed by `embedding_sync` and `chunking`, plus automatic cross-host cache invalidation via database watermarks (`COUNT(*), MAX(updated_at)`).

### Tier 1 across a team of instances (`agentloom-runtime v0.8.0+`)

For everyday use by a team, read [Module 8](08-working-as-a-team.md); to set the server up, [Module 9](09-run-a-team-server.md). This section is the mechanism.

A partner instance publishes its curated knowledge to an owner's service and searches the team's knowledge there, with one token and no database credential:

```bash
agentloom init alice --team-of lab-owner --service-url https://lab.example.org/mcp   # or: agentloom kg join
git push && agentloom kg sync          # refused for uncommitted/unpushed work and for a clone behind the last sync
agentloom kg search "how are the tide gauges calibrated"
```

The owner's own `kg.sync.rebuild` claims its table, so a partner's checkout pointed at the owner's database cannot erase it. Guide: [A team of instances](../guides/team-of-instances.md).

---

## 5. Federated & Deep Retrieval (`agentloom_runtime.retrieval`)

Instead of routing a multi-layer question to a single store (and missing answers that live elsewhere), `agentloom_runtime.retrieval` runs **federated retrieval**:

![Federated memory retrieval flow across Layers 0 through 3](assets/diagrams/m4-federated-retrieval.png)

1. **Store Catalog & Legal Set (`catalog.py`, `policy.py`):** Every store declares `{id, tier, authority, allowed_callers, scoped, partitioned}`. An invalid catalog or unauthorized store request **fails closed** before any query executes.
2. **Bounded Parallel Map (`federate.py`):** Searches every store in the caller's legal set concurrently under a strict per-call deadline. Any store that times out or fails is explicitly listed in `missing_layers` — a partial answer never looks complete.
3. **Single Merge & Optional Cross-Encoder Rerank (`fuse.py`, `rerank.py`):** Fuses per-store hits with reciprocal rank fusion (RRF), optionally reranks once with a cross-encoder (explicitly counting and reporting any fallback), and sorts current records ahead of superseded ones.
4. **Deep Retrieval (`deep.py`):** For complex architecture questions where short chunks lose cross-section context, expands top hits to full verified source documents and runs a long-context reader (`readers-openai` or `readers-anthropic` optional extras) with verified citations.

Deep dive: [Memory & Retrieval Architecture](../builder/architecture/memory-and-retrieval.md) · [Memory Reconstruction](../builder/architecture/memory-reconstruction.md).
