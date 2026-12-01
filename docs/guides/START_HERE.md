# Start Here

**AgentLoom** is a framework for building governed AI agents. It covers:
- memory and retrieval;
- knowledge graphs grown through propose → review → accept;
- executable validators;
- a checked skill contract;
- execution boundaries that keep a running agent's effects in bounds.

It is one of three repositories released together in November 2026:

| Repository | What it is | Release |
|---|---|---|
| [co-agenticOS](https://github.com/Keven1894/co-agenticOS) | Governance principles and per-field domain packs | 1.1.0 |
| **AgentLoom** (this one) | The framework you build and govern an agent with | 3.1.0 |
| [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) | The library a running agent uses: working-session memory, knowledge sync, host rules, effect gating | 0.2.0 |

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
python -m uvicorn agentloom.dashboard.app:app --port 8000 --host 127.0.0.1
```

**Expected:**
- `All 7 target(s) passed schema validation.` (six graphs plus the master graph);
- `PASS — all 8 Tier-A validator(s) succeeded.`;
- `0 violation(s)` from the skill check.

Then open http://127.0.0.1:8000 for the Proposals, Graph and Timeline views.

Requires Python 3.11 or newer.

## 2. Use it for your own agent (today: by hand)

A one-command `agentloom init` is on the [roadmap](../../README.md#host-integration-and-roadmap). Until it ships, an instance is set up like this:

1. **Knowledge graphs.**
   - Copy `agents/knowledge-graphs/` from this repository: the builder graphs come populated, the domain graphs root-only.
   - Grow them through the [propose → review → accept protocol](../builder/protocols/propose-review-protocol.md); never edit a graph by hand.
2. **Point the tools at your repository.**
   - Set `AGENTLOOM_REPO_ROOT` to your repository's root.
   - Without it, an installed AgentLoom finds its root from its own install location, so it checks *its own* graphs, not yours.
3. **Skills.**
   - Write skills as Markdown with Agent Skills frontmatter.
   - Check them with `agentloom-skills validate` and `agentloom-skills sync`.
   - Configure through `.agentloom/skills.json`; see the [skill contract](../builder/concepts/skill-contract.md).
4. **Editor rule files.**
   - Install [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime).
   - Describe one source file and its targets in `.agentloom/hostrules.json`, then run `agentloom-hostrules sync`; use `agentloom-hostrules check` in CI.
   - See [host rule projection](../builder/architecture/host-rule-projection.md).
5. **Working-session memory (optional).**
   - Follow the runtime README's "Layer 0 in five steps".
   - It needs a MySQL 8 database or the URL and token of a shared session service.
   - A zero-config local option is planned.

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

## Repository map

| Path | Contents |
|---|---|
| `src/agentloom/` | The installable package: KG validators, Tier-A behavior validators, the skill contract, the review dashboard, propose/accept tools |
| `agents/` | The governed data: knowledge graphs, skills, behaviors |
| `docs/builder/` | Architecture, concepts, execution boundaries, governance tiers, protocols |
| `docs/case-studies/` | Case studies |
| `docs/guides/` | This guide and the other user guides |
| `research/` | Research notes and figure specifications |
| `archive/protocol/` | **Historical** v1–v3 design documents and the earlier 9-phase manuals, kept for reference only |

## Version and citation

This guide describes **v3.1.0** (November 2026).
- Version DOI: [10.5281/zenodo.24698059](https://doi.org/10.5281/zenodo.24698059)
- Concept DOI (always the latest version): [10.5281/zenodo.17561540](https://doi.org/10.5281/zenodo.17561540)
- See also [`CITATION.cff`](../../CITATION.cff).
