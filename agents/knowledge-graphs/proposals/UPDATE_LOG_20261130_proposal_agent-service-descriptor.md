# UPDATE_LOG: Proposal — Agent Service Descriptor

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: agent-service-descriptor
**Proposed node type**: knowledge
**Target graph**: domain-knowledge

---

## Justification (the "why")

Defines how an AgentLoom agent is published, described and invoked with its governance fields, and how that maps onto MCP profiles and the GAS DescribeAgent governance/extensions objects without a schema change. Groundwork for the planned first external binding.

## Source context

AgentLoom ecosystem sync, Phase C1 (2026-11-30): engineering-strand concepts from the Phase A abstraction map, as approved

## Proposed node

```json
{
  "id": "knowledge:domain:agent-service-descriptor",
  "type": "architecture",
  "data": {
    "title": "Agent Service Descriptor",
    "description": "Defines how an AgentLoom agent is published, described and invoked with its governance fields, and how that maps onto MCP profiles and the GAS DescribeAgent governance/extensions objects without a schema change. Groundwork for the planned first external binding.",
    "category": "domain-proposed",
    "path": "docs/builder/architecture/agent-service-descriptor.md",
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
