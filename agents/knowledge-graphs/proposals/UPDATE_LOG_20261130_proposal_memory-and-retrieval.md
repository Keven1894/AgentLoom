# UPDATE_LOG: Proposal — Memory and Retrieval

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: memory-and-retrieval
**Proposed node type**: knowledge
**Target graph**: builder-knowledge

---

## Justification (the "why")

Memory and retrieval were decided to be AgentLoom's defining technology, used by every AgentLoom agent. States the four tiers, the store catalog, federated retrieval with named missing stores, authority ordering, and exactly what agentloom-runtime ships today versus what is only in the reference deployment.

## Source context

AgentLoom ecosystem sync, Phase C1 (2026-11-30): engineering-strand concepts from the approved Phase A abstraction map

## Proposed node

```json
{
  "id": "knowledge:builder:memory-and-retrieval",
  "type": "architecture",
  "data": {
    "title": "Memory and Retrieval",
    "description": "Memory and retrieval were decided to be AgentLoom's defining technology, used by every AgentLoom agent. States the four tiers, the store catalog, federated retrieval with named missing stores, authority ordering, and exactly what agentloom-runtime ships today versus what is only in the reference deployment.",
    "category": "builder-proposed",
    "path": "docs/builder/architecture/memory-and-retrieval.md",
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
