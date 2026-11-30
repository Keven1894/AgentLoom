# UPDATE_LOG: Proposal — Knowledge Propagation Lifecycle

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: knowledge-propagation-lifecycle
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Knowledge moves between agents through four channels (crystallize, share, release, harvest) with different cadences and gates. Without an instance manifest, a distribution ledger and a single-skill quiz, shared copies drift silently and local inventions never flow back.

## Source context

AgentLoom ecosystem sync, Phase C1c (2026-11-30): propagation process (L-1) and code promotion (V-2) from the approved abstraction map

## Proposed node

```json
{
  "id": "knowledge:domain:knowledge-propagation-lifecycle",
  "type": "protocol",
  "data": {
    "title": "Knowledge Propagation Lifecycle",
    "description": "Knowledge moves between agents through four channels (crystallize, share, release, harvest) with different cadences and gates. Without an instance manifest, a distribution ledger and a single-skill quiz, shared copies drift silently and local inventions never flow back.",
    "category": "domain-proposed",
    "path": "docs/builder/protocols/knowledge-propagation-lifecycle.md",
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
