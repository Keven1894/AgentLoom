# Governed Knowledge Graph Revisions (`agentloom.kg.revisions`)

Standard node proposals (`agentloom.kg.propose_node`) add **new** nodes and
refuse duplicate IDs. When an existing KG node tracks controlled factual fields
from an authorized source repository (for example a schema version, calibration
revision, or milestone status), use a **revision proposal**
(`proposal_kind: "revision"`).

## Scope & Guarantees

- **Offline & deterministic**: extraction reads only a verified Git ref
  (`git show <trusted_ref>:<allowed_path>`) and parses structured data
  (`json`, `toml`, `frontmatter`, `key_value`). It makes zero LLM calls, zero
  network calls, and never executes source-repository scripts.
- **Least privilege**: only explicitly declared `allowed_paths` and
  `allowed_fields` are read or updated. Identity, sharing, and permission
  fields (`id`, `share`, `shared`, `visibility`, `permissions`,
  `allowed_paths`, `outbound`, `enforcement`) are refused fail-closed.
- **New-node duplicate protection preserved**: normal proposals without
  `proposal_kind: "revision"` still fail in `accept_proposal` if the node ID
  already exists.
- **Cross-device deduplication & reject suppression**: `evidence_fingerprint`
  hashes only the authorized source scope, target node ID, policy version,
  extracted evidence blobs/values, and minimal diff (never device IDs or
  timestamps). At most one active candidate exists per evidence fingerprint.
  Rejecting a candidate records its fingerprint in
  `<kg_dir>/proposals/revision_ledger.json` so repeated notifications or
  unrelated commits do not re-alert, while genuinely new evidence produces a
  new candidate.
- **Pre-acceptance verification & atomic rollback**: `review` and `accept`
  re-check target `baseline_hash`, live source evidence, cross-source field
  conflicts (never last-writer-wins), referenced document paths, and full graph
  validators. Any failure restores the canonical KG file byte-for-byte and
  leaves the proposal JSON intact.

## CLI Workflow

```bash
# 1. Offline read-only diff preview (writes nothing)
python -m agentloom.kg.revisions --root . preview --binding binding.json

# 2. Stage a deduplicated revision proposal into <kg_dir>/proposals/
python -m agentloom.kg.propose_node --root . --revision-binding binding.json

# 3. Re-verify before accepting (baseline hash, live source, conflicts, doc path)
python -m agentloom.kg.revisions --root . review --proposal <file>.json --binding binding.json

# 4. Accept (validates KG + behaviors; rolls back byte-for-byte on any failure)
python -m agentloom.kg.accept_proposal --root . --proposal <file>.json --binding binding.json

# Or reject (deletes proposal JSON, records fingerprint, keeps UPDATE_LOG audit trail)
python -m agentloom.kg.accept_proposal --root . --proposal <file>.json --reject "Out of scope"

# 5. Inspect separated status (device last report / trusted sources / published release)
python -m agentloom.kg.revisions --root . status --binding binding.json
```

## Release Integration & Three-Layer Status (E3 / E4)

- **No new embedding write path**: accepted revisions are committed into the
  reviewed instance repository and published through the existing B2
  `agentloom_runtime.memory.release_publisher.publish_release` workflow.
  `prepare_release_policy_update(...)` updates only the single reviewed graph
  hash in `approved_source_hashes` and refuses new unlisted paths, skill/behavior
  changes without separate confirmation, or permission/embedding-scope changes.
- **Readback-only completion**: accepting a revision marks its ledger state
  `accepted_pending_release`. It transitions to `completed` only after
  `verify_revision_published(...)` pins an active non-revoked release manifest
  and verifies via graph readback that every revised controlled field is live.
  Rollbacks and revocations immediately report mismatch/revoked status.
- **Separated status layers**: `memory_status_report(...)`, `revisions status`,
  and Workbench `GET /api/revisions/status` report `device_last_report`,
  `trusted_sources`, `published_release`, and `blocking_reasons` separately so
  device drafts, reviewed source evidence, and active published releases are
  never conflated. Disabling revision detection leaves the existing release
  publisher unaffected.

