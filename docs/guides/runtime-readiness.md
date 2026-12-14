# Check Runtime readiness before a rollout

Run `agentloom doctor --offline` from the instance. The report checks installed
Runtime capabilities separately from the session and release schemas. For
SQLite it reads an existing migration ledger without creating the store. For a
shared database or remote session service it reports that the target still
needs verification by the deployment operator.

An instance can run session memory with SQLite. Explicit transcript archives
need MySQL and the `events` group. Versioned catalog publication needs the
optional `owner` group. Apply the groups on a disposable reference store first.
An AgentLoom upgrade can apply pending session migrations on a local SQLite
store. Apply optional and shared-store migrations explicitly.

## Rehearse a two-device handoff

Use a disposable session service with guarded checkpoint writes enabled for one
test agent. Give two local client shells separate spool directories and their
own session tokens. Use the same agent, operator, workspace and lane in both
shells.

1. Run `agentloom-session resume --lane handoff` in each shell to observe the
   same starting checkpoint.
2. In the first shell, run `agentloom-session checkpoint --lane handoff --next
   "Review the synthetic changes"`. Then use the second shell to save a
   different next action from its older observation. Check the historical
   conflict receipt and resume the current state before editing it again.
3. On a MySQL-backed test service, archive one synthetic IDE conversation with
   `agentloom-session archive --host claude-code --ref <conversation-id>
   --source-path <workspace>`. Run `agentloom-session index-pending` as a store
   admin, then check `archive-status --id <transcript-id>` and run a
   `search --lexical` query for words in the fixture.

## Rehearse a catalog release

Use an independent source repository and approved hashes for synthetic
knowledge, skills and plans. Preview the approved commit, then publish it from
an operator-configured test branch. A disabled-vector publication and lexical
search work without credentials for an embedding provider. To exercise vector
reuse, inject a fake provider through the Runtime publishing API and repeat
the same publication. The second run should make zero source embedding calls.

Publish a second approved version and search all three layers with the
owner's `memory/search_published` tool. Its response identifies the pinned
release. Roll back the second version on the disposable store and repeat the
query to verify that it reads the predecessor.
