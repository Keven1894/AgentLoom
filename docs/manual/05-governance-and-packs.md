# Module 5: Governance, Supervision & Domain Packs (`co-agenticOS`)

**Who this is for:** **PIs, team leads, and governance reviewers** supervising human-AI teams, and **domain pack authors** packaging discipline knowledge in `co-agenticOS`.

---

## 1. The Dual-Helix Model & Five Core Governance Principles

AgentLoom pairs two interlocking strands to produce **Reliable Probabilistic Intelligence**:
- **Learning / Engineering Strand (`AgentLoom` + `agentloom-runtime`):** memory, retrieval, skills, knowledge graphs, and tooling.
- **Governance / Safety Strand (`co-agenticOS`):** culture, checkable principles, supervision levels, and per-field domain packs.

![Dual helix architecture](../assets/figures/g10-co-agenticOS-helix.png)

Every domain pack in [`co-agenticOS`](https://github.com/Keven1894/co-agenticOS) inherits **five core governance principles** (`core/governance/`):

| Principle | Core Rule | What a Domain Pack Decides |
|---|---|---|
| **G-1: Accountable Human Gate** | Irreversible, external, or high-consequence actions require a named human decision — never an anonymous rubber stamp. | Which actions in this discipline are gated (e.g., minting a DOI, emailing stakeholders, publishing a map). |
| **G-2: Evidence Class & Asymmetric Authority** | Distinguish deterministic/exact facts from statistical/LLM outputs; uncalibrated evidence may inform, never promote a change. | What evidence threshold is required before a deliverable passes QA. |
| **G-8: Four-Level Supervision Gradient** | Assign each task class an explicit level: **Automated** → **Oversight** (post-hoc audit) → **HITL** (prior human approval) → **Forbidden** (outside permitted actions). | Which tasks belong at each level and what evidence allows moving a task toward higher autonomy. |
| **M1: Fail Direction Follows Recoverability** | Security, authorization, and destructive boundaries **fail closed**; advisory components (slow search store, optional reranker) **fail open** with explicit reporting. | Which domain checks must halt execution vs. warn and continue. |
| **G-6: Source Authority** | Live structured state overrides message history for current status; curated docs/KG override old plans for canonical design. | Authoritative data sources and conflict-resolution rules for the field. |

```mermaid
flowchart LR
    L4["Forbidden (Outside permitted actions)"]
    L3["HITL (Prior human approval required)"] -->|"Recorded E2/E3 evidence"| L2["Oversight (Post-hoc human audit)"]
    L2 -->|"Proven bounds & safe stop"| L1["Automated (Routine deterministic tasks)"]
```

Deep dive: [Dual-Helix Clarification](../dual-helix-clarification.md) · [co-agenticOS Core Governance](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/README.md).

---

## 2. One-Page Playbook for PIs & Governance Reviewers

You do not need to write code or open an IDE to govern an AgentLoom team. Follow this recurring review checklist (most steps happen inside `agentloom ui`):

1. **Weekly health check (`agentloom ui` → Overview):**
   - Click **Run checks**; confirm KG schemas, Tier-A validators, and skill contracts report `0 violations`.
   - Check **Managed files** for unmerged `.agentloom-new` conflicts.
2. **Approve durable knowledge (`agentloom ui` → Proposals & Timeline):**
   - Read each pending proposal's justification and `UPDATE_LOG`.
   - Verify the change belongs in canonical knowledge (not a temporary plan or raw task note).
   - Approve by running the copied `accept_proposal` command or merging the review PR.
3. **Gate incoming shared skills (Channel C1):**
   - Never allow silent copy-paste of skills between team agents.
   - Require `agentloom-skills install <pkg> --accepted-by "<Your Name>"` and confirm the receiving agent passes its comprehension quiz (`receipt` recorded in the sharer's ledger).
   - Periodically check `agentloom-skills ledger list --stale` to catch agents running outdated procedures.
4. **Enforce supervision levels (G-8):**
   - Keep external communications, data releases, and publication steps at **HITL** until recorded E2/E3 evidence proves the workflow stays in bounds.
   - Review Mode C **Operations** (messages, tasks, projects, team) for escalations and blockers.
5. **Check evidence labels before citing or publishing:**
   - Verify claims carry honest `B0–B3` / `P0–P2` / `E0–E4` labels (see [Module 7 §1](07-reference-and-troubleshooting.md#1-evidence--evaluation-labels-quick-guide)) and copy citations via `agentloom cite` or Workbench **Copy Citation**.

---

## 3. Using Domain Packs (`--pack`)

A **domain pack** bundles a discipline's governance placements (`docs/governance/<pack>/governance.md`), rubrics, and reusable skills (`agents/skills/domain/*.md`).

### Available packs in `co-agenticOS v1.2.0`

| Pack | Focus | Included Seed Skills |
|---|---|---|
| `general` | Cross-discipline human-AI collaboration | `stakeholder-update`, `notify-person-and-agent`, `cite-source-between-agents` |
| `gis` | Geospatial data acquisition & analysis | `collect-nasa-earthdata`, `dem-bathtub-inundation-analysis` |
| `digital-libraries` | Research data management & FAIR publication | `publication-rights-review` + FAIR/EML contracts & calibration rubric |
| `scientific-visualization` | Figures, maps & research presentations | `figure-provenance-record`, `publication-map-composition`, `results-presentation-prep` |

### Installing and verifying packs

```bash
# Automatic verified download (no co-agenticOS clone needed):
agentloom init my-project --name "Coastal Lab" --pack general --pack gis

# Offline or custom local co-agenticOS checkout:
agentloom init my-project --name "Coastal Lab" --pack gis --offline --co-agenticos /path/to/co-agenticOS

# Check installed packs against their recorded SHA-256 tree hash:
agentloom doctor
```

Every downloaded pack is fetched over HTTPS from GitHub only, bounded in size and member count, stripped of symlinks or traversal paths, and verified against a SHA-256 hash of its extracted file tree (`PACK_HASHES` in `AgentLoom`, or recorded in `.agentloom/instance.json` when using `--trust-new-pack-release`).

```mermaid
flowchart LR
    Req["agentloom init --pack X"] --> Local{"--co-agenticos or env set?"}
    Local -->|"Yes"| Use["Use local checkout"]
    Local -->|"No"| Cache{"Valid tag in cache?"}
    Cache -->|"Yes (re-hashed)"| Use
    Cache -->|"No (online)"| DL["HTTPS fetch co-agenticOS tag tarball"]
    DL --> Guard["Allow-list domains/, size/member caps, no symlinks"]
    Guard --> Hash["Verify sorted tree SHA-256 against PACK_HASHES"]
    Hash --> Atom["Atomic rename into cache"] --> Use
    Use --> Inst["Write docs/governance/ + mapped domain skills + manifest"]
```

Deep dive: [Domain Packs Guide](../guides/packs.md).

---

## 4. Authoring a New Domain Pack in `co-agenticOS`

If your discipline (for example public health, ecology, civil engineering, or digital humanities) does not have a pack yet:

1. Clone [`Keven1894/co-agenticOS`](https://github.com/Keven1894/co-agenticOS) and copy `templates/domain-pack/` to `domains/<your-field>/`.
2. Fill in `README.md` and **`governance.md`** (mapping the five core principles `G-1`, `G-2`, `G-8`, `M1`, `G-6` to concrete gates, data-sensitivity tiers, and supervision levels in your field).
3. Add domain skills under `domains/<your-field>/skills/<skill-name>/SKILL.md` using the Agent Skills frontmatter layout — generalize out all internal hosts, personal IDs, and institution-specific paths, and attach honest evidence labels (`seed` / `in use` / `established`, `B0–B3`, `P0–P2`).
4. Add an evaluation rubric under `evaluation/` if applicable.
5. **Test your pack end-to-end** against a clean AgentLoom instance:
   ```bash
   agentloom init /tmp/pack-test --name "Pack Test" --pack <your-field> --co-agenticos /path/to/co-agenticOS
   agentloom doctor --root /tmp/pack-test --co-agenticos /path/to/co-agenticOS
   ```
   Confirm KG validators pass, 8/8 Tier-A validators pass, `agentloom-skills validate` reports `0 violations`, and all relative links resolve.

---

## 5. Exposing an Agent as a Governed External Service

When publishing an agent over an external protocol (such as MCP or Geospatial Agentic Services / GAS), pair the endpoint with the nine governance fields in `co-agenticOS/templates/agent-service-descriptor/`:
- **Release boundary** (what data may be exposed vs. refused),
- **Evidence class** of outputs (exact vs. statistical/estimated),
- **Human gate placement** (which actions require approval before execution),
- **Supervision level**, **data sensitivity**, **source authority**, and **failure semantics**.

Remember the lesson from the GAS interoperability evaluation ([EnviStor Case Study §5](../case-studies/envistor.md)): *a descriptor declares a boundary, but enforcement must live in the agent itself* (credential-free structural isolation, explicit request refusal codes, and deterministic external checks).

Deep dive: [Agent Service Descriptor Architecture](../builder/architecture/agent-service-descriptor.md).
