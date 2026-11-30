# Skill Contract

**Node ID**: `knowledge:builder:skill-contract`
**Type**: concept
**Category**: builder-meta
**Created**: 2026-11-30

---

## What a skill is

A **skill** is a procedure an agent follows: when to act, the steps, the checks. It is one Markdown
file. Executable code is a **capability** a skill may call; a skill does not need one. The file is
the source; the skills-graph node and any host pointer files are generated from it.

## The contract (frontmatter)

Skill files use the open Agent Skills frontmatter, plus four metadata fields:

```markdown
---
name: propose-node                  # kebab-case, ≤ 64 characters, unique
description: >-                     # what it does and when to use it, ≤ 1024 characters
  File a candidate knowledge-graph node as a proposal for human review. Use when ...
metadata:
  id: skill:builder:propose-node    # resolves to exactly one graph node
  category: kg-tools
  status: production                # production | development | draft | retired
  audience: builder                 # builder | domain | both
  capabilities:                     # optional: code this skill calls; each path must exist
    - src/agentloom/kg/propose_node.py
  host_activation: true             # optional: generate host pointer files for this skill
---
```

## Invariants

| | Rule |
|---|---|
| S1 | Every skill file has the frontmatter fields above |
| S2 | Names are kebab-case, unique and within length; status and audience take allowed values |
| S3 | The file's folder is its role (default) or its category (configurable) |
| S4 | `metadata.id` matches the role's id pattern and resolves to exactly one node in that role's graph, whose path is this file |
| S5 | Every skill node's path exists; every declared capability exists |
| S6 | Host pointer files exist exactly for activated skills and match the generated text |
| S7 | Node types are from the allowed set; no id is used twice |
| S8 | Node contract fields (name, description, category, path, status, capabilities) match the file |

## Commands

```bash
agentloom-skills validate          # S1–S8; exit 1 on any violation (part of `make validate-all`)
agentloom-skills sync --check      # exit 1 if nodes or pointers are stale
agentloom-skills sync              # write node contract fields and pointer files
```

`sync` owns only the contract fields of a node, and creates the node when a new skill file appears;
the pull request that adds the file is the review. Links between nodes, and knowledge and behavior
nodes, still go through the [propose-review protocol](../protocols/propose-review-protocol.md). Retired skills keep their file
and node, so references to them still resolve.

## Configuration

Each deployment states its layout in `.agentloom/skills.json` (all keys optional): `skills_dir`,
`folder_is` (`role` or `category`), `graphs` (role → graph file), `id_pattern`, `pointer_dirs` (for
example `[".cursor/skills", ".claude/skills"]`), `max_pointer_lines`, and the allowed values.

## Provenance

Generalized from the skill registry of the EnviStor / Envita deployment, where the same invariants
govern about 130 skill files; the instance's paths and id formats became configuration.
