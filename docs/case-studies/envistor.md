# EnviStor / Envita Case Study: two frameworks, one wired

**Domain:** Environmental research data stewardship (data discovery, curation, publication)
**Instance:** *Envita*, the operations agent of the *EnviStor* environmental data platform, and its human-paired worker agents
**Framework versions:** co-agenticOS 1.1.0 · AgentLoom 3.1.0 · agentloom-runtime 0.2.0 (limits table updated for AgentLoom 3.5.2 · agentloom-runtime 0.6.2)
**Facts as of:** 2026-12-01 unless a line says otherwise. Older measurements carry their date.
**Type:** Reference-deployment case study. It reports what is built, what is only specified, and what failed review, with the evidence level of each claim.
**Framework stage:** Stage 3 (retrieval: embeddings and hybrid retrieval over a governed knowledge graph). Stage 4 (fine-tuning) is not used; no model weights are changed.
**Status:** Production. The operations agent's service has run since November 2025 (about 12 months).
**Authors, affiliation, contact:** This is the framework maintainer's own reference case. Following the public-repository rule, no institution, host or person is named; questions go to the repository's issue tracker.

---

## Why this case study exists

AgentLoom's architecture was abstracted from a working system. Most of its recent concepts were first built in Envita and then generalized: layered memory, working-session continuity, effect gating, evaluation contracts and the governance principles in co-agenticOS. A framework that came from one deployment should say plainly how much of it that deployment actually runs, and how much evidence stands behind each claim. That is the purpose of this document.

How to read the evidence labels:

- **Binding strength** comes from the framework's abstraction rules. **B0** means Envita is the only place a concept runs, which makes it a single-instance hypothesis. **B1** adds a sibling agent in the same deployment. **B2** adds a separate instance built by the same team. **B3** means an independent outside party or standard. Public framework text may call a concept established only at B2 or above, or when it works in two or more other domains.
- **Evaluation maturity:** the levels run from **E0** (anecdote) to **E4** (independently replicated). **E2** means a pre-registered contract with hard gates and a validated grader. **E3** adds repeated runs with uncertainty.
- **Label provenance:** **GOLD** means deterministic or verified ground truth. **CALIBRATED** means human-agreement checked. **UNCALIBRATED** means LLM or single-annotator labels. Uncalibrated evidence may inform, but may not promote a change.

---

## 1. The instance

**Domain context:** a research-data platform for environmental science. It handles discovery, curation, FAIR metadata and publication (DOIs) of datasets such as sensor time series, GIS layers and imagery. Mistakes here are costly in an asymmetric way: an unpublished or sensitive record exposed, or a wrong claim attached to a published dataset, cannot easily be taken back. That is why release boundaries and human gates matter more than speed.

Envita is a long-running service agent that coordinates a small research-data team and its worker agents. It exposes an MCP (JSON-RPC) server with a dashboard. It holds the team's tasks, messages and projects in MySQL. It retrieves from a governed knowledge graph, and it answers routine messages through a planner loop. Each person on the team works with their own IDE-hosted worker agent. The worker agents were created from a shared template.

Scale at the 2026-11-06 implementation review:

| Surface | Measured |
|---|---|
| MCP tools | 116 in one registry, 18 categories, metadata matched 1:1 with handlers |
| Code | about 46.8k lines of Python in the server tree; 39 test files |
| Knowledge graph | 712 nodes across 6 graphs (builder and domain × skills, knowledge, behaviors); 1,466 embedding rows, 0 drift from the files |
| Memory | working-session (Layer 0) with 24 open lanes; curated knowledge; 7,821 message-embedding rows; 2,197 plan-embedding rows |
| Worker agents | 15 human-paired agents built from the template |

**Toolset and automation:**
- **Deterministic tools** behind the MCP server cover tasks, messages, projects, knowledge-graph search, dataset metadata and notifications.
- **A background daemon** runs health checks, digests and scheduled triage.
- **A planner loop** answers routine messages with a private tool set.
- **Integrations:** email, the institutional data repository (read) and DataCite (read).
- **The division of labor:** deterministic tools change state, while the language model classifies, drafts and retrieves.

**Evidence a reviewer can open:**
- The instance repository is private: it holds production data, credentials and staff records.
- The code extracted from it is public in [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime): working-session memory, knowledge sync, host rules and effect gating.
- The GAS service in section 5 is public and can be called by anyone: [`GetCapabilities`](https://maps.fiu.edu/envistor-gas/?SERVICE=GAS&VERSION=1.0.0&REQUEST=GetCapabilities).
- Redacted evaluation reports are available on request.

---

## 2. What the framework concepts look like in production

| Concept | Where it runs in Envita | Public home today | Binding |
|---|---|---|---|
| Working-session memory: checkpoint, resume, lanes, fork guard, transcript archive and search | Used daily across machines and IDEs | agentloom-runtime `session/` (implemented) | B0 *in use*. The code is general, but only this team runs it daily |
| 3-Track knowledge graph with propose → review → accept, one-way file → database sync | All curated knowledge | AgentLoom (graphs, validators), runtime `kg/` (sync) | B2 for the graph layout; B2-derived for the sync (a derived lineage counts once) |
| Skill contract (frontmatter source → graph nodes and host pointers) | All skills | AgentLoom `agentloom-skills` | B1 for the frontmatter; B0 for the deterministic generator |
| Host rule projection (one bootstrap file → per-IDE rule files) | Every session in every host | runtime `agentloom-hostrules` | B2 |
| Effect gating (any number of readers, one master of record for outbound effects) | Master/follower roles; 24 effect tools denied on a follower before the handler runs | runtime `execution/` (`RoleResolver`, `EffectGate`) | B0 |
| Governance principles: accountable human gate, evidence class, supervision level, fail direction, source authority | Gate taxonomy, statistical evidence on the send path, supervision levels per task | co-agenticOS `core/governance/` | B0, published as hypotheses with one reference implementation |
| Store catalog, caller classes, federated retrieval with `missing_layers`, deep retrieval | The instance's `memory/retrieve` and deep retrieval run on the runtime (2026-12-02); the ranking was identical before and after the move, on production data | agentloom-runtime `retrieval/` (v0.5.0) | B0: one instance |
| Layered evaluation contracts (L0–L3, E0–E4) | The instance's evaluation registry | Not public yet. It waits for one E3 study | B0 |
| Agent service descriptor with governance fields | Published as a GAS service (section 5) | co-agenticOS `templates/agent-service-descriptor/` | **B3** (an external standard) |

**Reading the table:** concepts that are mostly mechanical, such as the knowledge-graph layout and host rules, already run outside Envita. The skill generator does not yet. The governance and memory-boundary concepts that make AgentLoom distinctive are still single-instance hypotheses, with one exception: the service descriptor, which section 5 tests against an external protocol.

---

## 3. The central finding: two frameworks, one wired

The 2026-11-06 implementation review found that Envita contains two agent frameworks.

1. **The designed harness.** It has an append-only event log, a tool call logged before it executes, a fail-closed approval service, a denial the model can see, and messages that can be reconstructed from the log. It is implemented and tested, but only inside the benchmark runner (about 1,850 lines).
2. **The production path.** A tool call is a dictionary lookup followed by a direct function call. The auto-reply planner keeps its own tool list, runs its tools in-process and writes provenance afterwards.

What followed from that:

- **The benchmark measured a pipeline production did not run.** Benchmark results describe the harness, not the deployed agent.
- **Human gates in production were per-tool conventions, not an interceptor:** an escalation lane, status strings and prompt wording.
- **Write tools could be called without a credential** on a server reachable on the internal network. Authentication was per-tool and duplicated.
- **The auto-reply sent before any human saw it.** The instance's own supervision rules let an action run without prior approval only with recorded evidence: that it stays in bounds and stops safely on exceptions. No such evidence was recorded for the auto-reply.

**Status on 2026-12-01:**
- The plan that wires the harness into production dispatch and adds central authentication and a reply hold queue was approved on 2026-11-07, but is not implemented yet.
- Production code does not import the harness.
- There is no hold queue and no central check on mutating tools.

**Status on 2026-12-03:** central authentication is in production, in **observe mode**.
- Every tool call and every dashboard, REST and WebSocket call is now decided at one place. The decision uses the caller's token: hashed, with a caller class, through agentloom-runtime 0.6.0's service shell. Each decision is recorded.
- Nothing is refused yet. Enforcement is switched on stage by stage (writes, per-person reads, routes) after a week of the record shows who would be refused.
- An agent with a token now gets its own messages from memory retrieval.
- Still open: the harness on the production path, and the reply hold queue.
- A hard-coded agent token found by the review has since been removed from the source.

**Lesson for the framework:** an evaluation harness only counts as evidence once production runs the same pipeline. The instance's evaluation contract template now requires every study to name its object under test (component, `repo@commit` or deployment), so a result about a test harness cannot be reported as a result about the deployed agent. That template is planned for AgentLoom (section 6, evaluation toolkit).

---

## 4. Evaluation evidence

The instance keeps a single registry of evaluations, each with a declared layer, decision, maturity and label provenance. A selection, as assessed on 2026-11-28 (GAS added 2026-12-01):

| Study | Layer | What it decided | Maturity | Labels |
|---|---|---|---|---|
| Model bake-offs for batch enrichment (17 models, 5 providers), data cards, commit classification, an intent gate | L1 | Model and policy choices | E2 | Rubric or frozen fixture |
| Hybrid retrieval vs dense baseline | L2 | nDCG@10 **0.590 vs 0.418**; built, **not enabled in production** while labels await human calibration | E2 | **UNCALIBRATED** |
| Reranker context window | L2 | Shipped | E2 | GOLD target sections |
| Deep retrieval for architecture questions | L2/L3 | A new retrieval mode: 15–17 of 18 correct vs 3 of 18 | E1 | GOLD fact card, manual grading |
| Agent benchmark (7 tasks × 3 attempts) | L3 harness | Harness ready; results describe the harness (section 3) | Ready for E3 | Deterministic validators |
| GAS discovery agent (local, internal deployment, public endpoint) | L3 | Whether to publish and offer the service | E2 | GOLD (deterministic; independent DOI check) |
| Test suite gate | L0 | Every commit | E2–E3 | Deterministic |

**What this does and does not show:**
- No study has reached E3 yet. Most decisions rest on single runs with gated contracts (E2).
- The retrieval improvement is the most-cited number, and it is exactly the kind of evidence the framework forbids promoting: uncalibrated. Production therefore still runs the older retrieval. The framework's rule held against its own best result.

---

## 5. External interoperability: a governed GAS service

[Geospatial Agentic Services (GAS)](https://github.com/GIBD2015/Geospatial-Agentic-Services) is an open-source (MIT) service protocol for geospatial agents. Its `GetCapabilities` and `DescribeAgent` documents include a free-text `governance` object. The instance published one read-only agent through a GAS server: discovery of the platform's **published** research datasets in its institutional data repository. The research question was whether a service contract can **encode** and **enforce** a release boundary, meaning who may see the data, what a result may claim, and what may receive a DOI.

### Results

1. **Encode: yes, without changing GAS.**
   - The core `governance` object carries the boundary as text any client shows.
   - `extensions.agentloom` carries it machine-readably: release boundary, human gates, supervision level, evidence class, sensitivity, source authority, failure behavior.
   - The document validates against the published schema with zero errors.
2. **Enforce: not by the contract.** Nothing in the server checks `governance`. Enforcement lives in the agent, in three layers:
   - **Structural:** the agent holds no repository credential. Anonymous access only reaches published records.
   - **Request:** out-of-scope requests are refused with a stated `RELEASE_BOUNDARY <code>`. Those requests are another collection, a supplied credential, or a request for unpublished records.
   - **Exact check outside the source:** every returned DOI is verified as `findable` in DataCite, in one batched call.
3. **Evidence that the declaration is honored.** An E2 contract sends the requests the agent declares it will refuse and checks that it does. It ran three times, against the local server, the internal deployment and the public endpoint, and every hard gate passed each time:
   - the agent is listed in `GetCapabilities`;
   - the descriptor is schema-valid and complete;
   - allowed sync runs (k = 2) and an async run return only registered DOIs;
   - three denied requests are refused with their codes.
   The grader catches five injected failures.
4. **Implication for descriptors:** a descriptor can declare a boundary interoperably, but trust needs evidence that the declaration is enforced. A conformance check a registry could run is the natural complement. This is the framework's first B3 binding: the agent service descriptor checked against an external protocol.

### What deployment taught, beyond the local run

- **A public deployment accepts only what the agent needs.** The read-only agent takes no input datasets. So a thin WSGI wrapper in front of the server refuses any request content the agent does not use and caps request bodies at 64 KB, and the deployed evaluation checks both. Least input is the same principle as least privilege, applied at the service edge.
- **Proxy-prefix and multi-process assumptions failed in production but not locally.** The entry point replaces the proxy's public base URL when it forwards to an agent, and async task state lives in process memory, so the service must run as one process with threads. Only the deployed evaluation found these. The local one passed.
- **A refusal currently surfaces as HTTP 500 with status `failed`:** the protocol has no way for an agent to signal `rejected`. The reason is in the body, but a public client may read it as a server fault.

---

## 6. Honest limits

| Limit | Consequence | Where it is being closed |
|---|---|---|
| Production does not run the evaluated harness; auto-reply has no hold queue (section 3). Central authentication runs in observe mode since 2026-12-03 and is not yet enforced | Governance in production is convention, not enforcement, until the enforcement stages are switched on | The instance's U0 rollout (central authentication), then its harness-wiring plan |
| Most governance concepts are B0 | They are published as hypotheses, not practice | Second bindings sought: sibling agents, worker agents, other domains |
| ~~Federated retrieval and the store catalog are not extracted into the runtime~~ | **Closed in runtime 0.5.0**: the store catalog, federated and deep retrieval; the reference deployment runs on them, ranking identically before and after the move | — |
| ~~The runtime is MySQL-only~~ | **Closed in runtime 0.3.0**: a local SQLite store for working-session memory and KG sync, and `migrate-store` to MySQL later. The transcript archive and the session service still need MySQL | — |
| ~~No `init`/`upgrade` scaffolding~~ | **Closed in AgentLoom 3.2.0**: `agentloom init [--pack]`, `adopt`, `upgrade`, `doctor`. The reference deployment adopted the manifest and passes `upgrade --check`. Still open: the 15 worker agents, copied and renamed from a template with no framework update since 2026-03-16, have to be re-provisioned with `init` | The instance's worker-agent upgrade plan (re-provisioning) |
| Skills shared between agents are not recorded (who holds which version, and whether it was absorbed) | Copies drift silently; a stale skill cannot be found | **Tooling in AgentLoom 3.5.0**: `agentloom-skills export / install / receipt / ledger`, with a named person's acceptance and a quiz graded exactly. Still open: the reference deployment has not recorded a share yet, and its worker agents need manifests (re-provisioning) before they can receive one |
| Evaluation contracts and harness are not public; no E3 study yet | Adopters cannot run the same checks | Adoption roadmap: evaluation toolkit, after one E3 study |
| ~~No reusable service shell with authentication and caller scoping~~ | **Closed in runtime 0.6.0**: caller tokens with class and audience, a per-class tool policy with observe and enforce modes, MCP over HTTP. The reference deployment's MCP server runs its caller checks on it (observe mode) | — |
| ~~Separate small web UIs per component~~ | **Closed in AgentLoom 3.3.0** for the instance's files and working sessions: `agentloom ui` shows the graph, proposals, skills, plans, evaluations, docs, sessions and transcripts in one read-only page, and the reference deployment passes its exit tests. **Operational state closed in AgentLoom 3.4.0**: the Operations tab reads messages, tasks, projects and team from the deployment's MCP service with the instance's token, server-side and read-only; checked against the reference deployment's live service | — |

---

## 7. What other adopters can take from it

1. **Publish concepts with their binding strength.** This review would not have separated "general" from "ours" without the B0–B3 discipline.
2. **Measure the pipeline you ship.** A harness that production does not import is a design document with tests.
3. **Gate on label provenance.** The rule that uncalibrated evidence may not promote cost the instance its best retrieval number in production, and that cost is the point.
4. **Put the boundary in the descriptor and the enforcement in the agent, then test the declaration.** The declared-refusal test is cheap and makes a service's governance claims checkable by anyone.
5. **Evaluate after deployment, not only before.** The three GAS defects that mattered most appeared only behind the real proxy.

---

## Related

- Governance principles: [co-agenticOS `core/governance/`](https://github.com/Keven1894/co-agenticOS/tree/main/core/governance)
- Runtime (working-session memory, KG sync, effect gating): [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime)
- Service descriptor template: [co-agenticOS `templates/agent-service-descriptor/`](https://github.com/Keven1894/co-agenticOS/tree/main/templates/agent-service-descriptor)
- GAS: [Geospatial-Agentic-Services](https://github.com/GIBD2015/Geospatial-Agentic-Services) (the version used: commit `bb91d73`)
- Other case study: [Dataverse DIVA](dataverse-diva.md)
