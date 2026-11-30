# UPDATE_LOG: Proposal — Intent-Scoped Idempotency

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: intent-scoped-idempotency
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Classical idempotency assumes the client resends the same request; a model rewrites its retry. Keys must come from what the model read, only exact matches suppress, and the tool must return a determinate non-error outcome for duplicates. Observe-only in the reference deployment.

## Source context

AgentLoom ecosystem sync, Phase C1b (2026-11-30): execution mechanisms moved from co-agenticOS to AgentLoom (decision D8); reference design in the EnviStor / Envita deployment

## Proposed node

```json
{
  "id": "knowledge:domain:intent-scoped-idempotency",
  "type": "concept",
  "data": {
    "title": "Intent-Scoped Idempotency",
    "description": "Classical idempotency assumes the client resends the same request; a model rewrites its retry. Keys must come from what the model read, only exact matches suppress, and the tool must return a determinate non-error outcome for duplicates. Observe-only in the reference deployment.",
    "category": "domain-proposed",
    "path": "docs/builder/execution/intent-scoped-idempotency.md",
    "tags": [
      "domain",
      "proposed"
    ]
  },
  "relationships": {
    "parent": "knowledge:builder:execution-boundaries",
    "children": []
  }
}
```

## Reviewer notes

_(none)_
