# Start Here

> **Looking for the full User Manual?** Start with the role-routed [**AgentLoom User Manual**](../manual/README.md) (Quickstart, Local Workbench, Troubleshooting, Citation & CLI Reference). This page remains as a concise orientation card.

**AgentLoom** is a framework for building governed AI agents. It covers:
- memory and retrieval;
- knowledge graphs grown through propose → review → accept;
- executable validators;
- a checked skill contract;
- execution boundaries that keep a running agent's effects in bounds.

It is one of three repositories released together in November 2026:

| Repository | What it is | Release |
|---|---|---|
| [co-agenticOS](https://github.com/Keven1894/co-agenticOS) | Governance principles and per-field domain packs | 1.3.0 |
| **AgentLoom** (this one) | The framework you build and govern an agent with | 3.12.0 |
| [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) | The library a running agent uses: working-session memory, knowledge sync, host rules, effect gating | 0.12.0 |

Pick the path that matches what you want.

---

## 1. Try it (5 minutes)

```bash
git clone https://github.com/Keven1894/AgentLoom.git
cd AgentLoom
python -m venv .venv
# Windows: .venv\Scripts\pip install -e .[dev]     macOS/Linux: source .venv/bin/activate && pip install -e .[dev]
python -m agentloom.kg.validate_all
python -m agentloom.validators.run_all
python -m agentloom.skills validate
agentloom ui
```

**Expected:**
- `All 7 target(s) passed schema validation.` (six graphs plus the master graph);
- `PASS — all 8 Tier-A validator(s) succeeded.`;
- `0 violation(s)` from the skill check.

`agentloom ui` opens the workbench at http://127.0.0.1:8760: the instance overview, the knowledge graph
(graph and table), proposals, the timeline, skills with their contract problems, plans, evaluations,
docs and (with agentloom-runtime) sessions and archived conversations. It is read-only and listens on
this machine only. See [the workbench guide](workbench.md).

Requires Python 3.11 or newer.

## 2. Use it for your own agent

```bash
pip install "agentloom[runtime] @ git+https://github.com/Keven1894/AgentLoom"
mkdir my-agent && cd my-agent && git init
agentloom init --name "My Agent" --domain hydrology
```

`init` creates, and then checks with every validator:

- the knowledge graphs (builder and domain; skills, knowledge, behaviors; root nodes only);
- the general skill set (`agents/skills/builder/`);
- the bootstrap source `agents/AGENT_BOOTSTRAP.md`, and its generated rule file for each editor
  (`--hosts`; default `AGENTS.md`, `CLAUDE.md` and Cursor; [which editors load which file](editor-compatibility.md));
- `.env.example` and the instance manifest `.agentloom/instance.json`;
- with agentloom-runtime: a local session store (`.agentloom/local.db`, no server) and a first
  checkpoint, so `agentloom-session resume` works immediately.

Then:

- **Grow the graphs** through the [propose → review → accept protocol](../builder/protocols/propose-review-protocol.md);
  never edit a graph by hand. A new skill is a Markdown file with Agent Skills frontmatter
  ([skill contract](../builder/concepts/skill-contract.md)); `agentloom-skills sync` adds it to the graph.
- **Keep the framework current** with `agentloom upgrade`. Files the framework generated are
  replaced only while you have not edited them. An edited file is kept, and when the framework's
  version of it changes too, the new version is written beside it as `<file>.agentloom-new`.
  After you merge it, `agentloom resolve <file>` records that, so `doctor` and `upgrade` stop reporting it.
  `agentloom upgrade --check` is the CI drift check.
- **Check everything** with `agentloom doctor`. Before enabling session archives or catalog publishing,
  follow the [Runtime readiness and rehearsal guide](runtime-readiness.md).
- **Share a skill with another agent** as a recorded package: `agentloom-skills export` on one side,
  `install --accepted-by "<person>"`, a short quiz and a `receipt` on the other, and a ledger row back
  home ([guide](skill-sharing.md)).
- **Share session memory across machines** by moving to MySQL or a team session service:
  `agentloom-session migrate-store --to mysql://...` (see the runtime README, "Layer 0 in five steps").

**Start from a field's governance:** `agentloom init --pack gis --pack general` installs those
[co-agenticOS](https://github.com/Keven1894/co-agenticOS) domain packs. AgentLoom downloads the release it
shipped with, verifies it and caches it; no clone is needed (`--co-agenticos PATH` uses a checkout instead;
details in [packs](packs.md)):

- the pack's governance and evaluation rubrics go into `docs/governance/<pack>/`;
- its skills go into `agents/skills/domain/`, mapped to the skill contract (status `seed` becomes
  `draft`; the pack's evidence labels are kept).

They are framework-managed, so `agentloom upgrade --co-agenticos-version vX.Y.Z` follows a new pack release
the same way, without overwriting what you edited.

An existing repository is described with `agentloom adopt --write` instead of `init`: it records
the repository as it is, including graph files with other names, and changes nothing else.

## 3. Understand the design

- [AgentLoom architecture](../builder/architecture/agentloom-architecture.md): the components and how they fit.
- [Memory and retrieval](../builder/architecture/memory-and-retrieval.md): the four memory tiers and federated retrieval, including what the runtime ships today.
- [Execution boundaries](../builder/execution/README.md): effect gating, idempotency, memory boundaries and contract surfaces, each with its maturity.
- [Dual-helix clarification](../dual-helix-clarification.md): how the engineering and governance strands interlock.
- [co-agenticOS governance principles](https://github.com/Keven1894/co-agenticOS/tree/main/core/governance): the rules the execution mechanisms enforce.
- [Knowledge propagation lifecycle](../builder/protocols/knowledge-propagation-lifecycle.md) and [promotion path](../builder/protocols/promotion-path.md): how knowledge and code move between agents and into the framework.

## 4. See it in use

- [EnviStor / Envita case study](../case-studies/envistor.md): the reference deployment, reporting what it runs, the evidence level of each claim, and its limits.
- [Dataverse DIVA case study](../case-studies/dataverse-diva.md): an earlier case, written before the evidence rules.
- [UCGIS 2026 workshop repository](https://github.com/Keven1894/ucgis-agentloom-2026-workshop): a frozen teaching snapshot built on the June 2026 releases ([how it differs](workshop-snapshot.md)).

## 5. Contribute

- [CONTRIBUTING.md](../../CONTRIBUTING.md): contribution paths and requirements. A case study must show evidence of real use that a reviewer can open.
- [Case studies guide](../case-studies/README.md): the template and review criteria.
- Questions and bugs go to [GitHub Issues](https://github.com/Keven1894/AgentLoom/issues).

---

## 6. Running more than one instance on a machine

Several instances (a project agent, a personal agent, a test instance) coexist on one computer without
trouble, because an instance is a **folder**: its manifest, `.env`, session store (`.agentloom/local.db`) and
editor rule files all live inside it. These are the places where they can collide, and how to avoid it.

1. **Install from the release archive, never `pip install agentloom`.** The name `agentloom` on PyPI belongs to an
   unrelated project, so that command installs the wrong software. Use the release archive:

   ```bash
   python -m venv .venv
   .venv/bin/python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/vX.Y.Z.tar.gz"
   ```

   (On Windows: `.venv\Scripts\python`.) The reference instance's `requirements.txt` has the current line.
2. **One virtual environment per instance, or per set of instances that should share a version.** A Python
   environment holds one version of AgentLoom. Instances that use the same environment move together when you
   upgrade it. Do not point a personal agent at an environment built with `pip install -e <checkout>` of a
   development checkout: it follows that checkout, and breaks (`No module named 'agentloom'`) if the checkout is
   moved or deleted.
3. **Run commands from inside the instance's folder.** The tools find the instance by walking up from the current
   folder to the first `.agentloom/instance.json`. In a folder with none above it, `agentloom` falls back to the
   graphs of AgentLoom's own checkout and prints a note saying so; run `agentloom init` or `adopt` there, or set
   `AGENTLOOM_REPO_ROOT`. A scratch folder *inside* another instance's repository resolves to that instance.
4. **The real environment beats `.env`.** `.env` only fills what is not already set, so a variable set in your shell
   or in the system settings overrides it for every instance. Keep these **out** of the system and shell
   environment unless you mean them for every instance:
   - `AGENTLOOM_AGENT_ID`: every instance would become the same agent;
   - `AGENTLOOM_REPO_ROOT`: every command would check that one folder;
   - `DATABASE_URL`, `AGENTLOOM_DB_*`, `AGENTLOOM_DB_PATH`: every instance would write to the same database;
   - `AGENTLOOM_CO_AGENTICOS`: every instance would read packs from that one checkout.

   `agentloom-session whoami` shows which identity a folder resolves to.
5. **Workbench port.** `agentloom ui` listens on port 8760. Two workbenches at once need different ports:
   `agentloom ui --port 8761`.
6. **A fresh clone has no session store.** `.agentloom/local.db` is git-ignored, so create it once with
   `agentloom-session init` (after copying `.env.example` to `.env`).
7. **Shared on purpose.** The downloaded co-agenticOS pack cache (`%LOCALAPPDATA%\agentloom\cache` on Windows,
   `~/.cache/agentloom` elsewhere) is shared by all instances; it is hash-checked on every use, so sharing is safe.
   Session memory is *not* shared unless you point instances at the same database.

## Repository map

| Path | Contents |
|---|---|
| `src/agentloom/` | The installable package: KG validators, Tier-A behavior validators, the skill contract, the workbench (`agentloom ui`), propose/accept tools |
| `agents/` | The governed data: knowledge graphs, skills, behaviors |
| `docs/builder/` | Architecture, concepts, execution boundaries, governance tiers, protocols |
| `docs/case-studies/` | Case studies |
| `docs/guides/` | This guide and the other user guides |
| `research/` | Research notes and figure specifications |
| `archive/protocol/` | **Historical** v1–v3 design documents and the earlier 9-phase manuals, kept for reference only |

## Version and citation

This guide describes **v3.12.0** (December 2026).
- Version DOI: minted by Zenodo at release; until then cite the concept DOI below. (v3.11.1: [10.5281/zenodo.25677801](https://doi.org/10.5281/zenodo.25677801); v3.11.0: [10.5281/zenodo.25651766](https://doi.org/10.5281/zenodo.25651766); v3.10.0: [10.5281/zenodo.25464863](https://doi.org/10.5281/zenodo.25464863); v3.9.1: [10.5281/zenodo.25116604](https://doi.org/10.5281/zenodo.25116604); v3.9.0: [10.5281/zenodo.24920775](https://doi.org/10.5281/zenodo.24920775); v3.8.0: [10.5281/zenodo.24888858](https://doi.org/10.5281/zenodo.24888858); v3.7.0: [10.5281/zenodo.24853417](https://doi.org/10.5281/zenodo.24853417); v3.6.0: [10.5281/zenodo.24848494](https://doi.org/10.5281/zenodo.24848494); v3.5.3: [10.5281/zenodo.24847422](https://doi.org/10.5281/zenodo.24847422); v3.5.2: [10.5281/zenodo.24843716](https://doi.org/10.5281/zenodo.24843716); v3.5.1: [10.5281/zenodo.24817611](https://doi.org/10.5281/zenodo.24817611); v3.5.0: [10.5281/zenodo.24815410](https://doi.org/10.5281/zenodo.24815410); v3.4.0: [10.5281/zenodo.24798221](https://doi.org/10.5281/zenodo.24798221); v3.3.0: [10.5281/zenodo.24743155](https://doi.org/10.5281/zenodo.24743155); v3.2.0: [10.5281/zenodo.24733478](https://doi.org/10.5281/zenodo.24733478))
- Concept DOI (always the latest version): [10.5281/zenodo.17561540](https://doi.org/10.5281/zenodo.17561540)
- To cite exactly what you run (framework, runtime and packs, each with its own DOI): `agentloom cite`, or the **Cite** section of the workbench's Overview.
- See also [`CITATION.cff`](../../CITATION.cff).
