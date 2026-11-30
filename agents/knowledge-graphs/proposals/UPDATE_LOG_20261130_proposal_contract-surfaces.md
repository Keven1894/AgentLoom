# UPDATE_LOG: Proposal — Published Contract Surfaces

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: contract-surfaces
**Proposed node type**: knowledge
**Target graph**: builder-knowledge

---

## Justification (the "why")

An unscoped tool catalog degrades tool selection, widens blast radius and makes the model-visible schema unauditable. Capability profiles selected at connection time, with skills as the hub and monotonic allow-lists, fix this. Designed, not implemented.

## Source context

AgentLoom ecosystem sync, Phase C1b (2026-11-30): execution mechanisms moved from co-agenticOS to AgentLoom (decision D8); reference design in the EnviStor / Envita deployment

## Proposed node

```json
{
  "id": "knowledge:builder:contract-surfaces",
  "type": "concept",
  "data": {
    "title": "Published Contract Surfaces",
    "description": "An unscoped tool catalog degrades tool selection, widens blast radius and makes the model-visible schema unauditable. Capability profiles selected at connection time, with skills as the hub and monotonic allow-lists, fix this. Designed, not implemented.",
    "category": "builder-proposed",
    "path": "docs/builder/execution/contract-surfaces.md",
    "tags": [
      "builder",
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
