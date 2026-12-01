# The UCGIS 2026 Workshop Snapshot

The [UCGIS 2026 workshop repository](https://github.com/Keven1894/ucgis-agentloom-2026-workshop) is a
**frozen teaching snapshot**: a worked, forkable instance of AgentLoom prepared for the June 2026
workshop *From Prompts to Protocols*. It is kept stable for attendees and is not updated with every
AgentLoom release.

## How it differs from this repository

| Topic | Workshop snapshot | AgentLoom (v3) |
|-------|-------------------|----------------|
| **Layout** | Flat `scripts/` and `server/` folders, kept stable for the workshop day | Installable `src/agentloom/` package |
| **MCP** | Ships read-only knowledge-graph MCP tools for Cline | Governance core only; MCP integration planned for v4.0 |
| **Content** | The framework as of June 2026 | Adds the November 2026 framework review: memory and retrieval, execution boundaries, the skill contract, the general skill set |

These differences are **intentional**, not drift. Whether a later snapshot moves to the
`src/agentloom/` layout is not yet decided.

## Which one to start from

- To **learn** the propose → review → accept workflow with ready-made geospatial examples: the workshop snapshot.
- To **build** your own governed agent on the current framework: this repository.
