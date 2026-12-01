# {name} — Session Bootstrap

This file is the single source for every coding assistant's rule file. Edit it here,
then run `agentloom-hostrules sync`; the generated copies are listed in
`.agentloom/hostrules.json`, and `agentloom doctor` reports when they are stale.

## Step 0 — Resume

Run `agentloom-session resume` first. It prints where the last session stopped: the
next action, the open plan, and the decisions already made. "No previous session" is
a normal first result. If the command fails, run `agentloom-session doctor`; it names
the cause.

## Step 1 — Check the instance

`agentloom doctor` reports the instance manifest, framework versions, framework-managed
files and the knowledge-graph validators.

## Step 2 — Work through the knowledge graph

Knowledge, skills and behaviors live in `agents/knowledge-graphs/` and `agents/skills/`.
Never edit a graph by hand: file a proposal (`python -m agentloom.kg.propose_node`),
a person reviews it, then it is accepted (`python -m agentloom.kg.accept_proposal`).
A new skill is a Markdown file under `agents/skills/`; `agentloom-skills sync` adds it
to the graph.

## Step 3 — Checkpoint before you stop

```bash
agentloom-session checkpoint --next "the single most useful next action"
```

Write `--next` as an instruction to a competent stranger. When a stream of work is
finished rather than paused, `agentloom-session park`.

---

Instance `{id}`. This file is managed by AgentLoom: `agentloom upgrade` replaces it
only while it is unedited. Once you edit it, it is yours, and an upgrade writes its
version beside it as `AGENT_BOOTSTRAP.md.agentloom-new` for you to compare.
