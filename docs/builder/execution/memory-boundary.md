# Memory Boundary Enforcement

**Node ID**: `knowledge:builder:memory-boundary`
**Type**: concept
**Category**: execution-boundary
**Created**: 2026-11-30

---

## Rule

Every memory store declares **which callers may read it**. A retrieval searches only the stores
legal for its caller (the **legal set**); choosing stores may **narrow** that set, never **widen**
it. Within a store, every item carries a **security tier** and a **category**, and both are applied
**before** ranking, so a forbidden item can never win a top-k slot.

## The problem it solves

An agent with layered memory holds very different material side by side: the operator's working
session, curated knowledge, operational records (messages, tasks, people), and archives. The same
agent may answer its operator in an authoring session and answer outside callers through a deployed
service. Without a declared boundary, three things go wrong:

1. A service caller asks a question whose best answer sits in the operator's session notes, and a
   good retriever finds it.
2. A "smart" store router decides to add a store to improve recall, and widens access by accident.
3. Filtering happens **after** ranking, so restricted items fill the top-k slots and are then
   dropped, or worse, leak through a summary.

## Contract

**Caller classes and the legal set.** Each store in the memory catalog declares
`allowed_callers`. Each call carries a caller class (for example *operator session* or *deployed
service*). Then:

```
legal_set(caller, intent, budget)  →  the stores this call may touch
```

- Requesting a store outside the legal set **raises before any store is queried**.
- A store router may choose a subset of the legal set; anything it adds outside it is dropped and
  logged.
- An operator-only question from a service caller is answered with an **ask-back** ("this needs the
  operator"), not with a partial answer from other stores.

**Two-axis partition inside a store.** Each item has:

| Axis | Kind | Rule |
|---|---|---|
| Security tier | Ordered (for example public < internal-research < internal-ops) | A caller has a maximum tier; items above it are excluded |
| Category | Allow-list | A caller sees only allowed categories |

Both filters run **before** ranking and top-k.

## Invariants

1. A route that includes an operator-only store, for a non-operator caller, raises.
2. Every item satisfies both axes for the caller that receives it.
3. **An untagged item gets the most restrictive tier** (fail closed).
4. An unknown caller class gets no store (fail closed).
5. **Structural enforcement where possible**: the strongest form is that the service process has no
   code path to operator-only stores at all (for example, the working-session store lives in a
   separate database the service does not connect to). A rule the code cannot violate beats a rule
   the code checks.
6. A **leak test** exists and is able to fail: it plants a restricted item that would rank first and
   asserts it never appears for a lower caller.

## Failure semantics

Unknown caller, untagged item, or a store outside the legal set: refuse or restrict. The
memory-boundary components are **authorities**, so they fail closed (co-agenticOS
[fail direction](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/04-fail-direction.md)).
The retrieval *around* them (rerankers, slow stores) is advisory and fails open, naming any store it
could not reach.

## Mechanism and coordinates

- **Generic, belongs in [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime)**: the
  catalog schema with `allowed_callers`, the legal-set function, the two-axis filter applied before
  ranking, the leak-test harness.
- **Per deployment**: the store names, the caller classes, the tier order and the category list. The
  principle that memory has boundaries is stated in co-agenticOS; each domain pack names its
  sensitive categories.

## Binding and maturity

- **Reference implementation**: EnviStor / Envita. Its catalog declares allowed callers per store;
  operator-only stores are unreachable from the deployed service by construction (separate database,
  no searcher); untagged knowledge items default to the most restrictive tier; outside callers are
  capped at an internal-research tier.
- **Known gap**: the design says the tier filter runs in the database query; the implementation
  filters in memory, still before top-k. Equivalent in result, weaker against a future code path that
  forgets the filter. To be fixed in the reference implementation before the runtime extraction.
- **Independence: B0.**
- **Status line**: *enforced in one deployment, with one known gap; looking for a second implementation.*
