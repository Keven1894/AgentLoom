# Effect Gating

**Node ID**: `knowledge:builder:effect-gating`
**Type**: concept
**Category**: execution-boundary
**Created**: 2026-11-30

---

## Rule

**Gate effects, not processes.** Any number of running copies of an agent may serve reads.
Exactly one copy, the **master of record**, may produce outbound effects: sending email or
messages, dispatching work to other agents, auto-replying, running scheduled jobs that act.

## The problem it solves

Once an agent's memory can follow its operator from machine to machine, the obvious next step is
to run the agent on several machines at once. Whether that is safe depends on **who decides that
work happens**:

| Plane | What triggers work | Safe number of copies | Why |
|---|---|---|---|
| **Operator** | A person, or an authoring session, decides to act | Any | Nothing fires unless someone starts it; more machines add capacity |
| **Scheduler** | A clock inside a running process | Exactly one | A clock fires on every copy; two copies send two weekly digests |
| **Inbound** | A request to a registered endpoint | One *addressable* | The registry holds one endpoint per agent identity |

When a person decides, adding machines adds capacity. When a clock or an inbound registration
decides, adding machines adds duplicates, and some duplicates cannot be undone: a sent email
cannot be recalled.

Forbidding a second process is the wrong control. It blocks the useful case (a second machine
serving a local dashboard, search and read-only inspection) and still relies on people
remembering not to start one. Gating the **effects** allows the useful case and makes the
dangerous one impossible.

Not every clock is a problem. A timer that refreshes an in-memory health cache has no outbound
effect and needs no gate. What matters is **whether the work has outbound effects**, not what
triggers it.

## Contract

Each running copy resolves a **role** once, at startup, from a shared registry:

| Registry state | Role | Behavior |
|---|---|---|
| The registry names **this** host as the agent's home | `master` | Everything |
| The registry names **another** host | `follower` | Read tools, dashboard, local development; every effectful tool and the scheduler refuse |
| The registry is **unreachable** | `follower` | Same as above (fail closed) |
| No host is named | — | A person claims the record, then the copy starts as master |

Every effectful operation checks the role **before its handler runs**. A refused call returns a
clear, non-retryable error that names the current master, so a model does not try another route.

## Invariants

1. The role is read from a **shared registry**, never from local configuration alone.
2. A copy can be forced **down** to `follower` (for example by an environment setting) but never
   **up** to `master`.
3. The role is resolved **once** and cached for the life of the process; it does not flip mid-run.
4. **Handover is a human act**: update the registry, confirm the old host has stopped, then
   re-point consumers. A service never promotes itself on boot, because a network partition would
   look the same as a dead master.
5. A gate denial happens before any side effect, and is logged.

## Failure semantics

- Registry unreachable → `follower` (an authority fails closed; see co-agenticOS
  [fail direction](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/04-fail-direction.md)).
- Effectful tool called on a follower → refused before its handler runs; the error names the master.

## What it is not

- **Not failover.** The record has no lease or expiry. If the master dies, a person moves it.
  This is an availability gap, not a data risk.
- **Not horizontal scaling of inbound traffic.** One identity still has one addressable endpoint.
- **Not a substitute for idempotency.** A single master can still send a message twice when a
  model retries; that is [intent-scoped idempotency](intent-scoped-idempotency.md). The two are
  orthogonal.

## Relation to the governance principles

Effect gating is an **execution boundary**: the guarantee that one agent identity has at most one
body that acts. It enforces, at run time, the co-agenticOS principles of the
[accountable human gate](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/01-accountable-human-gate.md)
(handover is a logged human act) and [fail direction](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/04-fail-direction.md).

## Binding and maturity

- **Reference implementation**: EnviStor / Envita. The role resolver and the effect gates are
  **enforced** in its server; a second host was run as a verified follower. A pre-deployment check
  that fails when the registry names another live host is still proposed.
- **Independence: B0.** Sibling agents elsewhere have only `--dry-run` flags or storage-level
  single-writer notes, which address different problems.
- **Status line**: *enforced in one deployment; looking for a second implementation.*
- **Home of the code**: [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime), next to
  the working-session memory, which already arbitrates "one active holder per identity" through a
  database unique constraint. The runtime extraction is planned; it is not shipped yet.
