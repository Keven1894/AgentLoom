# Behavior: Cline rules must match canonical system-prompt KG node

**ID**: `behavior:builder:clinerules-must-match-canonical-prompt`
**Category**: kg-integrity
**Priority**: critical
**Type**: structural-invariant
**Enforcement**: hard (Tier A)
**Validator**: `src/agentloom/validators/clinerules_must_match_system_prompt_kg_node.py`
**Status**: Active
**Created**: 2026-05-24

---

## Rule statement

The file `.clinerules/01-builder-agent-prompt.md` MUST be exactly what `agentloom-hostrules` generates from the canonical system-prompt KG node: the `<!-- BEGIN-PROMPT -->` … `<!-- END-PROMPT -->` section of `docs/builder/concepts/builder-agent-system-prompt.md`, as configured in `.agentloom/hostrules.json`. The same holds for every other host rule file that manifest lists.

Hand-edits to `.clinerules/01-builder-agent-prompt.md` are not allowed. Any change must originate in the KG node and be propagated with `agentloom-hostrules sync`. (Until 2026-12 this was `src/agentloom/sync_clinerules.py`, now a deprecated wrapper.)

---

## Rationale

The AgentLoom framework's "host-agnostic" claim (one builder agent, three Layer-3 hosts: standalone Python package, Cursor, Cline) is operational, not just rhetorical: all three hosts must consume the *same* system prompt for cross-host runs to be comparable.

Concretely:

- The standalone `agentloom.builder_agent` Python package loads the prompt directly from the KG node.
- Cursor consumes the same KG node when configured to use it as a system-prompt source.
- Cline reads the prompt from `.clinerules/01-builder-agent-prompt.md`, which is a **generated mirror** of the KG node.

If the mirror drifts, Cline's runs are no longer comparable to the other hosts'. The paper §Method claim about prompt-equivalence-across-hosts (and the `prompt_version` SHA equality that backs it) becomes untrue. The workshop's "you're using the same builder agent regardless of host" promise also breaks.

---

## When this applies

### ✅ Always applies when:
- The KG node `docs/builder/concepts/builder-agent-system-prompt.md` is committed.
- Any file in `.clinerules/01-builder-agent-prompt.md` is committed.
- A PR is opened touching either file.
- `python src/agentloom/validators/run_all.py` is invoked.

### ❌ Never exempt — this rule has no exceptions

If you have a Cline-specific addition to make to the prompt, propose a change to the KG node so all three hosts pick it up. There is no Cline-only carve-out.

---

## Failure mode example

A maintainer hand-edits `.clinerules/01-builder-agent-prompt.md` to add a Cline-specific instruction (e.g. "When proposing a node, also call the `cline-context-recorder` tool"). The Cursor and standalone hosts know nothing about this tool; the cross-host comparability claim breaks silently.

→ Validator output:

```
[sync_clinerules] FAIL: drift detected between KG node and .clinerules/.
--- .clinerules\01-builder-agent-prompt.md
+++ docs/builder/concepts/builder-agent-system-prompt.md (BEGIN-PROMPT body)
@@ -42,3 +42,5 @@
 ## Output contract — what you MUST emit
+
+When proposing a node, also call the `cline-context-recorder` tool.
```

Fix:
1. Revert the hand-edit: `python src/agentloom/sync_clinerules.py`.
2. If the addition is genuinely needed, propose it as a change to the KG node, accept it through the normal flow, then re-run sync.

---

## Implementation note

The validator (`src/agentloom/validators/clinerules_must_match_system_prompt_kg_node.py`) asks agentloom-runtime's host rule projection for the status of every target in `.agentloom/hostrules.json` and prints a diff for any that drifted. It does not duplicate the comparison logic. The section is extracted the same way `agentloom.agent.kg_context.load_system_prompt()` extracts the prompt (text between the markers, stripped).

The generation header in `.clinerules/01-builder-agent-prompt.md` records `section-sha1`, the first 10 hex digits of the section's SHA-1: the same value `load_system_prompt()` returns as `prompt_version`, so reviewers can still see at a glance which prompt revision is in effect.

---

## Related behaviors

- `behavior:builder:kg-node-ids-are-unique` — sister rule for KG-level integrity.
- `behavior:builder:every-non-soft-behavior-has-validator` — meta-rule that this behavior itself must satisfy (it does: validator path declared in `links.validator`).

## See also

- `docs/plan/complete/2026-05-24-w1-wave-a-complete.md` — wave-A summary that introduced `.clinerules/` + sync script.
- `docs/builder/concepts/builder-agent-system-prompt.md` — the canonical KG node.
- `src/agentloom/sync_clinerules.py` — the generator.
