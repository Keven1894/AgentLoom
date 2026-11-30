---
name: benchmark-llm-providers
description: Choose a model for a batch language-model pipeline by benchmarking candidate providers on a small, ground-truth-audited pilot set - quality gates first, then cost. Use before scaling any batch pipeline (classification, extraction, metadata enrichment), and when a new model generation ships.
metadata:
  id: skill:builder:benchmark-llm-providers
  category: evaluation
  status: production
  audience: both
---

# Skill: Benchmark Language-Model Providers

Part of AgentLoom's general skill set (evaluation).

## Purpose

Pick the model for a pipeline on evidence, before the pipeline runs at full scale, so that a cheap
model that silently hallucinates or breaks a policy is caught on five items instead of five thousand.

## Two principles

1. **Score the raw output, before any clean-up code.** Deterministic post-processing hides model
   defects; grade what the model produced, so policy compliance and hallucination resistance are
   measured, not patched over.
2. **Gate on quality, then rank on cost.** A model is eligible only if it passes every quality gate
   (no failures, correct classification, policy compliance, no verified hallucination, a minimum
   quality score). Only eligible models are ranked, by benefit-cost ratio (quality score / cost of the
   batch).

## Procedure

1. **Pilot set**: three to five representative items whose correct answers have been audited by a person.
2. **Preflight, at no cost**: list the candidate models and providers; check that each credential is
   **present** (never print it).
3. **Run** each candidate on the pilot set with the same prompt and output schema. Cache results per
   model and pilot set, so an interrupted run or a newly added model never re-bills finished ones.
   Respect each provider's parameter rules (some reasoning models reject `temperature`; some reject
   forced tool choice).
4. **Verify flagged hallucinations by hand** before disqualifying a model: a forbidden term inside a
   negation is not a hallucination.
5. **Decide and record**: write the report (models, scores, gates, costs, whether prices are invoiced
   or estimated) next to the pipeline's run records; change the pipeline's default model only after
   the winner passes every gate.

## Gates

| Action | Gate |
|---|---|
| Listing candidates, re-scoring cached results | None |
| A pilot run with a small, stated cost | Tell the person which providers will be billed |
| A large re-run, or spending above an agreed limit | **The person approves first** |
| Rotating a provider credential | **The person approves**; never echo secret values |

## Evidence class

The quality score from a model grader is **statistical** evidence: it may rank, but a disqualification
for hallucination or a policy breach rests on the person's check of the verbatim output (step 4).

## Never

- Never let cost override a failed quality gate.
- Never write to production data; benchmark output goes to its own scratch area and the report.

## Status

- **Generality**: general (screened 2026-11-30; home: AgentLoom, as part of the verification methods).
- **Status line**: *used in production in one deployment (a 17-model, 5-provider study in November
  2026); looking for a second.*
