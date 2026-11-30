# Execution Boundaries

**Node ID**: `knowledge:builder:execution-boundaries`
**Type**: concept
**Category**: execution-boundary
**Created**: 2026-11-30

---

The co-agenticOS [governance principles](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/README.md)
say what must hold: a person approves irreversible actions, only exact evidence may suppress or
approve, authorities fail closed, memory has boundaries. This folder specifies the **mechanisms that
enforce those principles while an agent runs**, at the boundary where its actions leave the process.

| Mechanism | Guarantees | Maturity in the reference deployment |
|---|---|---|
| [Effect gating](effect-gating.md) | At most one running copy of an agent produces outbound effects | **Enforced** |
| [Intent-scoped idempotency](intent-scoped-idempotency.md) | At most one delivery per intent from that copy, even when a model rewrites its retry | **Observe-only** (measuring before enforcing) |
| [Memory boundary enforcement](memory-boundary.md) | A caller can only retrieve from stores and items it is allowed to see, filtered before ranking | **Enforced**, one known gap |
| [Published contract surfaces](contract-surfaces.md) | A client sees only the small, typed tool set meant for it | **Designed, not implemented** |

These are separate guarantees. Effect gating does not stop a duplicate message; idempotency does not
stop a second machine from sending; neither decides what a caller may read.

## How each is written

Rule · the problem it solves · contract · invariants · failure semantics · what it does not do ·
mechanism vs per-deployment coordinates · binding and maturity. Maturity is disclosed as it is,
including "designed, not implemented".

## Where the code goes

The generic parts (role resolution, claim tables, legal-set filtering, profile selection) belong in
[agentloom-runtime](https://github.com/Keven1894/agentloom-runtime), next to the working-session
memory that already arbitrates "one active holder per identity". Each deployment supplies its
coordinates: store names, caller classes, thresholds, which tools have effects. None of the four is
extracted into the runtime yet.

## Status

All four were developed in one deployment (EnviStor / Envita). **Independence: B0** for each.
They are published as rule, rationale, one reference implementation and an honest status line,
looking for second implementations.
