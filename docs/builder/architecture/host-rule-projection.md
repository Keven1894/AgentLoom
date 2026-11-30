# Host Rule Projection

**Node ID**: `knowledge:builder:host-rule-projection`
**Type**: architecture
**Category**: builder-meta
**Created**: 2026-11-30

---

## Rule

No part of an agent may depend on a particular coding host. The canonical text of every rule,
skill and bootstrap lives in a **host-neutral location**. Everything a host loads automatically
(`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/*`, `.clinerules/*`, `.claude/`, `.agent/`) is a
**generated projection** of that text: it helps when the host is present and is not needed when it
is absent.

## The pattern: generated projection with drift check

One canonical source → optionally narrowed to a section → rendered into each target with a
"generated, do not edit" header and the **hash of the source** → a `check` command exits non-zero
when any target differs from what the source would produce.

| Property | Why |
|---|---|
| One canonical source | Edits happen in one place; hosts never disagree |
| Header with source hash | A reader of the copy knows where to edit, and a tool can prove the copy is current |
| `check` fails on drift | A hand edit to a copy is caught by a commit hook or CI instead of silently diverging |
| A manifest of targets | Adding a host is one manifest row, not new code |

The same pattern serves four jobs in the reference deployment: the skill index, skill export, host
rules, and the bootstrap. Host rule projection is one application of it.

## One mechanism, not two

AgentLoom had two overlapping implementations:

| | `agentloom-hostrules` (runtime) | `sync_clinerules.py` (this repository) |
|---|---|---|
| Targets | Any number, from a manifest | One |
| Section extraction | No | Yes |
| Diff output | No | Yes |
| Registered as a validator | No | Yes |
| Links | Copied verbatim (relative links break when the copy lives in another directory) | — |

**Decision**: `agentloom-hostrules` in the runtime is the **canonical** mechanism. It gains section
extraction, diff output and validator registration; `sync_clinerules.py` becomes a manifest row and is
then retired. Sources use **repository-absolute links**, or the projector rebases relative links, so a
projected `AGENTS.md` never points outside the repository.

A manifest in the format the runtime projector reads today:

```json
{
  "source": "agents/AGENT_BOOTSTRAP.md",
  "targets": [
    { "path": "AGENTS.md" },
    { "path": ".cursor/rules/agentloom-session-bootstrap.mdc",
      "front_matter": { "alwaysApply": true } },
    { "path": ".clinerules/agentloom-session-bootstrap.md" }
  ]
}
```

A per-target `section` key (project only one section of the source) is part of the planned extension.

## Invariants

1. No IDE-specific code in the projector; a host is a manifest row.
2. Every target carries the generated header and the source hash.
3. `check` runs in the commit hook and in CI, and fails on drift.
4. Projected links resolve from the target's own directory.

## Binding and maturity

- **Independence: B2.** Two implementations exist (the runtime projector, and this repository's
  one-target projector); the reference deployment uses the runtime projector for its bootstrap.
- **Known gaps**: link rebasing is not implemented; in the reference deployment none of the four
  projection checks is wired into the commit hook yet.
- **Status line**: *two implementations by one team; being merged into one.*
