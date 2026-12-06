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

Which editor reads which of these files, and how to check that yours does: [editor compatibility](../../guides/editor-compatibility.md).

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

AgentLoom had two overlapping implementations (state before 2026-12):

| | `agentloom-hostrules` (runtime) | `sync_clinerules.py` (this repository) |
|---|---|---|
| Targets | Any number, from a manifest | One |
| Section extraction | No | Yes |
| Diff output | No | Yes |
| Registered as a validator | No | Yes |
| Links | Copied verbatim (relative links break when the copy lives in another directory) | — |

**Done (2026-12):** `agentloom-hostrules` now has per-target `source`, `section` (with a
`section-sha1` stamp equal to `prompt_version`) and `heading`, `check --diff`, and rebased relative
links; the Tier-A validator `clinerules_must_match_system_prompt_kg_node` checks every target through
it. This repository's Cline prompt is a row in `.agentloom/hostrules.json`, and
`agentloom-sync-clinerules` is a deprecated wrapper, removed in the next minor release.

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

A target may also take its own `source`, a `section` (the text between `<!-- BEGIN-NAME -->` and
`<!-- END-NAME -->`) and a `heading`; this repository's own manifest projects the builder prompt that way:

```json
{
  "source": "docs/builder/concepts/builder-agent-system-prompt.md",
  "targets": [
    { "path": ".clinerules/01-builder-agent-prompt.md", "section": "PROMPT",
      "heading": "# 01 — Builder Agent System Prompt (canonical)" }
  ]
}
```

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
