# UPDATE_LOG: Proposal — Memory Boundary Enforcement

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: memory-boundary
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Layered agent memory mixes operator-only and shareable material; without a declared legal set per caller and filtering before ranking, a good retriever leaks. Specifies caller classes, legal sets that can narrow but never widen, two-axis tier/category filtering, fail-closed defaults and a leak test.

## Source context

AgentLoom ecosystem sync, Phase C1b (2026-11-30): execution mechanisms moved from co-agenticOS to AgentLoom (decision D8); reference design in the EnviStor / Envita deployment

## Proposed node

```json
{
  "id": "knowledge:domain:memory-boundary",
  "type": "concept",
  "data": {
    "title": "Memory Boundary Enforcement",
    "description": "Layered agent memory mixes operator-only and shareable material; without a declared legal set per caller and filtering before ranking, a good retriever leaks. Specifies caller classes, legal sets that can narrow but never widen, two-axis tier/category filtering, fail-closed defaults and a leak test.",
    "category": "domain-proposed",
    "path": "docs/builder/execution/memory-boundary.md",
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
