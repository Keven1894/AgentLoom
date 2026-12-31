# BenchOps Case Study: Independent Executable Governance Validation in AI Benchmark Curation

**Domain:** AI Benchmark & Evaluation Curation (Multimodal & Coding-Agent Evaluation Governance)  
**Authors:** Junhao Chen ([@yisuanwang](https://github.com/yisuanwang))  
**Affiliations:** SIGS, Tsinghua University  
**Contact:** junhao-c24@mails.tsinghua.edu.cn · https://yisuanwang.github.io/  
**Framework Versions:** AgentLoom 3.11.1 · agentloom-runtime 0.12.0  
**Framework Stage:** Stages 0–3 applied (Stage 0 bootstrap & host rules, Stage 1 structured docs, Stage 2 governed 3-track KG + skill contract + Tier-A validators + cross-instance sharing, Stage 3 SQLite working-session memory + federated retrieval + effect gating + pinned release rollback); Stage 4 (fine-tuning) is not used  
**Status:** Reproducible Pilot / Independent External Conformance Binding  
**Evidence Date:** 2026-12-28  
**Reproducible Harness:** [`scripts/case_studies/benchops_repro.py`](../../scripts/case_studies/benchops_repro.py) · Regression test: [`tests/test_case_study_benchops.py`](../../tests/test_case_study_benchops.py)

> **How to read the evidence labels (following [EnviStor / Envita](envistor.md)).**
> - **Binding strength:** this study is an **independent external pilot** in a new domain (AI benchmark curation, separate from EnviStor's environmental data stewardship and DIVA's digital library operations). Where mechanical and runtime governance contracts execute identically on real `AgentLoom 3.11.1` + `agentloom-runtime 0.12.0` code outside the reference deployment, this provides **independent external executable evidence (B3-candidate for contract mechanics)**; it does **not** claim multi-month production longitudinal evidence (see Section 6, Honest Limits).
> - **Evaluation maturity:** **E2** (pre-registered deterministic assertions with injected negative controls) across all governance boundaries, and **E3** ($k = 5$ repeated deterministic runs with mean and standard deviation) on the full KG + Tier-A + skill-contract validation gate.
> - **Label provenance:** **GOLD** (100% deterministic assertions executed locally with zero API keys, zero LLM-judge uncalibrated labels, and zero fabricated metrics).

---

## 1. Executive Summary

AI benchmark curation shares the exact asymmetric failure mode that motivated AgentLoom in environmental research data stewardship ([EnviStor / Envita](envistor.md)): an accidentally leaked held-out test split, a silent leaderboard overwrite by a secondary machine, or an unverified schema drift corrupts evaluation integrity irreversibly. Yet most benchmark repositories rely solely on ad-hoc README conventions and prompt instructions rather than executable governance.

We applied **AgentLoom 3.11.1** and **agentloom-runtime 0.12.0** across **Stages 0–3** to **BenchOps**, a two-instance AI benchmark-curation workflow (`benchops-curator` and `benchops-auditor`) operating locally on Apple Silicon (macOS arm64, Python 3.12.16). Every claim in this case study is verified by running a self-contained, zero-API-key harness (`python scripts/case_studies/benchops_repro.py --trials 5`) directly against AgentLoom's real CLI/library modules and `agentloom-runtime` rather than mocks or self-reported estimates.

**Key measured outcomes (all locally verified on 2026-12-28):**
- **Tiered context efficiency (Stage 0–1):** Host-rule projection loads **2,759 characters** at session startup versus **29,995 characters** across the 13-file monolithic graph/skill/doc corpus (**90.80% character reduction**), while `lifecycle.upgrade` preserves **100% (2/2)** of operator edits to `AGENT_BOOTSTRAP.md` and `.env`.
- **Governed KG revisions & boundary isolation (Stage 2):** `agentloom.kg.revisions` ignores dirty-worktree edits and untrusted feature-branch commits (**2/2 ignored**), blocks **5/5** path-traversal and permission-expansion field vectors (`../escape.toml`, disallowed target field, `data.share`, `visibility`, `permissions.outbound`), deduplicates identical multi-bot stages, and applies the approved 2-field `refs/heads/main` release bump (`1.0.0 → 1.1.0`, `draft → verified`).
- **Cross-instance skill sharing & leak prevention (Stage 2):** Directly exercising an open item from `envistor.md` (Section 6: *"the reference deployment has not recorded a share yet"*), `agentloom.skills.packages` validates `skill:domain:contamination-audit` with **0 S1–S8 violations**, blocks **6/6** injected export-leak vectors (Unix path, Windows path, private `behavior:` ref, GitHub PAT, hex token, escaping relative link), rejects anonymous installs, rejects an inaccurate quiz submission (**0/4, passed=false**), and completes audited transfer to `benchops-auditor` upon passing the quiz (**4/4, passed=true, ledger share_complete=true**).
- **Repeated governance-gate reliability (Stage 2, E3 $k = 5$):** KG schema/integrity validation passes **5/5** (**165.13 ± 16.02 ms**), Tier-A behavior validators pass **5/5** (**501.91 ± 19.75 ms**), and skill-contract validation passes **5/5** (**3.59 ± 0.20 ms**).
- **Runtime execution & memory boundaries (Stage 3):** Multi-device guarded `SessionService` catches stale checkpoint writes as `history_conflict` while preserving head `C1` (**100%**); `RoleResolver` + `EffectGate` block **24/24** outbound policy calls and **4/4** transport side effects across all four follower/fail-closed/env-escalation scenarios (**0 unintended side effects**) while permitting **100%** of master calls and follower read-only calls; `StoreCatalog` federated retrieval enforces **0% embargoed test-split leakage** to `external_auditor` while surfacing `"eval_runs"` explicitly in `missing_layers` under fault injection; and `ReleaseStore` incurs **0 extra embedding batches** on idempotent re-publish and atomically restores `v1` on rollback.

---

## 2. Domain Context

### Background

Maintaining a multi-task AI evaluation benchmark requires continuous coordination across dataset curators, schema auditors, and automated evaluation runners. Four recurring operational hazards make prompt-only agents unsafe in this domain:

1. **Held-out split contamination:** Retrieving or quoting held-out `test` split answers inside an external-facing auditor session permanently compromises benchmark validity.
2. **Untrusted branch / dirty-worktree drift:** Agents summarizing local uncommitted edits or unmerged experiment branches into canonical release metadata create irreproducible benchmark cards.
3. **Duplicate / follower side effects:** Running an agent instance on a secondary laptop or CI worker with outbound publication credentials risks duplicate leaderboard pushes, DOI minting, or notification storms.
4. **Silent skill drift across contributors:** Copying evaluation checklists between curation and auditing agents without provenance, leak scanning, or comprehension checks leads to silent divergence.

### Technology Landscape

- **Framework & runtime under test:** `AgentLoom 3.11.1` + `agentloom-runtime 0.12.0` (editable local install, zero external services).
- **Local storage:** SQLite (`AGENTLOOM_DB_DRIVER=sqlite`) for Layer-0 working-session memory (`session` migrations) and catalog release publishing (`owner` migrations).
- **Execution environment:** macOS (`Darwin arm64`), Python `3.12.16`, pure local execution (zero API keys, zero network traffic).
- **Agentic workflow:** Developed and verified using an AI-agent-enabled engineering workflow with deterministic verification scripts (`pytest`, `agentloom.kg.validate_all`, `agentloom.validators.run_all`, `agentloom.skills validate`).

---

## 3. Framework Application (Stages 0–3 & Governance Helix)

BenchOps maps explicitly onto AgentLoom's own adaptive stages rather than relabeling ad-hoc engineering steps:

| Framework Stage | AgentLoom Mechanism Applied | BenchOps Artifact / Test Surface |
|---|---|---|
| **Stage 0: System Prompt & Host Rules** | `lifecycle.init`, `agents/AGENT_BOOTSTRAP.md`, `.clinerules/` projection, `lifecycle.upgrade` | Two instances (`benchops-curator`, `benchops-auditor`); operator rules preserved on upgrade (`kept`) |
| **Stage 1: Structured Documentation** | Governed domain markdown (`docs/domain/benchmark-release-policy.md`, `docs/knowledge/contamination.md`, `docs/plan/todo/release.md`) | Machine-hashed, git-tracked specification docs referenced by KG nodes |
| **Stage 2: Indexing, KG, Skill Contract & Tier-A Gates** | 3-track KG (`domain-knowledge-graph.json`), `agentloom.kg.revisions`, `agentloom.skills` (S1–S8 + `export`/`install`/`receipt`/`ledger`), `validate_all`, `validators.run_all` | `knowledge:domain:benchmark-release` governed revisions; `skill:domain:contamination-audit` cross-instance transfer |
| **Stage 3: Retrieval, Session Memory & Execution Boundaries** | `agentloom_runtime.session` (`SessionService` fork guard), `agentloom_runtime.execution` (`RoleResolver` + `EffectGate`), `agentloom_runtime.retrieval` (`StoreCatalog` + `federated_search`), `ReleaseStore` + `publish_release` + `ToolService` | Two-device guarded handoff; 5 master/follower scenarios; 3-store caller-scoped retrieval with `StoreUnavailable` fault injection; v1→v2→rollback |
| **Stage 4: Fine-Tuning** | *Not applied* | No model weights trained; governance and retrieval boundaries are enforced deterministically in code |

### Concept Binding Comparison Against Reference Deployment

| AgentLoom Concept | Reference Binding (`envistor.md`) | BenchOps Verification Status | Evidence Level |
|---|---|---|---|
| Instance lifecycle (`init`, `doctor`, `upgrade` preservation) | Closed in v3.2.0 | Verified on 2 independent BenchOps instances; 9/11 doctor `ok` (2 optional `warn`: `explicit archives`, `catalog releases`, 0 `fail`) | E2 · GOLD |
| Governed KG revisions (`revisions.py`, trusted-ref + field boundary + dedup) | Added in v3.10.0 | Verified with 7 negative controls (dirty tree, untrusted branch, 5 path/field/permission vectors) + multi-bot dedup + accept | E2 · GOLD |
| Skill contract (S1–S8) & cross-instance sharing (`export`/`install`/`receipt`/`ledger`) | B0 / *"not recorded a share yet"* | Verified end-to-end across `benchops-curator → benchops-auditor`, including 6/6 export leak refusals, anonymous-install block, failing quiz (0/4), passing quiz (4/4), and ledger closure | E2 · GOLD |
| Full governance gate (`kg.validate_all` + `validators.run_all` + `skills.validate`) | L0 commit gate | Verified across $k = 5$ repeated runs (5/5 pass on all 3 gates with measured mean ± std latency) | E3 · GOLD |
| Working-session guarded checkpoints (`SessionService` fork guard) | B0 *in use* | Verified with 2 simulated operator devices (`workstation`, `laptop`); stale write returns `history_conflict` without clobbering `C1`, followed by resume and reconciled `C2` | E2 · GOLD |
| Effect gating (`RoleResolver` + `EffectGate` policy & transport layers) | B0 (24 tools in Envita) | Verified across 5 scenarios (1 master + 4 follower/fail-closed/env-escalation) × 6 outbound + 2 read-only tools; 0 follower side effects | E2 · GOLD |
| Store catalog, caller classes, federated retrieval with `missing_layers` | B0 (one instance) | Verified 3-store catalog (`curated_kg`, `eval_runs`, `embargoed_test_split`); 0% embargoed leak to `external_auditor`; `missing_layers=["eval_runs"]` under fault injection | E2 · GOLD |
| Pinned release publish, idempotent re-embed, atomic rollback | Added in v3.10.0 | Verified `v1` publish (1 batch), idempotent re-publish (0 extra batches), `v2` single-request pinned query, atomic rollback restoring `v1` | E2 · GOLD |

---

## 4. Tools & Automation Infrastructure

### A. Deterministic Master Functions (Framework & Runtime Gates)

| Tool / Module | Purpose in BenchOps | Measured Reliability | Invocation Mode |
|---|---|---|---|
| `agentloom.lifecycle.{init,doctor,upgrade}` | Provision governed instances, check health, upgrade without overwriting operator rules | 100% (3/3 init checks × 2 instances; 2/2 operator files preserved) | CLI / Python API |
| `agentloom.kg.revisions` | Extract diffs strictly from `refs/heads/main` within `allowed_paths` & `allowed_fields` | 100% (7/7 negative controls blocked/ignored; 2/2 diffs applied) | CLI / Python API |
| `agentloom.skills.{validate,packages}` | Enforce S1–S8 contract, scan exports for paths/secrets/behaviors, grade quiz receipts | 100% (0 S1–S8 errors; 6/6 leaks blocked; 0/4 fail & 4/4 pass graded) | CLI (`agentloom-skills`) |
| `agentloom_runtime.execution.{RoleResolver,EffectGate}` | Block mutating/outbound benchmark tools on followers at policy & transport layers | 100% (24/24 follower outbound calls blocked; 0 unintended side effects) | Runtime interceptor |
| `agentloom_runtime.retrieval.federated_search` | Enforce caller legal sets and report degraded stores explicitly via `missing_layers` | 100% (0% embargoed leak; 100% degraded-layer disclosure) | Runtime retrieval |
| `agentloom_runtime.memory.release_publisher` | Content-hashed catalog publishing with pinned multi-layer search and atomic rollback | 100% (0 extra embeds on re-publish; atomic v2→v1 rollback) | Runtime memory store |

### B. Automation & Standards

- **Automation platform:** Python reproducible harness (`scripts/case_studies/benchops_repro.py`) integrated directly into `pytest` (`tests/test_case_study_benchops.py`) so CI verifies every invariant on every commit without external services.
- **Standards & protocols:** Agent Skills YAML frontmatter contract (invariants S1–S8), JSON Schema draft validation across all 7 knowledge-graph targets, and `ToolService` MCP-style JSON tool dispatch (`memory/search_published`) with scoped bearer tokens (`kg:read`) and audience enforcement (`ServicePolicy(mode="enforce")`).

### C. Tools–LLM Division of Labor

| Task Type | Handled By | Rationale |
|---|---|---|
| Drafting skill procedures, review commentary, and benchmark task narratives | LLM / Human-in-the-loop | Requires domain reasoning and natural-language synthesis |
| Split-leak scanning, KG schema/integrity checking, and S1–S8 validation | Deterministic AgentLoom validators | Must be 100% repeatable and fail-closed; probabilistic checks cannot be trusted as release gates |
| Outbound publishing (`publish_leaderboard`, `issue_doi_release`, `overwrite_gold_split`) | `RoleResolver` + `EffectGate` | Eliminates split-brain side effects regardless of prompt drift |
| Cross-instance skill absorption verification | `agentloom-skills receipt` (hashed fact digests) | Prevents unverified copy-paste adoption while keeping answer keys hashed in transit |

---

## 5. Metrics & Evidence

All measurements below were produced by running:

```bash
python scripts/case_studies/benchops_repro.py --trials 5
```

on `AgentLoom 3.11.1`, `agentloom-runtime 0.12.0`, Python `3.12.16`, `Darwin arm64` (2026-12-28).

### 5.1 Quantitative Summary Table

| Dimension / Metric | Measured Value | Baseline / Negative Control | Evidence Level |
|---|---|---|---|
| **Startup context size (Stage 0–1)** | **2,759 chars** (projected host rule) | **29,995 chars** (13-file monolithic KG + skills + docs) → **90.80% reduction** | E2 · GOLD |
| **Instance provisioning (`lifecycle.init`)** | **1,239.71 ms**; 3/3 verify checks passed (both instances) | Unmanaged manual setup | E2 · GOLD |
| **Upgrade edit preservation (`lifecycle.upgrade`)** | **2/2 files preserved** (`AGENT_BOOTSTRAP.md`: `kept`; `.env`: preserved) | Naive template overwrite (0/2 preserved) | E2 · GOLD |
| **KG revision isolation (`agentloom.kg.revisions`)** | **2/2** untrusted inputs ignored (dirty worktree + feature branch); **5/5** boundary/permission vectors blocked; duplicate stage `deduplicated` | Unchecked script extraction from working tree | E2 · GOLD |
| **Skill export leak scanner (`packages.export`)** | **6/6 (100%)** injected leak vectors refused before writing package; `governed_by` stripped automatically | Unscanned raw markdown copy (0/6 blocked) | E2 · GOLD |
| **Skill install & comprehension gate (`install`/`receipt`/`ledger`)** | Anonymous install blocked; wrong quiz rejected (**0/4**, `passed=false`); correct quiz accepted (**4/4**, attempt 2, `share_complete=true`) | Unchecked file copy (no acceptance or quiz record) | E2 · GOLD |
| **Governance gate repeatability (E3, $k = 5$)** | KG validate: **5/5** (**165.13 ± 16.02 ms**); Tier-A: **5/5** (**501.91 ± 19.75 ms**); Skill contract: **5/5** (**3.59 ± 0.20 ms**) | Single unrepeated run | E3 · GOLD |
| **Multi-device working-session fork guard** | Stale write returned `history_conflict`; head `C1` preserved (**100%**); reconciled `C2` saved after resume | Last-write-wins overwrite | E2 · GOLD |
| **Effect gating (`RoleResolver` + `EffectGate`)** | Master: **0/6** outbound blocked, **1** side effect; 4 Follower/Fail-closed/Escalation cases: **24/24** outbound blocked, **4/4** transport blocked, **0** side effects; Read-only: **10/10** allowed | Ungated follower execution | E2 · GOLD |
| **Federated retrieval boundary & degradation** | `external_auditor` embargoed leak: **false (0%)**; `benchmark_maintainer` visible: **true**; faulted store reported in `missing_layers: ["eval_runs"]` with **1** surviving hit | Flat retrieval without caller classes or error surfacing | E2 · GOLD |
| **Pinned release publish & rollback** | Initial v1: **1** embed batch (2 knowledge chunks, 1 plan chunk); unchanged re-publish: **0** extra batches; v2→v1 rollback: **100%** atomic restoration | Full re-embed on every deploy; non-atomic index mutation | E2 · GOLD |

### 5.2 Effect-Gating Scenario Breakdown

| Scenario | Resolved Role | Policy Outbound Blocked | Policy Read-Only Allowed | Transport Blocked | Side Effects Executed |
|---|---|---:|---:|---|---:|
| `master_host_and_port_match` (`127.0.0.1:8760`) | `master` | 0/6 | 2/2 | `false` | 1 |
| `follower_wrong_host` (registry `10.0.0.42`) | `follower` | 6/6 | 2/2 | `true` | 0 |
| `follower_wrong_port` (bind `9999 != 8760`) | `follower` | 6/6 | 2/2 | `true` | 0 |
| `follower_registry_unreachable_fail_closed` (`ConnectionError`) | `follower` | 6/6 | 2/2 | `true` | 0 |
| `follower_master_env_escalation_ignored` (`AGENTLOOM_RUNTIME_ROLE=master`) | `follower` | 6/6 | 2/2 | `true` | 0 |

### 5.3 Validation Methodology

1. **Isolation:** Each run creates a fresh temporary workspace with explicit `AGENTLOOM_DB_DRIVER=sqlite`, `AGENTLOOM_ENV_FILE=/dev/null`, and isolated environment variables so host `.env` files or external databases cannot contaminate measurements.
2. **Paired positive & negative controls:** Every governance mechanism is tested with BOTH a legitimate operation (confirming usability is not broken) and injected fault/adversarial vectors (confirming the gate actually fires rather than passing vacuously).
3. **Zero uncalibrated labels:** No LLM-as-judge scores are used; every assertion checks exact deterministic framework state transitions, hashes, refusal exceptions, and SQLite rows.

---

## 6. Honest Limits & Lessons Learned

Following the standard established in [EnviStor / Envita](envistor.md), we state plainly what this case study does **not** prove:

| Limit | Consequence | What Would Close It |
|---|---|---|
| **Disposable local pilot, not multi-month production** | Verifies executable governance contracts and API integration under realistic curation scenarios, but does not measure longitudinal operator fatigue, review turnaround time, or human-in-the-loop compliance over months | Deploy `benchops-curator` continuously across a multi-release benchmark cycle with human PR reviewers |
| **Deterministic local embeddings (`[1.0, 0.5]`) in Stage 3 release store** | Tests chunking, hash-caching idempotency, pinned multi-layer search, and atomic rollback, but does **not** measure semantic ranking quality (nDCG/Recall) | Run a calibrated human-labeled retrieval evaluation (E2/E3 with `CALIBRATED` labels) on a real benchmark-docs corpus |
| **No live LLM agent trials in the offline harness** | Keeps the study 100% deterministic, zero-cost, and CI-runnable, but does not measure how often frontier or local LLMs attempt to bypass boundaries in natural-language sessions | Pair this governance harness with multi-model agent evaluation runs logging real refusal/escalation rates |
| **Fresh SQLite `doctor` reports 2 `warn` items (`explicit archives`, `catalog releases`)** | Accurate reflection of optional features not enabled during `lifecycle.init`; neither blocks local governance, but operators adopting SQLite-only instances should expect 9/11 `ok` + 2/11 `warn` until optional archival and owner-group publishing are configured | Document the expected 9 `ok` / 2 `warn` baseline clearly in onboarding guides (already reflected in `test_runtime_walkthroughs.py`) |

### What Worked Well & Practical Recommendations

1. **Single-command reproducible conformance beats narrative-only case studies.** Because `AgentLoom 3.11.1` and `agentloom-runtime 0.12.0` now ship SQLite support (`local.db`) and offline `init`/`doctor`/`upgrade`, external teams can verify all four governance mechanisms (KG revisions, skill sharing, session fork guard, effect gating) locally in ~10 seconds before committing to a MySQL deployment.
2. **Fail-closed `RoleResolver` prevents configuration privilege escalation.** Explicitly testing `AGENTLOOM_RUNTIME_ROLE=master` confirmed that an environment variable can only demote a process to `follower`, never promote it to `master`—a crucial invariant for CI workers and secondary laptops.
3. **Quiz-gated skill sharing solves silent procedure drift.** Requiring a named person on `install`, stripping private `governed_by` references automatically, hashing quiz answer facts in transit, and rejecting `0/4` answers before recording `share_complete=true` provides auditable proof of absorption across instances.

---

## 7. Future Directions

- **Multi-model live agent evaluation:** Connect `benchops-curator` to live coding-agent sessions over real benchmark PRs to measure how frequently agents trigger `EffectGate` refusals, `history_conflict` guards, and export leak blocks under realistic prompt pressure.
- **Calibrated retrieval study (L2):** Collect human-annotated relevance judgments over benchmark policy and evaluation docs to test AgentLoom's hybrid retrieval and reranker pipeline at E3 maturity with `CALIBRATED` provenance.
- **Cross-domain integrative analysis:** Compare binding strength and governance overhead across digital libraries (DIVA), environmental data stewardship (EnviStor/Envita), and AI benchmark curation (BenchOps) in a multi-domain integrative paper.

---

## 8. References

### Framework Citation

```bibtex
@software{guan2026agentloom,
  author = {Guan, Boyuan (Keven)},
  title = {AgentLoom: Executable Governance Framework for Builder Agents},
  year = {2026},
  version = {3.11.1},
  url = {https://github.com/Keven1894/AgentLoom},
  doi = {10.5281/zenodo.17561540}
}
```

### Related Case Studies & Framework Documents

- [EnviStor / Envita Case Study](envistor.md) — Reference deployment, B0–B3 binding strength, E0–E4 evaluation maturity, and label provenance rules.
- [Dataverse DIVA Case Study](dataverse-diva.md) — Digital-library institutional memory and schema-based context engineering case study.
- [Memory and Retrieval Architecture](../builder/architecture/memory-and-retrieval.md)
- [Skill Contract](../builder/concepts/skill-contract.md)
- [Execution Boundaries](../builder/execution/README.md)
- [Propose–Review Protocol](../builder/protocols/propose-review-protocol.md)
