# Memory and Retrieval

**Node ID**: `knowledge:builder:memory-and-retrieval`
**Type**: architecture
**Category**: builder-meta
**Created**: 2026-11-30

---

## Why this is the center of AgentLoom

As agent frameworks converge on the same models, tools and protocols, what separates one
architecture from another is **how the agent remembers and how it finds what it knows**. AgentLoom
therefore treats memory and retrieval as its defining technology: **every AgentLoom agent uses the
same memory system**, and the parts that are not domain-specific ship as reusable code in
[agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) rather than being re-solved by
each agent. *(Decision of the framework owner, November 2026.)*

## Four tiers

Memory is divided by **the question it answers**, not by the technology that stores it.

| Tier | Answers | Typical content | Authority |
|---|---|---|---|
| **Working session** (Layer 0) | Where did we leave off here? | Checkpoints, archived conversations, a locator into them | A resume pointer, never a decision record |
| **Curated knowledge** | What is the accepted design? | The three-track knowledge graph (skills, knowledge, behaviors) and the documents behind it | Canon, after review |
| **Operational state** | What is the team doing now? | Tasks, messages, people, projects | Live state: read, never searched |
| **Provenance** | Did we plan or decide this before? | Plans, update logs, archived discussions | History until promoted into canon |

A **store** is one concrete place that holds part of a tier (a database table set, an index, a
folder). "Tier" and "store" are different words on purpose: one tier usually has several stores.

## How retrieval works

1. **A store catalog.** Each store is an entry with its tier, authority, freshness rule, the callers
   allowed to read it, its tools, and how it treats time. An invalid catalog is refused at load.
2. **The legal set.** The caller's class (for example *operator session* or *deployed service*)
   decides which stores may be searched; a router may narrow that set, never widen it
   ([memory boundary](../execution/memory-boundary.md)).
3. **Federated retrieval.** Resolve the entities in the question; search **every legal store in
   parallel** with a deadline per store; collapse results to one item per document; fuse across
   stores **once**; rerank once; sort by authority. **Every store that could not be merged is named**
   in the answer (`missing_layers`), so a partial answer never looks complete.
4. **Authority and current state.** Each item carries its store, its authority, the date it reflects
   and its successor if superseded. Current items sort before superseded ones, which stay visible.
   For entities the question names, live status is **read** from operational state and pinned above
   the ranked list (co-agenticOS
   [source authority](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/05-source-authority.md)).
5. **Fail direction.** Stores, rerankers and routers are advisors: a slow store is reported missing,
   a failed reranker leaves the fused order. The catalog and the legal set are authorities: they fail
   closed.

**Authored knowledge** (documents, skills, behaviors) follows one rule throughout: **the files are the
source**. The database holds a *derived searchable copy* (chunks, vectors, graph rows) rebuilt by a
one-way sync and never edited directly. Operational state is the opposite: there the database is the
source.

## What the runtime ships today, and what it does not

| Component | In agentloom-runtime | Status |
|---|---|---|
| Working session: checkpoint, resume, park, lanes, fork, liveness guard | `session/` | **Implemented** |
| Session archive and locator (redacted transcripts, search, replay) | `session/` | **Implemented** |
| Session identity (agent, operator, workspace key from the repository remote, lane) | `session/` | **Implemented** |
| One-way sync of authored knowledge into the searchable copy | `kg/sync/` | **Implemented** (graph sync and versioning by `superseded_at` to be documented) |
| Store catalog with allowed callers; scoped, partitioned and state stores | `retrieval/catalog.py` | **Implemented** (v0.5.0) |
| Legal set and two-axis filtering | `retrieval/catalog.py`, `retrieval/policy.py`, `memory/partition.py` | **Implemented** (v0.5.0): legal set per caller class; knowledge-graph partition by visibility tier and category ([memory boundary](../execution/memory-boundary.md)) |
| Federated retrieval with `missing_layers` | `retrieval/federate.py` | **Implemented** (v0.5.0). The reference deployment's retrieval runs on it, measured identical before and after the move |
| Deep retrieval: full sources, one long-context read with verified citations | `retrieval/deep.py`, `retrieval/readers/` | **Implemented** (v0.5.0) |
| Callers established from tokens (class, viewer, partition), so scoped and partitioned stores filter by the caller | `service/` (`caller_for`) | **Implemented** (v0.6.0) |
| Authority annotation and current-state block | hooks in `retrieval/federate.py` | The hooks are implemented (v0.5.0); the annotator and the state block are instance code in the reference deployment |

The runtime's own memory document, `docs/memory/memory-architecture.md`, describes this design and
replaces the older single-entry router.

## Binding

- **Reference implementation**: EnviStor / Envita runs all four tiers, the catalog, the legal set and
  federated retrieval in production.
- **Independence**: the working-session code is generic and released, but no other deployment runs
  it yet (B0 *in use*); a sibling agent orders retrieval sources by authority within one knowledge
  graph (B1, partial); a derived research assistant runs the one-way knowledge sync (B2, derived).
- **Portability**: the human-paired intern agents are the planned first adopters (P0 today).

## See also

- [`memory-reconstruction.md`](memory-reconstruction.md): why working state must leave the host, and
  why the checkpoint is a pointer, not a record.
- [`../execution/`](../execution/README.md): the mechanisms that keep memory and effects inside their
  boundaries.
- [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime): the code.
