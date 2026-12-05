# AgentLoom User Manual

Welcome to the **AgentLoom User Manual** — the single entry point for using, building, governing, extending, and operating AI agents built with the AgentLoom family.

> **Manual status (Wave 1):** Modules **M0** (this page), **M1** (Quickstart), **M2** (Local Workbench), and **M7** (Citation, Troubleshooting & CLI Reference) are live. Modules **M3–M6** (Building & Governing, Memory & Retrieval, Governance & Domain Packs, Developer & Ops) follow in Waves 2–3; links to the current deep-dive guides are provided in the table below.

---

## 1. What AgentLoom Is (30-Second Mental Model)

**AgentLoom** is a framework for building **governed AI agents** that work alongside people over long-running projects. Instead of keeping agent instructions in ad-hoc prompt files and one undifferentiated chat history, AgentLoom separates:

- **Governance principles & domain packs** (`co-agenticOS`) — rules, review gates, and discipline skills;
- **Authoring-time governance & local workbench** (`AgentLoom`) — 3-Track knowledge graphs grown via `propose → review → accept`, executable validators, checked skill contracts, skill sharing, and a localhost browser UI (`agentloom ui`);
- **Run-time memory, retrieval & execution boundaries** (`agentloom-runtime`) — cross-machine working-session memory (Layer 0), four-tier federated and deep retrieval, effect gating, and an authenticated MCP service shell.

![AgentLoom ecosystem](../assets/figures/g07-ecosystem.png)

### Four repositories, four roles

| Repository | Role | Current Baseline |
|---|---|---|
| [**co-agenticOS**](https://github.com/Keven1894/co-agenticOS) | Governance principles and per-field domain packs (`general`, `gis`, `digital-libraries`, `scientific-visualization`) | `v1.2.0` |
| [**AgentLoom**](https://github.com/Keven1894/AgentLoom) | Authoring-time framework: `agentloom init / upgrade / doctor / cite / ui`, KG governance, validators, `agentloom-skills` | `v3.7.0` |
| [**agentloom-runtime**](https://github.com/Keven1894/agentloom-runtime) | Run-time library: Layer 0 sessions (SQLite / MySQL / Session Service), KG & Tier 2/3 sync, federated & deep retrieval, `EffectGate`, `agentloom-server` | `v0.7.1` |
| [**agentloom-reference-instance**](https://github.com/Keven1894/agentloom-reference-instance) | Minimal working instance built with `agentloom init` — clone to first checkpoint in ~15 minutes | `main` (CI on 3 OSes) |

---

## 2. Role Navigator — Start Where You Are

You do **not** need to read this manual cover to cover. Pick the row that matches your role and follow its reading path:

| Role | Typical User | Your Goal | Start Here |
|---|---|---|---|
| **End User / Domain Practitioner** | Researcher, analyst, student, data curator | Get running in 15 min, work with a paired coding agent, inspect work in a browser without writing Python | [M1 Quickstart](01-quickstart.md) → [M2 Local Workbench](02-workbench.md) → [M7 Troubleshooting](07-reference-and-troubleshooting.md#3-troubleshooting--self-diagnosis) |
| **PI / Team Lead / Reviewer** | Faculty PI, project manager, QA lead *(browser-only, no IDE)* | Review KG proposals, act as named acceptor for shared skills, check team operations and citations | [M2 Local Workbench](02-workbench.md) → [M7 Citation Guide](07-reference-and-troubleshooting.md#2-citing-agentloom-in-publications) · *Deep dive:* [Propose–Review Protocol](../builder/protocols/propose-review-protocol.md) |
| **Agent Builder / Knowledge Steward** | Lab member building & maintaining an instance | Initialize an instance with `--pack`, maintain graphs & skills, share skills, run `upgrade` / `doctor` | [M1 Quickstart](01-quickstart.md) → [M2 Local Workbench](02-workbench.md) → *Deep dives (Wave 2 M3):* [Packs](../guides/packs.md), [Skill Sharing](../guides/skill-sharing.md), [Skill Contract](../builder/concepts/skill-contract.md) |
| **Software & Runtime Developer** | Python developer extending tools or integrating `agentloom-runtime` | Call runtime APIs (federated/deep retrieval, `EffectGate`, `service`), add MCP tools or custom validators | [M1 Quickstart](01-quickstart.md) → [M7 CLI Reference](07-reference-and-troubleshooting.md#4-cli--configuration-quick-reference) → *Deep dives (Wave 3 M4/M6):* [Memory & Retrieval](../builder/architecture/memory-and-retrieval.md), [Validator Guide](../builder/concepts/validator-authoring-guide.md) |
| **Deployment / DevOps / Security Engineer** | Systems admin, IT or cloud engineer | Migrate SQLite → MySQL, host Session Service, manage tokens, roll out `observe → enforce`, harden public endpoints | [M7 Troubleshooting](07-reference-and-troubleshooting.md#3-troubleshooting--self-diagnosis) → *Deep dives (Wave 3 M6):* [Execution Boundaries](../builder/execution/README.md), [Service Shell](https://github.com/Keven1894/agentloom-runtime/blob/main/docs/service/service-shell.md) |
| **Domain Pack Author** | Discipline expert packaging field rules & skills | Author a new pack in `co-agenticOS` with governance placements, skills, and rubrics | [M1 Quickstart](01-quickstart.md) → *Deep dives (Wave 2 M5):* [Packs Guide](../guides/packs.md), [co-agenticOS Integration](../guides/co-agenticOS-integration-guide.md) |
| **Evaluator / Academic Researcher** | Peer reviewer, benchmark reproducer, paper author | Inspect evidence levels, reproduce claims, cite exact Zenodo DOIs | [M7 Citation & Evidence](07-reference-and-troubleshooting.md) → [EnviStor Case Study](../case-studies/envistor.md) |

> **Human Manual vs. Agent Instructions:** This manual is written for *people*. Your coding agent reads machine-oriented files instead: `AGENTS.md` (and editor-specific rules generated by `agentloom-hostrules`), `agents/skills/`, and `agents/knowledge-graphs/`. Do not paste long manual prose into your agent's bootstrap file.

---

## 3. Plain-Language Glossary

| Term | Plain Meaning |
|---|---|
| **Instance** | One concrete agent repository (for your lab, project, or personal workflow), described by `.agentloom/instance.json`. |
| **3-Track Knowledge Graph** | Six JSON graphs splitting *Builder* vs. *Domain* roles across three tracks: **Skills** (procedures), **Knowledge** (architecture/facts), and **Behaviors** (governance rules). |
| **Propose → Review → Accept** | How durable knowledge enters a graph: an agent writes a proposal JSON + update log, a human reviews it in `agentloom ui`, and accepts or rejects it via CLI. |
| **Skill Contract (`S1–S8`)** | A skill is a Markdown procedure with standard YAML frontmatter. `agentloom-skills` validates it and auto-generates graph nodes and IDE pointer files. |
| **Layer 0 (Working Session)** | Cross-machine, IDE-independent continuity: short `checkpoint` pointers (`resume`, `park`, concurrent `--lane`s) plus optional MySQL transcript archiving. |
| **Domain Pack** | A discipline bundle from `co-agenticOS` (`governance.md` + mapped skills) installed via `agentloom init --pack <name>`. |
| **Effect Gate** | A runtime guardrail allowing any number of read-only replicas while restricting outbound side effects (email, external writes) to one registered master. |
| **Managed Files** | Framework-generated files recorded with SHA-256 hashes in `.agentloom/instance.json` so `agentloom upgrade` updates them safely without overwriting your edits. |

---

## 4. Three First-Day Pitfalls to Avoid

1. **Do NOT run `pip install agentloom`.**
   The `agentloom` name on PyPI belongs to an unrelated third-party workflow project. Always install AgentLoom from its GitHub release archive (shown in [M1 Quickstart](01-quickstart.md)) until official PyPI distribution names are announced.
2. **Keep one virtual environment per instance — and keep `AGENTLOOM_*` out of global system variables.**
   Multiple AgentLoom instances coexist cleanly as separate folders on the same machine, as long as each has its own `.venv` and `.env`. Global environment variables (`AGENTLOOM_REPO_ROOT`, `AGENTLOOM_AGENT_ID`, `DATABASE_URL`) override every instance's `.env` and cause cross-instance mix-ups. See [START_HERE §6](../guides/START_HERE.md#6-running-more-than-one-instance-on-a-machine).
3. **Your instance's own content belongs to you.**
   Running `agentloom init`, `agentloom-skills`, or `agentloom-session` inside your repository keeps your domain knowledge graphs, custom skills, plans, and data under your control. See `LICENSE` and `CITATION.cff` in each repository for current framework licensing and citation terms.

---

## 5. Manual Modules Index

| Module | File | Status |
|---|---|---|
| **M0** | [Start Here & Role Navigator](README.md) | Live (Wave 1) |
| **M1** | [15-Minute Quickstart](01-quickstart.md) | Live (Wave 1) |
| **M2** | [Using the Local Workbench (`agentloom ui`)](02-workbench.md) | Live (Wave 1) |
| **M3** | Building & Governing Your Agent *(Graphs, Skills, Sharing, Upgrades)* | Planned (Wave 2) — see [Skill Sharing](../guides/skill-sharing.md) & [Packs](../guides/packs.md) |
| **M4** | Working Sessions & Four-Tier Retrieval | Planned (Wave 3) — see [Memory & Retrieval](../builder/architecture/memory-and-retrieval.md) |
| **M5** | Governance, Supervision & Domain Packs | Planned (Wave 2) — see [co-agenticOS Integration](../guides/co-agenticOS-integration-guide.md) |
| **M6** | Developer API & Production Operations | Planned (Wave 3) — see [Execution Boundaries](../builder/execution/README.md) |
| **M7** | [Evaluation, Citation, Troubleshooting & CLI Reference](07-reference-and-troubleshooting.md) | Live (Wave 1 core) |
