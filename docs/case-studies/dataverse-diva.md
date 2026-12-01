# Dataverse DIVA Case Study

**Domain:** Digital Libraries & Institutional Repositories
**Source Project:** DIVA (Dataverse Intelligent Virtual Assistant), an agent that operates a university library's Dataverse installation
**Extraction Date:** 2025-11-10
**Status:** Production system; 3+ months of continuous operation at extraction
**Framework Stage:** Stages 0–3 applied (system prompt, documentation, indexing, retrieval); Stage 4 prepared, not run
**Primary Contact:** Dr. Boyuan (Keven) Guan (bguan@fiu.edu)

> **How to read this case study (note added 2026-12-01).** It was written in November 2025, before the framework's evidence rules: binding strength, the E0–E4 evaluation maturity levels and label provenance. Every number below was **self-reported at extraction** from the project's own logs and tests and has not been re-measured since. By today's rules, the metrics are **E0–E1** (single runs, no pre-registered contract) with **uncalibrated** labels: they describe the project, but they are not established framework evidence. The source archive is not part of this repository. For a case study written under the current rules, see [EnviStor / Envita](envistor.md).

---

## Executive Summary

DIVA is a production AI agent for operating an institutional repository platform. For one Dataverse installation it acts as both a **virtual system administrator** and a **core developer**: it documents and runs end-to-end operational workflows in an environment with strict compliance needs.

**Key takeaways (self-reported, 2025-11):**
- **Domain specialization:** an agent for digital-library operations; the pattern is relevant to other Dataverse installations.
- **Framework application:** Stages 0–3 applied in order: context capture → documentation → indexing → retrieval. 157+ documents and 11,500+ lines of code are indexed.
- **Institutional memory:** a tiered rules-as-memory configuration. The team reported consistent procedures across 50+ sessions and an estimated 87% reduction in context tokens.
- **Schema-based context engineering:** a "schema-as-chunking" prompt template. Implicit-relationship accuracy for Llama 3.2 3B rose by 23 percentage points on the project's own question set.
- **Local small models:** 52.6% accuracy for a local 3B model on a 95-question comprehension set (190 trials); no security incidents recorded during the period.

---

## Alignment with the framework stages

| Stage | Evidence from DIVA | Implication |
|-------|-------------------|-------------|
| **Context Capture** | Automated logging across server operations, deployments, email and documentation (157+ files, 10k+ lines) | Comprehensive multi-source capture is feasible in a legacy enterprise system |
| **Documentation** | Structured learning journey, skills matrix, lessons learned, ADR-style decisions | Documentation serves as the knowledge base for later stages, not as overhead |
| **Indexing** | Hierarchical, searchable repositories with tiered rule sets and schema catalogs | Hybrid indexing without a dedicated vector database |
| **Retrieval (RAG)** | Command-line retrieval with schema-enriched prompts for local models | Grounding on small models can work when combined with schema metadata |
| **Fine-Tuning** | A curated transcript corpus prepared; no training run | A possible next step; not evidence yet |

---

## Research streams and findings (self-reported, 2025-11)

### 1. Local small-model evaluation
- **Question set:** 95 questions over configuration files; 190 trials.
- **Models:** Llama 3.2 1B and 3B, run locally.
- **Results:**
  - the 3B model reached **52.6%** overall accuracy (+47% relative to 1B);
  - explicit-credential questions were answered at 100%, while the 1B model refused some of them;
  - multi-step questions stayed at about 20% for both models.
- **Template:** the schema-as-chunking template (structure, relationships, critical facts, ambiguities) raised implicit-relationship accuracy from **42.3% → 65.4%** (+23 pp).
- **Limits:**
  - single question set written by the project;
  - no significance test;
  - no second annotator.

### 2. Institutional memory
- **Technique:** tiered rule files (core identity → standards → external docs → archives).
- **Reported outcome:** consistent procedures across 50+ sessions; an estimated 87% token reduction; new agent instances onboard without a prior session.
- **Relation to the framework:** rules-as-memory is an early form of what AgentLoom now calls curated knowledge with host rule projection.

### 3. Domain-specific agent architecture
- **Roles:** one agent handles system administration, application development and operations (email, documentation).
- **Reported metrics:**
  - team satisfaction 9.2/10;
  - 50+ deployments without failure;
  - an estimated 60–100 hours saved per month.
- **Limits:** these figures are estimates from a single team; there was no baseline period.

### 4. Agent learning and evolution
- **Artifacts:** skills matrix, session timelines, lessons-learned archive.
- **Gap:** competency scoring needs a standard rubric before it can be compared beyond this project.

---

## Possible outputs (as planned in 2025-11; status not tracked here)

| Topic | Possible venue | What it would still need |
|-------|---------------|--------------------------|
| Schema-based context injection for local models | NLP venue | Anonymized templates; a second question set; significance tests |
| Institutional memory for session-independent agents | AI-systems venue | A comparison against an untiered baseline |
| An agent for digital-library operations | Digital-library venue | An adoption roadmap for other installations |
| Measuring agent skill acquisition in production | HCI venue | A standard proficiency rubric; longitudinal data; human feedback |
| Building AI agents for digital libraries | Practitioner workshop | A hands-on curriculum built from the design patterns |

---

## Identified gaps and follow-up tasks

1. **Multi-hop reasoning:** both models are at about 20% on multi-step questions. Try decomposition prompts or a larger local model.
2. **Ambiguity handling:** catalogue recurring ambiguous configuration terms and add disambiguation fields to the schema.
3. **Fine-tuning readiness:** build an anonymized prompt/response set and choose the objective (document QA or operations planning).
4. **Governance metrics:** instrument the logs to count governance interventions (incidents avoided, rollbacks).
5. **Competency rubric:** define a cross-project agent competency taxonomy so case studies can be compared.

---

## Citation

```
Guan, B. (2025). DIVA: Dataverse Intelligent Virtual Assistant.
Case study in AgentLoom, docs/case-studies/dataverse-diva.md.
```

---

_Prepared: 2025-11-09. Evidence note added 2026-12-01._
