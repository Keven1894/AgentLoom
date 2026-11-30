# Intent-Scoped Idempotency

**Node ID**: `knowledge:builder:intent-scoped-idempotency`
**Type**: concept
**Category**: execution-boundary
**Created**: 2026-11-30

---

## Rule

When the caller is a model, derive the idempotency key from what the caller **read from context**
(the task, the recipient, the category), never from what it **generated** (the wording). Only an
exact match may suppress a repeat; a similar-looking repeat is flagged, not dropped.

## The problem it solves

Classical idempotency keys (payment APIs, the IETF `Idempotency-Key` draft) assume the client resends
**the same request**. An agent breaks that assumption three ways:

1. **The retry happens above your control plane.** A tool times out, the model concludes the send
   failed, and calls again. You can cap your own retries; you cannot cap the model's judgment.
2. **The retry is not the same request.** Asked to do the same thing twice, a model rewrites the
   title and the text. A hash of the arguments gives a different key for the same intent.
3. **The unit of work is fuzzy.** Too broad a scope swallows the second legitimate message of the
   day; too narrow catches nothing.

So the question is not "add a key" but **what a key can be derived from when the caller cannot
reproduce its own request**. A model can be trusted to reproduce what it looked up; it cannot be
trusted to reproduce what it wrote.

## Contract

**Two keys:**

| Key | Computed from | Enforced as | Answers |
|---|---|---|---|
| `intent_key` | Normalized coordinates read from context: sender, recipient, the strongest available scope (task > parent message > correlation id > project > none), normalized category | Indexed, **not unique** (one task may legitimately get two different messages) | "Which slot is this?" |
| `claim_key` | `intent_key` + a fingerprint of the normalized text | **Unique** | "Is this exact message already sent?" |

**One claim, taken before commit and before any effect**, so a concurrent second attempt sees
`claimed` instead of nothing. A claim carries a **time-to-live** set from the slowest effect on the
path, so a crashed sender does not block that message forever.

**Two gates and a guard:**
- **Row gate**: the unique `claim_key`. Catches exact repeats.
- **Effect gate**: a separate claim per `(claim_key, effect)`, taken before each effect fires.
  Catches the partial failure where the row committed but the email did not, so a retry does not
  re-fire effects that already succeeded.
- **Burst guard**: caps effects per `intent_key` per window and **halts loudly**. Because similarity
  never suppresses, this is the protection against a model looping on rewrites.

**A determinate answer to the model.** The tool returns one of four outcomes, and only one of them
is an error:

| Outcome | Error? | What the model is told |
|---|---|---|
| `new` | no | Here is the message id. |
| `duplicate` | no | This is the original message id. Do not send again. |
| `in_flight` | no | Already in progress as this id; confirm, do not send again. |
| `error` | **yes** | A real failure (missing field, bad credential); a retry may be right. |

MCP describes `isError: true` as feedback a model can use to "retry with adjusted parameters".
Marking a duplicate as an error would instruct the model to do exactly what this mechanism exists
to stop. A timeout invites a rewrite; a determinate answer does not.

## Invariants

1. Keys use only fields the caller **read**, plus an exact text fingerprint.
2. Only **exact** evidence suppresses (a reused key, a byte-identical fingerprint in the same slot).
   Similarity may annotate a message as a suspected duplicate for review, never suppress it
   (co-agenticOS [evidence class](https://github.com/Keven1894/co-agenticOS/blob/main/core/governance/02-evidence-class.md)).
3. The text fingerprint is a **versioned, frozen specification** (`v1`, `v2`, …), with golden test
   hashes. A change ships as a new version alongside, never as an edit, so stored keys keep matching.
4. Field boundaries survive normalization (title and body are joined with a separator that
   whitespace collapsing cannot remove), so two different messages never hash alike.
5. A **switch** (`off` / `observe` / `enforce`) reverts behavior without a database migration;
   `observe` records what would have happened and suppresses nothing.

## Failure semantics

- Claim helper unavailable → the send proceeds unprotected and the gap is logged (the store is an
  advisor here; losing a message is worse than sending one twice).
- Burst cap reached → halt and alert; a blocked burst is an incident someone sees.

## What it does not solve

- **A rephrased retry still produces a second message.** That is the cost of refusing to suppress
  on similarity. The remedy is fewer rephrased retries (determinate outcomes), not looser suppression.
- **A message with no scope** falls back to a wide slot `(sender, recipient, category)` and is weakly
  protected.
- **Delivery between agents** (at most one delivery on the receiving side) needs a ledger at the
  receiver; this mechanism covers the sender.
- It is **orthogonal to [effect gating](effect-gating.md)**: effect gating guarantees at most one
  acting body; this guarantees at most one delivery from that body. A system needs both.

## Mechanism and coordinates

- **Generic, belongs in [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime)**: the
  claim table and its state machine, the atomic claim helper, the effect claim, the burst guard.
  None of it knows what a message is.
- **Per deployment**: which columns form a scope, the category vocabulary, thresholds, horizons, the
  write paths. An agent with no notion of "task" supplies its own coordinate extractor and gets the
  same guarantees.

## Binding and maturity

- **Reference implementation**: EnviStor / Envita's message pipeline. The keys, claim helper and
  outcome shape are implemented; the mechanism runs in **observe-only** mode while the time-to-live
  and the burst cap are measured. Enforcement is not on yet.
- **Independence: B0.** No other agent in the deployment has an equivalent.
- **Support**: argument first. "The key must come from what the model read, not what it wrote" holds
  regardless of how many systems use it.
- **Status line**: *the argument holds; implemented in observe-only mode in one deployment; looking
  for a second implementation.*
