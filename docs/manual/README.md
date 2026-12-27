# AgentLoom User Manual

Welcome to the **AgentLoom User Manual** — the single entry point for using, building, governing, extending, and operating AI agents built with the AgentLoom family. The modules (**M0–M9**) are listed below.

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
| [**co-agenticOS**](https://github.com/Keven1894/co-agenticOS) | Governance principles and per-field domain packs (`general`, `gis`, `digital-libraries`, `scientific-visualization`) | `v1.3.0` |
| [**AgentLoom**](https://github.com/Keven1894/AgentLoom) | Authoring-time framework: `agentloom init / upgrade / doctor / cite / ui / news / exchange`, KG governance, validators, `agentloom-skills` | `v3.12.0` |
| [**agentloom-runtime**](https://github.com/Keven1894/agentloom-runtime) | Run-time library: Layer 0 sessions (SQLite / MySQL / Session Service), KG & Tier 2/3 sync, federated & deep retrieval, `EffectGate`, `agentloom-server`, the model workflow engine, `agentloom-team`, `agentloom-team-server` | `v0.13.0` |
| [**agentloom-reference-instance**](https://github.com/Keven1894/agentloom-reference-instance) | Minimal working instance built with `agentloom init` — clone to first checkpoint in ~15 minutes | `main` (CI on 3 OSes) |

### What you can do with it

| | |
|---|---|
| **Remember** | A new session starts where the last one stopped: next action, open plan, decisions ([M4](04-memory-and-retrieval.md)) |
| **Know** | What an agent learns is proposed, reviewed by a person, kept in Git and found again later ([M3](03-building-and-governing.md)) |
| **Work on several computers** | Stop on one, carry on with another, in any editor ([M8](08-working-as-a-team.md)) |
| **Keep private, and share** | Everything is private until its owner shares it with a person, a group or everyone ([M8](08-working-as-a-team.md#share-and-take-back)) |
| **Send messages** | Between the agents of a team; an open question stays listed until it is answered ([M8](08-working-as-a-team.md#3-every-day)) |
| **Pass on skills** | A checked procedure moves from one agent to another, or to and from the public packs ([skill sharing](../guides/skill-sharing.md), [exchange](../guides/skill-exchange.md)) |
| **Run it for a team** | One command puts a server on an empty Ubuntu machine, with backups and a web page for the phone ([M9](09-run-a-team-server.md)) |

Memory, knowledge and skills work on one computer with nothing else installed. The rest needs a team server.

---

## 2. Role Navigator — Start Where You Are

You do **not** need to read this manual cover to cover. Pick your role below and follow its reading path:

![AgentLoom User Manual role navigator reading paths](assets/diagrams/m0-role-navigator.png)

| Role | Typical User | Your Goal | Reading Path |
|---|---|---|---|
| **End User / Domain Practitioner** | Researcher, analyst, student, data curator | Get running in 15 min, work with a paired coding agent, inspect work in a browser without writing Python | [M1 Quickstart](01-quickstart.md) → [M2 Local Workbench](02-workbench.md) → [M4 Sessions (§1)](04-memory-and-retrieval.md#1-daily-layer-0-workflows-cross-machine-cross-ide-continuity) → [M7 Troubleshooting](07-reference-and-troubleshooting.md#3-troubleshooting--self-diagnosis) |
| **PI / Team Lead / Reviewer** | Faculty PI, project manager, QA lead *(browser-only, no IDE)* | Review KG proposals, act as named acceptor for shared skills, check team operations and citations | [M2 Local Workbench](02-workbench.md) → [M5 Governance & PI Playbook](05-governance-and-packs.md) → [M7 Citation Guide](07-reference-and-troubleshooting.md#2-citing-agentloom-in-publications) |
| **Agent Builder / Knowledge Steward** | Lab member building & maintaining an instance | Initialize an instance with `--pack`, maintain graphs & skills, share skills, run `upgrade` / `doctor` | [M1 Quickstart](01-quickstart.md) → [M2 Local Workbench](02-workbench.md) → [M3 Building & Governing](03-building-and-governing.md) → [M5 Domain Packs](05-governance-and-packs.md#3-using-domain-packs---pack) |
| **Software & Runtime Developer** | Python developer extending tools or integrating `agentloom-runtime` | Call runtime APIs (federated/deep retrieval, `EffectGate`, `service`), add MCP tools or custom validators | [M1 Quickstart](01-quickstart.md) → [M4 Memory & Retrieval](04-memory-and-retrieval.md) → [M6 Developer Handbook (Part A)](06-developer-and-ops.md#part-a--developer-handbook) → [M7 CLI Reference](07-reference-and-troubleshooting.md#4-cli--configuration-quick-reference) |
| **Team Member** | Colleague in a company, lab or group with a team server | Join, work on several computers, share, send messages, use the phone page | [M8 Working as a Team](08-working-as-a-team.md) → [M3 Building & Governing](03-building-and-governing.md) |
| **Team Administrator** | Whoever sets AgentLoom up for a company, lab or group | Put a server on an empty machine, add people, keep backups | [M9 Run a Team Server](09-run-a-team-server.md) → [M8 Working as a Team](08-working-as-a-team.md) |
| **Deployment / DevOps / Security Engineer** | Systems admin, IT or cloud engineer | Migrate SQLite → MySQL, host Session Service, manage tokens, roll out `observe → enforce`, harden public endpoints | [M4 Storage Backends (§2)](04-memory-and-retrieval.md#2-choosing-your-layer-0-storage-backend) → [M6 Operations (Part B)](06-developer-and-ops.md#part-b--deployment--security-operations) → [M7 Troubleshooting](07-reference-and-troubleshooting.md#3-troubleshooting--self-diagnosis) |
| **Domain Pack Author** | Discipline expert packaging field rules & skills | Author a new pack in `co-agenticOS` with governance placements, skills, and rubrics | [M3 Skill Contract (§3)](03-building-and-governing.md#3-authoring-skills-under-the-skill-contract) → [M5 Authoring a Domain Pack (§4)](05-governance-and-packs.md#4-authoring-a-new-domain-pack-in-co-agenticos) |
| **Evaluator / Academic Researcher** | Peer reviewer, benchmark reproducer, paper author | Inspect evidence levels, reproduce claims, cite exact Zenodo DOIs | [M7 Citation & Evidence](07-reference-and-troubleshooting.md) → [M5 Governance](05-governance-and-packs.md) → [EnviStor Case Study](../case-studies/envistor.md) |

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

| Module | File | Covers |
|---|---|---|
| **M0** | [Start Here & Role Navigator](README.md) | Ecosystem map, 7-role reading guide, glossary, first-day pitfalls |
| **M1** | [15-Minute Quickstart](01-quickstart.md) | Reference instance clone, `agentloom init --pack`, first IDE session |
| **M2** | [Using the Local Workbench (`agentloom ui`)](02-workbench.md) | Browser-only workflow (Modes A/B/C), PI/reviewer guide |
| **M3** | [Building & Governing Your Agent](03-building-and-governing.md) | Instance manifest, 3-Track KG propose–review, skills contract, C1 sharing, `upgrade` |
| **M4** | [Working Sessions & Four-Tier Retrieval](04-memory-and-retrieval.md) | Layer 0 multi-machine lanes, SQLite/MySQL/Session Service, KG/Tier 2–3 sync, federated & deep retrieval |
| **M5** | [Governance, Supervision & Domain Packs](05-governance-and-packs.md) | 5 principles, PI playbook, using & authoring `co-agenticOS` packs, external service descriptors |
| **M6** | [Developer API & Production Operations](06-developer-and-ops.md) | `agentloom_runtime` APIs, `agentloom-server`, `EffectGate`, MySQL migration, security hardening |
| **M7** | [Evaluation, Citation, Troubleshooting & CLI Reference](07-reference-and-troubleshooting.md) | Evidence labels, `agentloom cite`, `doctor` troubleshooting matrix, full CLI quick reference |
| **M8** | [Working as a Team](08-working-as-a-team.md) | What a team gets, joining, sharing, messages, a second computer, the phone page, who can read what |
| **M9** | [Run a Team Server](09-run-a-team-server.md) | From an empty Ubuntu machine to a working team: install, people, backups, upgrades |
