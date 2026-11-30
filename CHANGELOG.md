# Changelog

All notable changes to the AgentLoom **executable framework** (code under
`src/agentloom/`). Documentation and research artifacts may evolve on separate
cadences.

## Why v3.0.0 after v1.10?

Version **1.x** on `main` was the **research + protocol** era: dual-helix
architecture docs, 9-phase manuals, and a flat `scripts/` + `server/` layout.

Version **3.0.0** is a **major packaging and scope reset**, not a linear v2:

- **Executable framework only** — KG governance, Tier-A validators,
  propose→review→accept, dashboard (authoring time).
- **`src/agentloom/` installable package** with `pyproject.toml` and CLI entry
  points (`agentloom-validate`, `agentloom-kg-validate`, `agentloom-sync-clinerules`).
- **Historical protocol** moved to `archive/protocol/` (reference, not the product).
- **Runtime memory/retrieval** lives in the sibling repo
  [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) (run time).
- **MCP server integration** deferred to v4 (preview in the
  [workshop repo](https://github.com/Keven1894/ucgis-agentloom-2026-workshop)).

There is no v2.0.0 tag on this repository; v3 reflects the public four-quadrant
ecosystem split (co-agenticOS → AgentLoom → agentloom-runtime → workshop).

---

## 3.1.0 — 2026-11-30

The framework review of November 2026: memory and retrieval as the core, the
execution mechanisms that enforce co-agenticOS's governance principles, and the
skill contract as code.

### Added
- **`agentloom-skills`** (`src/agentloom/skills/`): the skill contract as code.
  A skill is a procedure (one Markdown file with Agent Skills frontmatter); code is
  an optional capability. Invariants S1–S8, one-way sync from skill files to graph
  nodes and host pointer files (`sync --check` fails on drift), configuration in
  `.agentloom/skills.json`. `make skills-validate` is part of `validate-all`.
- **General skill set** in the builder role: software-engineering pack
  (`code-quality-check`, `git-workflow`) and `benchmark-llm-providers`.
- **Execution boundaries** (`docs/builder/execution/`): effect gating,
  intent-scoped idempotency, memory boundary enforcement, published contract
  surfaces, each with its maturity stated.
- **Architecture**: memory and retrieval (the four tiers, store catalog,
  federated retrieval, and what agentloom-runtime ships today), host rule
  projection, agent service descriptor (MCP and GAS bindings); research note on
  the role maturity ladder.
- **Protocols**: knowledge propagation lifecycle (instance manifest, distribution
  ledger, single-skill quiz) and the promotion path with its cross-repository gate.
- Eleven knowledge-graph proposals for the new documents (awaiting review).

### Changed
- A skill is a procedure; executable code is a capability (architecture page;
  the behavior `every-skill-must-have-script` now reads "must have a procedure
  file"; id unchanged). The six builder skills gained frontmatter.
- Case-study contributions must show evidence of real use and apply the
  framework's Stage 0–4; co-authorship is offered after review, not automatically.
- Repository allocation between co-agenticOS (principles, domain packs) and
  AgentLoom / agentloom-runtime (enforcement mechanisms) updated.
- New dependency: `pyyaml`.

### Fixed
- The seven builder behavior files referenced by the behaviors graph were missing;
  restored.
- Institution names, internal hosts, people's institutional addresses, an agent
  mailbox address and private-repository links removed from public text.

---

## 3.0.0 — 2026-06-11

### Added

- Installable Python package under `src/agentloom/` (`pip install -e .[dev]`).
- Makefile targets: `validate-all`, `kg-validate`, `sync-clinerules`, `dashboard`.
- Pytest wrappers for the governance gate (`tests/test_validators.py`).
- GitHub Actions CI: `make validate-all` + pytest on push/PR.
- GitHub Release `v3.0.0` + Zenodo archive
  [10.5281/zenodo.20650518](https://doi.org/10.5281/zenodo.20650518) (concept DOI
  [10.5281/zenodo.17561540](https://doi.org/10.5281/zenodo.17561540) for latest).
- `SECURITY.md` vulnerability reporting policy.
- Four-quadrant ecosystem positioning in README (co-agenticOS, AgentLoom,
  agentloom-runtime, workshop).

### Changed

- **Breaking:** framework code moved from flat `scripts/` + `server/` to
  `src/agentloom/{kg,validators,agent,dashboard,viz}`.
- **Breaking:** invoke tools via `python -m agentloom.*` or installed CLI scripts,
  not `python scripts/kg/...`.
- KG JSON schema validator paths updated for the new package layout.
- `.clinerules/` regenerated from builder KG canonical prompt.

### Removed / archived

- Research layer removed from the flagship tree (use `archive/protocol/` for
  historical v1/v3 design docs).
- Workshop-only and MCP scripts excluded from this repo (v4 boundary).

### Migration (v1.10 flat layout → v3)

```bash
pip install -e .[dev]
make validate-all          # expect PASS on all Tier-A validators + KG schemas
python -m agentloom.sync_clinerules --check
```

Old paths such as `scripts/kg/validate_all.py` → `python -m agentloom.kg.validate_all`.

---

## 1.10 and earlier

See git history on `main` before the v3 merge (`release v1.10` and prior tags).
Those releases documented the dual-helix research framework and protocol manuals;
they remain available via tags and `archive/protocol/`.
