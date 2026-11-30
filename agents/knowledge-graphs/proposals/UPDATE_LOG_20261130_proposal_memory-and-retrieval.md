# UPDATE_LOG: Proposal — Memory and Retrieval

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: memory-and-retrieval
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Memory and retrieval were decided to be AgentLoom's defining technology, used by every AgentLoom agent. This node states the four tiers, the store catalog, federated retrieval with named missing stores, authority ordering, and exactly what agentloom-runtime ships today versus what is still only in the reference deployment.

## Source context

AgentLoom ecosystem sync, Phase C1 (2026-11-30): engineering-strand concepts from the Phase A abstraction map, as approved

## Proposed node

```json
{
  "id": "knowledge:domain:memory-and-retrieval",
  "type": "architecture",
  "data": {
    "title": "Memory and Retrieval",
    "description": "Memory and retrieval were decided to be AgentLoom's defining technology, used by every AgentLoom agent. This node states the four tiers, the store catalog, federated retrieval with named missing stores, authority ordering, and exactly what agentloom-runtime ships today versus what is still only in the reference deployment.",
    "category": "domain-proposed",
    "path": "docs/builder/architecture/memory-and-retrieval.md",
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
