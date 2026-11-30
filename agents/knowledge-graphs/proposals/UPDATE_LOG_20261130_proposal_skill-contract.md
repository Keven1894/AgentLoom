# UPDATE_LOG: Proposal — Skill Contract

**Date**: 2026-11-30
**Author (agent)**: builder
**Slug**: skill-contract
**Proposed node type**: knowledge
**Target graph**: builder-knowledge

---

## Justification (the "why")

A skill is a procedure and code is a capability (decision C2). The contract (Agent Skills frontmatter plus id, category, status, audience, optional capabilities and host activation), invariants S1-S8 and the agentloom-skills commands make the skill registry checkable instead of conventional.

## Source context

AgentLoom ecosystem sync, Phase C2 (2026-11-30): skill contract as code

## Proposed node

```json
{
  "id": "knowledge:builder:skill-contract",
  "type": "concept",
  "data": {
    "title": "Skill Contract",
    "description": "A skill is a procedure and code is a capability (decision C2). The contract (Agent Skills frontmatter plus id, category, status, audience, optional capabilities and host activation), invariants S1-S8 and the agentloom-skills commands make the skill registry checkable instead of conventional.",
    "category": "builder-proposed",
    "path": "docs/builder/concepts/skill-contract.md",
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
