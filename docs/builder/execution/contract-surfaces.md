# Published Contract Surfaces

**Node ID**: `knowledge:builder:contract-surfaces`
**Type**: concept
**Category**: execution-boundary
**Created**: 2026-11-30

---

## Rule

One agent process may publish **several capability profiles** (contract surfaces), each a small,
typed set of tools for one audience, selected when the client connects. **The skill teaches when to
use a capability; the profile is its typed input and output.** Agent-to-agent operations (inbox,
dispatch, task assignment) are a **named** profile, never the default catalog.

"Contract" here means a tool schema (JSON Schema surface), not a legal agreement.

## The problem it solves

An agent that grows by adding tools ends up publishing one large, unscoped catalog: memory search
next to user administration next to message sending. Every client that connects sees everything.
That causes four problems:

1. **Tool selection degrades** as the catalog grows; coding assistants stop connecting at all.
2. **Blast radius**: a client meant to search memory can see, and may try, write tools it should
   never call.
3. **The schema the model saw cannot be audited**: every transcript claims it was offered every tool.
4. **Playbooks get re-encoded as tools**, one per skill, which is how catalogs reach a hundred entries.

## Contract

| Element | Rule |
|---|---|
| **Profile** | A named, versioned set of tools with schemas, for one audience (for example *memory*: search and read; *storage*: object access; *ops*: messages, tasks, dispatch) |
| **Selection** | Chosen at connection time from a token claim, the client's declared identity, or a dedicated path. The choice is logged |
| **Skill ↔ profile** | A skill file names the profile and tools it uses; tools do not duplicate the skill's instructions |
| **Default** | The default profile for an unknown client is the smallest safe one (see failure semantics) |
| **Agent-to-agent** | Inbox, dispatch and reply verbs live on a named ops profile; their reliability problems (retries, rewrites) are handled there, by [intent-scoped idempotency](intent-scoped-idempotency.md) |

## Invariants

1. **The model sees only the declared tools** of its profile.
2. **Allow-lists are monotonic**: a session may narrow its tools, never widen them by accident.
3. **Model-visible ⟺ logged**: the exact schema offered to the model can be reconstructed from the log.
4. **Memory profiles are read-only by default.**
5. Adding a skill does not add a tool; adding a tool needs a contract (schema, profile, owner).

## Failure semantics

- **Specification**: an unknown client gets the minimal profile, or nothing (fail closed).
- **Honest note on the reference implementation**: it currently falls back to the full catalog for
  unknown clients, to avoid breaking existing worker agents. That is a compatibility choice, recorded
  as a deviation, not the target.

## Relation to other mechanisms

- A profile is the natural place to attach the **governance fields** of an agent service descriptor
  (release boundary, effect class, evidence class): see co-agenticOS
  [agent service descriptor](https://github.com/Keven1894/co-agenticOS/blob/main/templates/agent-service-descriptor/README.md).
- A read-only profile with a monotonic allow-list is what lets an agent be exposed safely through an
  external descriptor standard (for example a geospatial agent-services `DescribeAgent`), which only
  routes to the allowed tools.

## Binding and maturity

- **Reference implementation**: EnviStor / Envita. **Designed, not implemented**: the server still
  publishes one unscoped catalog; several security findings on that surface are open.
- **Independence**: MCP servers exist in several sibling agents (B1), but **profiles are B0 and
  unimplemented anywhere**.
- **Status line**: *a design, not yet implemented; published so that implementations can converge on it.*
