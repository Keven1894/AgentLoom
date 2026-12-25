---
name: paper-readability-review
description: Improve research paper or proposal readability through plain-language retelling, reader-question paragraph ordering, evidence-boundary restoration, and a two-pass independent review (blind first read frozen before evidence audit) gated by hash-bound paper_check.py. Use for readability review, plain academic writing, double-blind manuscript editing, or checking whether prose preserves evidence roles and caveats.
metadata:
  id: skill:builder:paper-readability-review
  category: research-writing
  status: development
  audience: both
---

# Skill: Paper Readability & Double-Blind Review

General, host-managed workflow for turning dense, multi-round technical drafts into prose an outside reader can follow **without** distorting scope, modality, denominators, or evidence.

Deterministic gate helper: `scripts/paper_readability/paper_check.py` (Python 3.10+ stdlib only, zero external dependencies). Role contracts: `scripts/paper_readability/agent_roles.md`.

## Purpose

Literal token checks cannot catch **semantic role swaps** (for example, swapping a preflight acceptance count with an independently verified count survives exact-string matching). This skill pairs:

1. **Plain-language drafting** — colleague explanation first, then reader-question paragraph order, then evidence-boundary restoration.
2. **Two-pass independent review** — a fresh reviewer context retells the draft *blind* before seeing the evidence specification, then audits every block against locked sources.
3. **Deterministic hash-bound gating** — `paper_check.py` enforces block completeness, word-bounded literals, submission placeholders, review coverage, exact quote anchoring, and draft/spec hash currency.

## When to use

- When a draft reads accurately to its authors, yet outside readers struggle to follow what changed, why it mattered, and what remains limited.
- When revising a paper or proposal after structural/logic review and **before** any final line-level style/length polish.
- **Not** as a substitute for verifying raw experiments, statistical validity, or bibliographic claim-support.

## Procedure

1. **Set scope and mode.** Confirm target `audience` and mode: `readability` (default; research question and evidence frozen, paragraph order unlocked) or `submission` (also blocks `TODO`/`TBD`/`PLACEHOLDER`/`FIXME`/`??`).
2. **Prepare `spec.json` and `draft.json`.** Map each logical section, caption, or table note to a stable block ID with `job`, `source`, `boundary`, and minimal word-bounded `required` / `forbidden` literals. Record `source_version` and `writer_id`. (See `scripts/paper_readability/example/spec.json`.)
3. **Writer pass (separate context).** Follow `scripts/paper_readability/agent_roles.md`:
   - Start with one reader decision: what should a reader explain to a colleague and do differently afterward?
   - Write a short plain-language explanation first (any working language), split it into the sequence of questions a reader asks next (one main question per paragraph), and restore any caveats dropped for simplicity.
   - Write a one-line reverse outline per paragraph; merge or reorder redundant paragraphs. Keep concrete actors, operations, objects, and outcomes.
   - Output candidate prose as `draft.json` and a separate short change note (**hidden** from the blind reviewer).
4. **Deterministic pre-check (`$0`):**
   ```bash
   python scripts/paper_readability/paper_check.py <spec.json> <draft.json>
   ```
   - `exit 20` (`REVISE`) → fix missing blocks, broken locks, or placeholders before invoking the reviewer.
   - `exit 10` (`AWAIT_INDEPENDENT_REVIEW`) → proceed to Step 5.
5. **Reviewer Pass 1 — Blind first read (fresh context).** Pass **only** `audience` and rendered `draft.json`. Hide `spec.json`, author intent, Writer notes, and checker warnings. Persist JSON: `{problem, consequence, decision, limit, first_guess}` **before** revealing evidence (`""` for `first_guess` if the reader never guessed). Store it with the reader's id and the draft's `draft_hash` and `order_hash`, which become `review.blind`.
6. **Reviewer Pass 2 — Evidence audit.** Reveal `spec.json`, locked evidence, `draft_hash`, `order_hash`, `spec_hash`, pre-check notes, and the saved Pass 1 retelling. Verify every block exactly once with `{quote, reason, verdict, action}` where `verdict` is `ok`, `revise`, or `human`. Check specifically for **role swaps**, **stage creep** (`would have` → `ran`), missing denominators, and unstated assumptions.
7. **Deterministic gate check (`$0`):**
   ```bash
   python scripts/paper_readability/paper_check.py <spec.json> <draft.json> --review <review.json>
   ```
   - `exit 0` (`READY_FOR_AUTHOR`) → present candidate, notes, and evidence to the author.
   - `exit 20` (`REVISE`) → targeted edit on flagged blocks only (max 2 revision rounds by default).
   - `exit 30` (`NEEDS_AUTHOR`) → surface the smallest unresolved question or conflicting evidence to the author. Also returned when the blind reader could not state the problem or the decision, even if every block is `ok`.
   - `exit 40` (`STALE_REVIEW`) → the text, the block order, the spec or the blind read does not belong to this draft (`stale` names which); re-run Pass 1 and Pass 2. Never copy an earlier blind read forward. Reviews written before v0.3 are stale.
   - `exit 50` (`INVALID_INPUT`) → fix schema, unanchored quote, or self-review (`reviewer_id == writer_id`).

## Optional Hooks: Cognitive-Load Diagnostics & Downstream Style Polish

- **Audience cognitive-load diagnostics (`skill:builder:reader-cognitive-load`):** Embed an optional frozen `reader_profile` (`order`, `known`, `terms`, `tasks`, `prerequisites`) in `spec.json` (or run `scripts/paper_readability/reader_load.py` standalone). `paper_check.py` attaches `reader_diagnostics` when hard checks pass—keep `reader_diagnostics` **hidden** from Reviewer Pass 1 and reveal only in Pass 2.

If the host instance also provides a line-level de-AI, jargon, or length-budget polish skill:

- Run that skill **after** this skill returns `READY_FOR_AUTHOR` (`exit 0`).
- **Freeze paragraph order** upon handoff; pass `audience`, `required` literals, `forbidden` terms, and `boundary` caveats as preserve constraints.
- The polished wording is new text. Have a reviewer from a different model family compare every changed sentence with the original before sign-off.
- If downstream polish alters a modality/stage word, raises a scope-drift flag, or edits a high-risk block (title, abstract, headline result), treat the prior `review.json` as `STALE_REVIEW` (`exit 40`) and re-run Pass 1 + Pass 2 on the affected block(s).

## Checks

- **Exact** (may block): missing/unplanned blocks, word-bounded `required` / `forbidden` mismatches, submission placeholders, missing review blocks, unanchored quotes, self-review (`reviewer_id == writer_id`), stale `draft_hash` / `order_hash` / `spec_hash`, a blind read of another draft, an empty blind read.
- **Advisory** (warn only, do not block): long sentences, digit clusters, label clusters, repeated abstract/intro spans, scope/stage words (`proves`, `deployed`, `always`).
- **Judgment** (independent reviewer + human): narrative clarity, reader misunderstanding, semantic role swaps, scope conflicts, author voice.

## Never

- Never let the Writer approve its own draft, alter `spec.json`, or pass test fixtures (`review.fixture.json`) into a live review.
- Never show `spec.json`, Writer notes, or checker warnings to Reviewer Pass 1 before the blind retelling is saved.
- Never promote a planned step to an executed job, a single example to a general result, or a test case to production deployment.
- Never overwrite the source manuscript without human approval.

## Status

- **Generality**: general (model-agnostic and venue-agnostic; no institution-specific references or external dependencies).
- **Status line**: *`paper_check.py` is deterministic and unit-tested; context isolation between Writer, Pass 1, and Pass 2 is enforced by the host orchestrator.*
