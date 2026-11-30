# UPDATE_LOG: Proposal — Host Rule Projection

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: host-rule-projection
**Proposed node type**: knowledge
**Target graph**: builder-knowledge

---

## Justification (the "why")

Two overlapping projectors existed (runtime hostrules, this repo's sync_clinerules). Records the single pattern (canonical source, generated copies with source hash, drift check), the decision that the runtime projector is canonical, and the link-rebasing gap.

## Source context

AgentLoom ecosystem sync, Phase C1 (2026-11-30): engineering-strand concepts from the approved Phase A abstraction map

## Proposed node

```json
{
  "id": "knowledge:builder:host-rule-projection",
  "type": "architecture",
  "data": {
    "title": "Host Rule Projection",
    "description": "Two overlapping projectors existed (runtime hostrules, this repo's sync_clinerules). Records the single pattern (canonical source, generated copies with source hash, drift check), the decision that the runtime projector is canonical, and the link-rebasing gap.",
    "category": "builder-proposed",
    "path": "docs/builder/architecture/host-rule-projection.md",
    "tags": [
      "builder",
      "proposed"
    ]
  },
  "relationships": {
    "parent": "knowledge:builder:root",
    "children": []
  }
}
```

## Reviewer notes

_(none)_
