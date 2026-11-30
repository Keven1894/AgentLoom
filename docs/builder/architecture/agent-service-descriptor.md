# Agent Service Descriptor

**Node ID**: `knowledge:builder:agent-service-descriptor`
**Type**: architecture
**Category**: builder-meta
**Created**: 2026-11-30

---

## What it is

The interoperability surface of an AgentLoom agent: how the agent is **published**, **discovered**,
**described** and **invoked** by other agents and systems, **plus the governance fields** a caller
needs to use it responsibly.

| Part | Holds |
|---|---|
| Identity | Name, version, provider, contact |
| Capabilities | One entry per exposed capability, with typed input and output; grouped into [contract surfaces](../execution/contract-surfaces.md) |
| Invocation | Endpoint, modes (synchronous, asynchronous, streaming), credentials required (by name) |
| **Governance fields** | Release boundary, human gates, supervision level, evidence class, effect class, data sensitivity, source authority, failure behavior |
| Provenance and reproducibility | Whether outputs record their inputs, whether reruns reproduce, how outputs are validated |

The governance fields are defined in co-agenticOS:
[agent service descriptor template](https://github.com/Keven1894/co-agenticOS/blob/main/templates/agent-service-descriptor/README.md).
Each field enforces one of the co-agenticOS governance principles.

## Bindings

The descriptor is a concept; it is written down in whatever format the caller speaks.

**MCP.** Each contract surface (profile) is an MCP tool set; the governance fields go into the
server's published metadata per profile or per tool.

**Geospatial Agentic Services (GAS)** ([GIBD2015/Geospatial-Agentic-Services](https://github.com/GIBD2015/Geospatial-Agentic-Services),
MIT). An OGC-style service: `GetCapabilities` lists agents, `DescribeAgent` describes one,
`ExecuteTask` invokes it. `DescribeAgent` requires eight top-level keys, two of which are open objects
(`governance`, `extensions`), so the AgentLoom fields fit **without a schema change**:

| Descriptor element | GAS field |
|---|---|
| Identity, version, provider | `profile` |
| Capabilities | `skills[]`, plus `extensions.agentloom.tool` naming the tool behind each |
| Supervision level | `governance.autonomy_level` |
| Human gates | `governance.human_review` + `governance.agentloom.human_gate` |
| Data sensitivity | `governance.data_sensitivity` + `governance.agentloom.security_tier` |
| Evidence class | `governance.agentloom.evidence_class` |
| Effect class | `governance.agentloom.effect_class` |
| Release boundary | `governance.agentloom.release_boundary` |
| Provenance and reproducibility | `provenance_and_reproducibility.{provenance, reproducibility, validation}` |
| Source authority | `extensions.agentloom.store_authority` |

**One mismatch to design for.** GAS `ExecuteTask` is instruction-oriented (an agent behind it);
AgentLoom capabilities are typed calls. A GAS-facing agent therefore needs a thin module that accepts a
task and routes it **only** to an allow-list of read-only capabilities: a contract surface with a
monotonic allow-list, not the full tool catalog.

## Status

- **Designed.** No AgentLoom agent publishes a full descriptor yet.
- **Planned first binding**: a read-only data-discovery service exposed through GAS. A working endpoint
  would be the first independent (B3) binding of any AgentLoom concept: the descriptor itself and the
  governance fields behind it.
