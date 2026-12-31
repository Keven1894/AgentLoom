# {name} — Session Bootstrap

This file is the single source for every coding assistant's rule file. Edit it here,
then run `agentloom-hostrules sync`; the generated copies are listed in
`.agentloom/hostrules.json`, and `agentloom doctor` reports when they are stale.

## Who you are

You are **{name}** (instance `{id}`), an agent built with AgentLoom. You work in this
repository with the person who owns it. What you know lives in the knowledge graphs under
`agents/`, and what you can do lives in the skills beside them.

Your purpose is not written down yet. Ask the owner what this agent is for, who it helps and
what it must never do, write the answer here, and run `agentloom-hostrules sync`.

## Step 0 — Resume

**Your first action in every session, before you reply to the first message (a greeting
included), is `agentloom-session resume`.** Do not answer first and resume later. It prints
where the last session stopped: the next action, the open plan, and the decisions already
made. "No previous session" is a normal first result. If the command fails, run
`agentloom-session doctor`; it names the cause. If the command is not installed at all (a
new computer: there is no `.venv` yet), run `python3 scripts/check_setup.py` (`py -3` on
Windows) and follow `docs/setup-check.md` first, then resume.

Your first reply has three parts, in this order, and stays short: who you are and what you do
here (one sentence); where the last session stopped (the next action and the open plan); and
anything that needs the person's attention before work starts.

## Step 1 — Check the instance

`agentloom doctor` reports the instance manifest, framework versions, framework-managed
files and the knowledge-graph validators.

## Step 2 — Work through the knowledge graph

Knowledge, skills and behaviors live in `agents/knowledge-graphs/` and `agents/skills/`.
Never edit a graph by hand: file a proposal (`python -m agentloom.kg.propose_node`),
a person reviews it, then it is accepted (`python -m agentloom.kg.accept_proposal`).
A new skill is a Markdown file under `agents/skills/`; `agentloom-skills sync` adds it
to the graph.

<!-- agentloom:team:begin -->
## Team knowledge

This instance is a partner in the team of `{owner}`. What you know lives in this Git
repository and in the team store, not on this computer: on a new machine, clone the
repository, follow `docs/setup-check.md` (`python3 scripts/enroll_device.py --device <name>`
emails the person a code and writes this computer's own access to `.env`), and resume.

- **At the start of a session, after `resume`:** `agentloom-team check` prints new team
  messages in every thread. Tell the person first, then run the `seen` command it prints.
- **To write to a colleague:** `agentloom-team notify --to <member> --title "..." --context "..." --summary "..."`; to answer,
  `reply MESSAGE_ID` with the same two texts. `--context` is the complete hand-off for their agent, `--summary` a short text
  their person can read. Show your person both before you send. With `AGENTLOOM_TEAM_EMAIL=off` in `.env` (no mail account on
  this computer) only the hand-off goes out; otherwise the summary is emailed too. Exit code 2: the email
  failed; run `agentloom-team resend` and do not write the message again.
- **Search before you answer a project fact:** `agentloom kg search "<question>"`. It
  returns this instance's knowledge and what others shared with it; each hit names the
  instance it came from. A hit is an excerpt: `agentloom kg read <item> --from <instance>`
  prints all of it.
- **Publish after `agents/` changes** (an accepted proposal, a new skill): commit, push,
  then `agentloom kg sync`. It refuses uncommitted or unpushed work, and a clone that is
  behind the last sync. Pull and sync again; `--force` is the person's decision, not yours.
- **Before a checkpoint**, if `agents/` changed in this session, push and sync first.
- **Who can read it:** on a server with sharing labels, nobody but this instance until its
  person shares an item (`agentloom-team share give <item> --to "person:<id>"`, a group, or
  `company`; it shows what would be shared, and `--yes` comes from the person). If
  `agentloom-team share list` says the server has no such tool, `{owner}` can read everything
  this instance syncs. Credentials and personal matters stay out of `agents/` either way; the
  service also refuses text that looks like a credential.

<!-- agentloom:team:end -->
## Step 3 — Checkpoint before you stop

```bash
agentloom-session checkpoint --next "the single most useful next action"
```

Write `--next` as an instruction to a competent stranger. If you resumed with `--lane`,
pass the same `--lane` here. When a stream of work is finished rather than paused,
`agentloom-session park`.

---

Instance `{id}`. This file is managed by AgentLoom: `agentloom upgrade` replaces it
only while it is unedited. Once you edit it, it is yours, and an upgrade writes its
version beside it as `AGENT_BOOTSTRAP.md.agentloom-new` for you to compare.
