# UPDATE_LOG: Proposal — Host Rule Projection

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: host-rule-projection
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Two overlapping projectors existed (runtime hostrules, this repo's sync_clinerules). Records the single pattern (canonical source, generated copies with source hash, drift check), the decision that the runtime projector is canonical, and the link-rebasing defect.

## Source context

AgentLoom ecosystem sync, Phase C1 (2026-11-30): engineering-strand concepts from the Phase A abstraction map, as approved

## Proposed node

```json
{
  "id": "knowledge:domain:host-rule-projection",
  "type": "architecture",
  "data": {
    "title": "Host Rule Projection",
    "description": "Two overlapping projectors existed (runtime hostrules, this repo's sync_clinerules). Records the single pattern (canonical source, generated copies with source hash, drift check), the decision that the runtime projector is canonical, and the link-rebasing defect.",
    "category": "domain-proposed",
    "path": "docs/builder/architecture/host-rule-projection.md",
    "tags": [
      "domain",
      "proposed"
    ]
  },
  "relationships": {
    "parent": "knowledge:domain:root",
    "children": []
  }
}
```

## Reviewer notes

_(none)_
