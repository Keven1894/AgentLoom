# UPDATE_LOG: Proposal — Effect Gating

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: effect-gating
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Running an agent on several machines duplicates clock- and inbound-triggered effects (two digests, two auto-replies). The rule 'gate effects, not processes' with a registry-resolved master role makes the dangerous case impossible while keeping read-only copies useful. Enforced in the reference deployment; priority item D-A6.

## Source context

AgentLoom ecosystem sync, Phase C1b (2026-11-30): execution mechanisms moved from co-agenticOS to AgentLoom (decision D8); reference design in the EnviStor / Envita deployment

## Proposed node

```json
{
  "id": "knowledge:domain:effect-gating",
  "type": "concept",
  "data": {
    "title": "Effect Gating",
    "description": "Running an agent on several machines duplicates clock- and inbound-triggered effects (two digests, two auto-replies). The rule 'gate effects, not processes' with a registry-resolved master role makes the dangerous case impossible while keeping read-only copies useful. Enforced in the reference deployment; priority item D-A6.",
    "category": "domain-proposed",
    "path": "docs/builder/execution/effect-gating.md",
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
