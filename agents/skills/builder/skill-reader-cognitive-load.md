---
name: reader-cognitive-load
description: Diagnose and compare audience-specific reader cognitive load (new-concept bursts, sliding-window density, prerequisite ordering, evidence span, time to answer) and score closed-book human vs. AI agent comprehension probes using deterministic reader_load.py. Use for reader cognitive load, human vs. agent readability, restructuring dense emails/papers/docs, or dual-representation comprehension experiments.
metadata:
  id: skill:builder:reader-cognitive-load
  category: research-writing
  status: development
  audience: both
---

# Skill: Audience Cognitive Load & Human-vs-Agent Readability

General, host-managed workflow for diagnosing *who works hard to understand a passage and why*, and for evaluating human-oriented vs. agent-oriented representations of the same verified facts.

Deterministic helper: `scripts/paper_readability/reader_load.py` (v0.3, Python 3.10+ stdlib only, zero external dependencies; English text only, other scripts such as Chinese are refused). Reference guide: `scripts/paper_readability/Reader_Load.md`.

## Purpose

A document can have high machine parseability and low human readability at the same time: AI-generated prose tends to maximize information per token, whereas human readers need bounded new-concept bursts, progressive prerequisite order, short evidence spans, and early answers to decision questions. Single readability scores are easily gamed by splitting sentences without changing concept density.

This skill provides:
1. **Audience-conditioned deterministic diagnostics** (`peak_sentence_new`, `peak_window_new`, `late_or_absent` prerequisite waits, `min_words` evidence span, and `ready_word` / `ready_pct` time-to-answer).
2. **A/B variant comparison** (`--baseline`) across progressive unpacking, decision-first ordering, and structured representations.
3. **Hash-bound closed-book scoring** (`--key --run`) for human and AI agent comprehension probes, recording accuracy alongside human effort (`seconds`, `backtracks`, `effort` 1–9) or agent cost (`input_tokens`, `output_tokens`, `tool_calls`).

## When to use

- When prose is grammatically clean and factually accurate, yet human readers find it exhausting or must unpack multiple design changes from one sentence.
- When restructuring long collaborator emails, technical READMEs, proposals, or manuscripts for a specific target reader.
- When running controlled Human-vs-Agent comprehension comparisons over alternative representations of the same source facts.

## Procedure

1. **Freeze the audience profile (`profile.json`).** Before rewriting or comparing variants, define:
   - `audience`: target reader description.
   - `order`: explicit rendered block sequence (`order_hash` binds reading order).
   - `terms`: map each concept ID to exact case-insensitive whole-word literal aliases.
   - `known`: concept IDs the target reader already knows.
   - `tasks`: map each reader question `q` to the concept IDs required to answer it.
   - `prerequisites`: `[explanation_id, term_use_id]` pairs expected in order.
   *(See `scripts/paper_readability/example/design.profile.json` and `pearc.profile.json`.)*
2. **Run deterministic diagnostics (`$0`):**
   ```bash
   python scripts/paper_readability/reader_load.py <draft.json> <profile.json> [--baseline <old_draft.json>]
   ```
   The baseline is scored in its own block order (its JSON order, or `baseline_order` in the profile), so a decision moved to the front shows up in `delta.tasks`.
3. **Choose an audience-matched rewrite strategy:**
   - *Unfamiliar / cross-disciplinary reader:* unpack compressed clauses progressively to lower `peak_sentence_new` and `wait_words` (even if total word count increases).
   - *Busy decision-maker:* front-load decisions and action items to lower `ready_pct` and `min_words`, and remove self-justifying metadiscourse.
   - *Agent consumer:* provide structured schema/claim IDs derived from the same locked facts.
4. **Optional: Score closed-book comprehension probes (`$0`):**
   - Freeze `key.json` (`{question_id: {"value": "<exact_category_or_fraction>", "support": ["block_id"]}}`). Reserve `null` for `"unknown"`; use a non-null string when `"not_reported"` is itself the correct answer.
   - Collect answers in a **fresh blind session** (after any unaided retelling, before revealing evidence or diagnostics), then run:
     ```bash
     python scripts/paper_readability/reader_load.py <draft.json> <profile.json> --key <key.json> --run <run.json>
     ```
5. **Optional plug-in with `paper-readability-review` (`paper_check.py`):**
   - Embed the frozen profile as `spec["reader_profile"]`. `paper_check.py` attaches `reader_diagnostics` automatically when hard locks pass—keep diagnostics hidden during Reviewer Pass 1 and reveal only in Pass 2.

## Checks

- **Exact** (may block scoring): stale `render_hash` or `key_hash`, ambiguous/empty aliases, missing task answers, invalid reader `kind` or effort range (`1–9`).
- **Advisory** (inform revision, do not auto-block): `peak_sentence_new`, `peak_window_new`, `ready_pct`, `min_words`, `late_or_absent` prerequisite waits.
- **Judgment** (human + blind reviewer): whether a high diagnostic value reflects real reader friction or benign exposition, and which rewrite trade-off best serves the audience.

## Never

- Never reduce concept density by dropping required caveats, denominators, or uncertainty bounds.
- Never expose `profile.json`, `reader_diagnostics`, or `key.json` to a blind reader before recording unaided retelling and closed-book answers.
- Never treat sentence-splitting alone as cognitive-load reduction without checking window density and evidence span.
- Never report an LLM probe score as measured human cognitive load.

## Status

- **Generality**: general (model-agnostic, domain-agnostic, Python 3.10+ stdlib only).
- **Status line**: *`reader_load.py` and `paper_check.py` v0.3 are deterministic and unit-tested.*
