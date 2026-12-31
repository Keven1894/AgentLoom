# AgentLoom

**A framework for building governed AI agents.** Memory and retrieval at the core; governance that
runs as code: knowledge graphs grown through propose → review → accept, executable validators, a
checked skill contract, and execution boundaries that keep a running agent's effects in bounds.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17561540.svg)](https://doi.org/10.5281/zenodo.17561540)
![Code: MIT](https://img.shields.io/badge/Code-MIT-blue.svg)
![Docs: CC BY-NC 4.0](https://img.shields.io/badge/Docs-CC%20BY--NC%204.0-lightgrey.svg)

**Documentation:** https://keven1894.github.io/AgentLoom/ · [**User Manual**](docs/manual/README.md)

**Author:** Dr. Boyuan (Keven) Guan ([@Keven1894](https://github.com/Keven1894))  
**Version:** 3.13.0 (December 2026: a message between colleagues has two texts, the complete hand-off for the agent and a short email for the person; agentloom-runtime 0.14.0; packs from co-agenticOS 1.5.0). 3.12.0 (December 2026: AgentLoom for a whole team, with `agentloom-team-server`, registration by email, and two manual chapters; agentloom-runtime 0.13.0; packs from co-agenticOS 1.4.0). 3.11.1 (December 2026: three fixes to `agentloom exchange`, and new instances take their packs from co-agenticOS 1.3.0). 3.11.0 (December 2026: `agentloom exchange` sends a skill up to co-agenticOS and brings upstream changes in, with models of different vendors writing and reviewing and a person saying yes; `agentloom news`; packs carry knowledge and rules; agentloom-runtime 0.12.0). 3.10.0: agentloom-runtime 0.10.1, with read-only reports of Runtime readiness (`doctor`), workspace routing (`agentloom route status`) and session modes in the workbench, and governed revisions of existing knowledge-graph nodes that stay pending until a published release carries them). 3.9.1: a zero-dependency new-computer preflight, `scripts/check_setup.py`, written by `agentloom init`; needs agentloom-runtime 0.8.1, which serialises `kg/sync` per instance). 3.9.0: a team of instances: a partner instance publishes its knowledge to an owner's service with `agentloom kg sync` and searches the team's with `agentloom kg search`, holding one token and no database credential; `init --team-of`, `kg join`, and `doctor` checks; needs agentloom-runtime 0.8.0). 3.8.0: the bootstrap `agentloom init` writes now says who the agent is and that `resume` comes before the first reply, and a guide says which editors load it). 3.7.0: `agentloom cite` and a Cite section in the workbench give the exact citation of what an instance uses. 3.6.0: `init --pack` downloads and verifies the co-agenticOS release, no second clone. 3.5.3: the `runtime` extra installs agentloom-runtime 0.7.1. 3.5.2: `agentloom ui` works again on a fresh install, by capping opentelemetry-api below 1.46. 3.5.1: a fix for sharing skills between instances that name skills differently. 3.5.0 (skill sharing with receipts and a ledger, `agentloom-skills export` / `install`; December 2026). 3.4.0 (December 2026): operational panels in `agentloom ui`. 3.3.0 (December 2026): the local workbench, `agentloom ui`. 3.2.0 (December 2026): the first mile, `agentloom init`, `upgrade`, `doctor`, domain packs. 3.1.0 (November 2026): memory and retrieval, execution boundaries, skill contract.

**Project status:** Personal open-source research software. Patterns were generalized from production **research data lifecycle management** at an
academic library (10+ governed agents, 100+ TB under management; historical aerial
photos, GIS, time series, and real-time sensor data; FAIR publication, dashboards,
GIS cataloging, streaming, and MLOps across 14 active projects). Public repos are
framework-only — no EnviStor/Envita deployment code or production data.

![AgentLoom ecosystem](docs/assets/figures/g07-ecosystem.png)

---

## What AgentLoom gives you

| | What | Read |
|---|---|---|
| **Memory and retrieval** | Four memory tiers (working session, curated knowledge, operational state, provenance), a store catalog with a legal set per caller, and federated retrieval that names every store it could not reach. Every AgentLoom agent uses the same memory system. [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) ships all of it since v0.5.0: the working-session tier, knowledge sync, per-store search, the store catalog, and federated and deep retrieval. The reference deployment runs its retrieval on it | [memory-and-retrieval](docs/builder/architecture/memory-and-retrieval.md) |
| **A team** | Several people, each with their own agent, and one server between them: private until shared, messages, several computers, a web page for the phone. One command installs it on an empty Ubuntu machine | [working as a team](docs/manual/08-working-as-a-team.md) · [run a team server](docs/manual/09-run-a-team-server.md) |
| **Governed knowledge** | Three-track knowledge graphs (skills, knowledge, behaviors). Agents propose, people review and accept; Tier-A validators enforce the rules | [propose-review](docs/builder/protocols/propose-review-protocol.md) · [governance tiers](docs/builder/governance/governance-tiers.md) |
| **Skill contract** | A skill is a procedure with a checked contract (Agent Skills frontmatter, invariants S1–S8); `agentloom-skills` validates it and syncs graph nodes and host pointer files | [skill-contract](docs/builder/concepts/skill-contract.md) |
| **General skill set** | Skills every AgentLoom agent is trained in, so people without software training can build products with it: a software-engineering pack and model benchmarking | [`agents/skills/builder/`](agents/skills/builder/) |
| **Execution boundaries** | Effect gating, intent-scoped idempotency, memory-boundary enforcement and contract surfaces, each with its maturity stated | [execution](docs/builder/execution/README.md) |
| **Propagation** | How knowledge moves between agents (instance manifest, distribution ledger, single-skill quiz) and how instance code is promoted into the framework | [lifecycle](docs/builder/protocols/knowledge-propagation-lifecycle.md) · [promotion path](docs/builder/protocols/promotion-path.md) · [sharing a skill](docs/guides/skill-sharing.md) (`agentloom-skills export / install / receipt / ledger`) |

---

## What this repo contains

| Layer | Path | Role |
|-------|------|------|
| **Runnable framework (v3)** | `src/agentloom/` | KG governance, validators, the workbench (`agentloom ui`), propose-review (installable package) |
| **Governed data** | `agents/knowledge-graphs/`, `agents/skills/` | Knowledge graphs, skills, and behaviors the framework enforces |
| **Docs** | `docs/` | Guides, builder concepts, release notes |
| **Historical protocol** | `archive/protocol/` | Earlier v1/v2/v3 design docs and 9-phase manuals (reference only) |

**License split:** Python/scripts = [MIT](LICENSE). Markdown docs and KG content = [CC BY-NC 4.0](LICENSE-DOCS.md).

---

## Quickstart (5 minutes)

```bash
git clone https://github.com/Keven1894/AgentLoom.git
cd AgentLoom
python -m venv .venv

# Windows
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m agentloom.validators.run_all
.venv\Scripts\agentloom ui

# macOS/Linux
# source .venv/bin/activate && pip install -e .[dev]
# python -m agentloom.validators.run_all
# agentloom ui
```

`agentloom ui` opens the workbench at **http://127.0.0.1:8760**: Overview, Knowledge graph (graph and table),
Proposals, Timeline, Skills, Plans, Evaluations, Docs, Sessions and Transcripts. It is read-only and listens on this machine only
([guide](docs/guides/workbench.md)).

Or with Make (if installed):

```bash
make install && make validate-all && make ui
```

**Expected:** `PASS — all 8 Tier-A validator(s) succeeded.`, `All 7 target(s) passed schema validation.`
(six graphs plus the master graph), and `0 violation(s)` from the skill registry check.

---

## How to use this repo

Two consumption modes:

1. **As a scaffold (primary).** Clone it as the starting point for your own
   governed agent. The builder graphs ship populated (governance rules,
   validators, skills); the **domain graphs ship empty** — you fill them with
   your project's knowledge through the propose-review workflow below.
2. **As a tool.** `pip install -e .` gives you the governance CLI anywhere:
   `agentloom-validate` (Tier-A behavior validators), `agentloom-kg-validate`
   (KG schema + integrity), `agentloom-skills` (skill contract: validate and sync), and
   `agentloom-sync-clinerules` (deprecated wrapper; use `agentloom-hostrules`),
   and `agentloom` (instance commands: `init`, `adopt`, `upgrade`, `doctor`, `show`).

**New instance in one command:** `agentloom init --name "My Agent"` creates the graphs, the
general skill set, the bootstrap and its editor rule files, the manifest and (with
`agentloom[runtime]`) a local session store with a first checkpoint, then runs the validators.
Which editors load the bootstrap rule (Claude Code, Cursor, Antigravity, Codex, Copilot, Windsurf, Cline, Gemini CLI, and how to check it in a minute): [editor compatibility](docs/guides/editor-compatibility.md).
`--pack gis` also installs a field's domain pack: its governance and its skills, mapped to the skill
contract. The pack is downloaded and verified for you; no clone is needed ([packs](docs/guides/packs.md)).
`agentloom upgrade` keeps framework-managed files current without overwriting edited ones;
`agentloom doctor` checks the whole instance. See [Start here](docs/guides/START_HERE.md).

**Several instances on one machine:** each instance is a folder, so they coexist. Install from the release
archive, **not `pip install agentloom`** (that PyPI name is an unrelated project), give instances their own
virtual environment, run commands inside the instance's folder, and keep `AGENTLOOM_*` and `DATABASE_URL` out of
the system environment: the real environment overrides each instance's `.env`.
See [START_HERE, section 6](docs/guides/START_HERE.md#6-running-more-than-one-instance-on-a-machine).

**Instance manifest.** Run the tools inside your repository and they check *your*
graphs once it has a `.agentloom/instance.json`: `agentloom adopt --write` creates
one for an existing repository, recording graph file names that differ from the
canonical ones, graphs it does not have, its skills layout, its editor targets,
and the hashes of the framework-generated rule files. The tools find the manifest
by walking up from the current directory (`AGENTLOOM_REPO_ROOT` still wins);
`agentloom show` prints what they resolved. agentloom-runtime reads the same file.
Schema: [`src/agentloom/schemas/instance.schema.json`](src/agentloom/schemas/instance.schema.json);
this repository's own manifest is [`.agentloom/instance.json`](.agentloom/instance.json).
Without a manifest, an installed AgentLoom checks its own graphs and says so.
[Start here](docs/guides/START_HERE.md) walks through `agentloom init` and the next steps.

**A worked, forkable instance:** [agentloom-reference-instance](https://github.com/Keven1894/agentloom-reference-instance),
made by `agentloom init`. Its README takes you from `git clone` to the agent's first checkpoint in about
15 minutes, and CI runs that path on Linux, macOS and Windows. The
[UCGIS 2026 workshop repo](https://github.com/Keven1894/ucgis-agentloom-2026-workshop) is a frozen teaching
snapshot of an earlier release ([how it differs from this repo](docs/guides/workshop-snapshot.md)).

---

## Core workflow

1. **Agent proposes** a KG node → `python -m agentloom.kg.propose_node` (or your host agent via `.clinerules/`)
2. **Human reviews** in the workbench (`agentloom ui`, `:8760`) → Proposals
3. **Human accepts** → `python -m agentloom.kg.accept_proposal` (CLI only — governance gate)
4. **Validators enforce** → `make validate-all` (8 Tier-A rules + KG integrity)

Architecture details: [`docs/builder/architecture/agentloom-architecture.md`](docs/builder/architecture/agentloom-architecture.md)  
Propose-review protocol: [`docs/builder/protocols/propose-review-protocol.md`](docs/builder/protocols/propose-review-protocol.md)  
Memory and retrieval: [`docs/builder/architecture/memory-and-retrieval.md`](docs/builder/architecture/memory-and-retrieval.md)

---

## Builder knowledge graph

| Graph | Nodes | Purpose |
|-------|-------|---------|
| builder-knowledge | 21 | Architecture (memory and retrieval, host rule projection, service descriptor), execution boundaries, protocols, skill contract, validator guide |
| builder-skills | 10 | KG maintenance and validation, multi-platform emit, skill sharing, and the general skill set (software engineering, model benchmarking) |
| builder-behaviors | 7 | Tier-A governance rules, each with an executable validator |

Domain graphs ship as **empty roots**: you populate them for your project via propose-review.

---

## Host integration and roadmap

- **Host rule files** are generated from one canonical source by `agentloom-hostrules` in
  [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime): one manifest
  (`.agentloom/hostrules.json`), any number of editor targets, optional sections of a source, rebased
  links, and `check --diff` for CI ([host rule projection](docs/builder/architecture/host-rule-projection.md);
  which editor reads which file: [editor compatibility](docs/guides/editor-compatibility.md)).
  This repository's own `.clinerules/01-builder-agent-prompt.md` is one manifest row (the `PROMPT`
  section of the builder system prompt); `agentloom-sync-clinerules` is a deprecated wrapper, removed in
  the next minor release.
- **MCP server integration** (read-only knowledge-graph tools for coding hosts) is planned for **v4.0**.
- **Worked examples** (geospatial catalogs) land in [`examples/`](examples/README.md) in **v4.0**.
- **Adoption roadmap** (what a new user still does by hand): ~~`init`/`upgrade` scaffolding, a zero-config SQLite
  starter~~ (done: `agentloom init [--pack]`, `upgrade`, `doctor`; runtime local store),
  ~~retrieval extraction into the runtime, a service shell with authentication~~ (done: agentloom-runtime
  0.5.0 and 0.6.0), ~~one local workbench (`agentloom ui`) with operational panels~~ (done: 3.3.0 and 3.4.0),
  ~~a 15-minute reference instance~~ (done: [agentloom-reference-instance](https://github.com/Keven1894/agentloom-reference-instance)),
  and an evaluation toolkit. See the
  [EnviStor / Envita case study](docs/case-studies/envistor.md) for the limits each item closes.

---

## Ecosystem

Four roles across the AgentLoom family — split by *what they are* and by *agent lifecycle phase*:

| Repo | Role | Lifecycle phase | Current release |
|------|------|-----------------|-----------------|
| [**co-agenticOS**](https://github.com/Keven1894/co-agenticOS) | Governance **spec** — culture, five governance principles every field inherits, and per-field domain packs | sets the rules | [v1.5.0](https://github.com/Keven1894/co-agenticOS/releases/tag/v1.5.0) |
| **AgentLoom** (this repo) | Build **framework** — knowledge-graph governance, validators, propose-review-accept, the skill contract (`agentloom-skills`), a general skill set, and the specification of the execution mechanisms that enforce the principles | **authoring time** (build & govern the agent) | [v3.13.0](https://github.com/Keven1894/AgentLoom/releases/tag/v3.13.0) |
| [**AgentLoom Runtime**](https://github.com/Keven1894/agentloom-runtime) | Runtime **library** — four-tier memory including cross-machine working-session memory, federated and deep retrieval, file→DB sync, effect gating, and authenticated callers | **run time** (the deployed agent remembers, retrieves and acts within its boundaries) | [v0.14.0](https://github.com/Keven1894/agentloom-runtime/releases/tag/v0.14.0) |
| [**agentloom-reference-instance**](https://github.com/Keven1894/agentloom-reference-instance) | A minimal, working **instance** made by `agentloom init`, with a 15-minute quick start that CI runs on three operating systems | start here: from clone to the first checkpoint | — |
| [**ucgis-agentloom-2026-workshop**](https://github.com/Keven1894/ucgis-agentloom-2026-workshop) | A frozen teaching **instance** — a worked, forkable example from the UCGIS 2026 workshop | a snapshot of an earlier release | — |

> co-agenticOS sets the rules → AgentLoom is the framework you build and govern
> an agent with (authoring time) → AgentLoom Runtime is the library the deployed
> agent uses to remember, retrieve and act within its boundaries (run time) →
> `agentloom-reference-instance` (and the UCGIS workshop snapshot) put all of them to work.

Historical protocol manuals (v1–v3 design docs) live in
[`archive/protocol/`](archive/protocol/). New readers start at
[`docs/guides/START_HERE.md`](docs/guides/START_HERE.md).

---

## Dual-helix architecture (why)

![Dual-helix simplified](docs/assets/figures/g02-dual-helix.png)

AgentLoom pairs two complementary loops:

- **Learning helix:** Context → Documentation → Indexing → RAG → Fine-Tuning
- **Governance helix:** Rules → Coordination → Memory boundaries → Verification → Adaptation

The v3 executable stack implements the **governance helix** as enforceable Tier-A validators and a
human-in-the-loop propose-review protocol — not just prompt text.

Full narrative: [dual-helix-clarification.md](docs/dual-helix-clarification.md) ·
[Diagram spec](research/figures/dual-helix-diagram-spec.md) ·
[Memory hierarchy analogy](research/figures/memory-hierarchy-analogy-diagram.md) ·
[co-agenticOS](https://github.com/Keven1894/co-agenticOS) (governance spec)

---

## Citation

To cite exactly the versions you run, including the runtime and the packs, with their own DOIs:

```bash
agentloom cite                    # BibTeX
agentloom cite --format apa       # references
agentloom cite --format methods   # one sentence for a Methods section
```

The workbench's Overview has the same text behind **Copy** buttons. To cite the framework alone:

```bibtex
@software{guan2026agentloom,
  author = {Guan, Boyuan (Keven)},
  title = {AgentLoom: Executable Governance Framework for Builder Agents},
  year = {2026},
  version = {3.13.0},
  url = {https://github.com/Keven1894/AgentLoom},
  doi = {10.5281/zenodo.17561540}
}
```

See also [`CITATION.cff`](CITATION.cff).

---

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Framework changes should pass `make validate-all` before PR.  
Contributors are listed in [`CONTRIBUTORS.md`](CONTRIBUTORS.md). Use [GitHub Issues](https://github.com/Keven1894/AgentLoom/issues/new/choose) for bugs and feature requests.
