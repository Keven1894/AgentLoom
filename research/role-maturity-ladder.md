# The Role Maturity Ladder

*Research note. Status: **hypothesis**, a design baseline in one deployment, not yet measured end to
end.*

## Claim

A role in a multi-agent system is not a prompt persona ("You are TopicMiner. You do X."). That
form dilutes under long context, multi-step work, ambiguous evidence and cross-role reasoning. A
mature role has its own task boundary, examples, retrieval memory, evaluation set and, eventually,
its own distilled model. Roles mature along four stages:

```
Prompted Role  →  RAG-Grounded Role  →  Distilled Specialist  →  Governed Team
```

| Stage | The role is defined by | Good for |
|---|---|---|
| **1. Prompted** | A system prompt, task description, output schema, a few examples | Testing whether the role boundary makes sense; finding schema gaps and ambiguous labels |
| **2. RAG-grounded** | Stage 1 plus role-specific retrieval: its rubric, accepted past outputs, counterexamples, past disagreements | Most operational work; the role now has memory |
| **3. Distilled specialist** | A smaller model trained or distilled from reviewed examples, evaluated on a gold set | When the role must be cheap, fast or local, and enough reviewed data exist |
| **4. Governed team** | Specialists coordinated with a verifier, an adjudicator and human review for high-stakes outputs | Reliability that comes from contracts, grounding, routing and audit, not from the number of agents |

## No promotion without evaluation

| Step | Gate |
|---|---|
| 1 → 2 | Outputs valid against the schema on sample cases; known failure modes; reviewers agree the boundary is useful; enough accepted examples and counterexamples to seed retrieval |
| 2 → 3 | A gold set exists; the RAG-grounded role beats the prompted baseline; common disagreements understood; stable label definitions; enough reviewed examples for training and validation |
| 3 → 4 | The specialist meets its quality threshold; the verifier catches unsupported claims; the adjudicator routes uncertain cases correctly; reviewers accept evidence at the target rate; the audit trail is complete |

## Why it is a dual-helix process

- The **engineering strand** grows capability: capture context → document → index → retrieve →
  distill. (This is the framework's Stage 0–4 path applied to one role.)
- The **governance strand** decides what may be promoted, **from trace to memory to model**: reviewed
  labels become retrieval examples; disagreements become counterexamples; approved evidence becomes
  gold data; gold data becomes training material; verification failures change prompts, schemas or
  the role boundary.

## Not to be confused with

AgentLoom uses four ladders, which grade different things:

| Ladder | Grades |
|---|---|
| **Role maturity** (this note) | A role: how it is built |
| **Evaluation maturity** (E0–E4) | An evaluation instrument: how much its results can be trusted |
| **Supervision level** (co-agenticOS) | A task: how closely a person supervises it |
| **Governance tiers** (A / B / C) | A rule check: where and how it runs (structure, run time, process); three parallel kinds, not a strength scale |

## Status and change rule

- **Reference design**: a transcript-analysis multi-agent system in the EnviStor / Envita deployment.
  **Independence: B0. Readiness: hypothesis.**
- **Change rule**: the ladder is a core AgentLoom idea. It may be revised, but every revision must be
  propagated to all AgentLoom instances in the same release, not adopted piecemeal.
