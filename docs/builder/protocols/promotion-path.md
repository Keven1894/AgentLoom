# Promotion Path (Instance → Framework)

**Node ID**: `knowledge:builder:promotion-path`
**Type**: protocol
**Category**: builder-meta
**Created**: 2026-11-30

---

## Purpose

How **code and mechanisms** that were invented inside one instance become part of the framework.
The [propose-review protocol](propose-review-protocol.md) governs knowledge-graph nodes inside one
repository; this protocol governs code moving **across** repositories. Knowledge, skills and templates
move by the [knowledge propagation lifecycle](knowledge-propagation-lifecycle.md).

## Three steps, implementation first

1. **Incubate in a sandbox.** The mechanism is built and tested inside the instance, against its real
   problems, behind a switch.
2. **Extract into agentloom-runtime.** The generic mechanism moves to the runtime; the instance's
   names, thresholds and schemas stay behind as configuration ("mechanism vs coordinates").
3. **Install into instances.** The reference instance and then sibling instances adopt the runtime
   version and delete their local copy.

Abstraction does not replace incubation: promoted code still needs its tests, and keeps the four
properties below.

## Four properties promoted code must keep

| Property | What it guarantees |
|---|---|
| **Model-visible ⟺ logged** | Everything the model saw can be re-derived from an append-only event log; nothing reaches the model off the record |
| **Guarded tool execution** | A tool call is logged before it runs; monotonic allow-lists and forbidden-action lists are checked; execution runs inside timeouts and error handling |
| **Fail-closed approval** | An approval that is missing, disconnected or unanswerable resolves to **deny**, and the denial is visible to the model, so it can report or escalate instead of hanging or auto-approving |
| **Keyless snapshot tests** | Assembled prompts and tool schemas are hashed and checked in CI at no model cost, so a code change cannot silently alter what the model sees |

## The cross-repository gate

Nothing moves into a public framework repository until:

1. **Generality screening**: an agent records whether the item can be abstracted at all (general,
   mixed, domain or instance), and the owner reviews it. Domain- and instance-bound items stay out.
2. **Binding evidence**: the item's status line states its independence (B0 to B3) and portability
   (P0 to P2); below B2 or P2 it is published as a hypothesis with one reference implementation.
3. **Release scan**: no internal hosts, credentials, people or private links (0 blocking findings).
4. **Clean-clone test**: a fresh clone installs and passes its tests from the README alone.
5. **Owner review** of the release contents, recorded.

For skills, knowledge and rules, `agentloom exchange push` runs gates 1 to 5 and keeps the records
([guide](../../guides/skill-exchange.md)). Code moves by hand, with the same gates.

## Status

- **Reference practice**: the agent-harness work in EnviStor / Envita finished step 1 (sandboxed
  validation); step 2 (runtime modules for events, the tool pipeline and approvals) is not done.
  The working-session memory went through all three steps for the reference instance; no sibling
  instance runs it yet.
- **Independence: B0.**
