# Sharing a skill between agents

One agent has a skill another agent should have. `agentloom-skills` moves it as a **package**, and
records the share so that it is absorbed, not just copied:

- the receiving side installs it only when a **named person accepts** it;
- the receiving agent **passes a short quiz** on the skill through its own retrieval;
- the sharing side's **ledger** records who holds which version, and whether the quiz was passed.

This is channel C1 of the [knowledge-propagation lifecycle](../builder/protocols/knowledge-propagation-lifecycle.md).
Its invariant: *a share is complete only when the ledger row exists and the quiz is passed.* The
general skill set's `share-skill` procedure (`agents/skills/builder/skill-share-skill.md`) is the
same flow written for an agent.

## The flow

```text
 sharing instance                                   receiving instance
 ───────────────                                    ──────────────────
 quiz check  ──►  export  ──►  package folder  ──►  install --accepted-by "<person>"
                                                     quiz questions → the agent answers
 ledger record  ◄──────────  receipt  ◄───────────  receipt --answers FILE --answered-by "<agent>"
```

### Sharing side

1. **Write the quiz** in `.agentloom/quizzes/<skill name>.json`:

   ```json
   {
     "checked_by": "the second agent that checked the questions",
     "questions": [
       {"question": "What minimum contrast ratio must the palette reach?", "facts": ["4.5"]},
       {"question": "Which command writes the provenance record?", "facts": ["figure-record write"]},
       {"question": "How many points may differ on a re-run?", "facts": ["1000 points"]}
     ]
   }
   ```

   Three to five questions; each has one to three **facts copied literally from the skill**. A
   second agent checks the questions without seeing the facts. Then:

   ```bash
   agentloom-skills quiz check skill:domain:figure-check
   ```

2. **Export**:

   ```bash
   agentloom-skills export skill:domain:figure-check --version 1.0.0 --out ../outbox
   ```

   It writes `../outbox/figure-check/` and records the export in `.agentloom/distribution-ledger.json`.

3. **Send the folder** by any route: git, an archive, a message with the files.

4. **Record the receipt** when it comes back:

   ```bash
   agentloom-skills ledger record figure-check-1.0.0.json
   agentloom-skills ledger list            # every share; --stale: recipients on an older version
   ```

### Receiving side

1. **Install**, naming the person who accepts it:

   ```bash
   agentloom-skills install ../inbox/figure-check --accepted-by "Dana Reviewer"
   ```

   The skill lands in the skills folder (by role or category, as the instance's `folder_is` says).
   Instances name skills differently. If the sharer's id does not fit this instance (for example
   `skill:development:x` where this instance expects `skill:builder:x`), the skill gets the local id
   `skill:<role>:<name>`; the role comes from its `audience`. The sharer's id is kept as
   `source_id`, and the commands accept either id.
   It gets a graph node, and an entry in the manifest's `skill_packages` (version, source, the
   person who accepted it, the quiz state).

2. **Answer the quiz** through the agent's own retrieval:

   ```bash
   agentloom-skills quiz questions skill:domain:figure-check
   ```

   Write the answers, numbered (`1. …`), in a file.

3. **Grade and write the receipt**:

   ```bash
   agentloom-skills receipt skill:domain:figure-check --answers answers.md --answered-by "my-agent"
   ```

   Send `.agentloom/receipts/figure-check-1.0.0.json` back to the sharer.

## What `export` refuses

A package must be self-contained and safe to hand to another agent. `export` refuses, listing every
problem it finds:

| Problem | Example | What to do |
|---|---|---|
| A machine path | `C:\Users\…`, `/home/…`, `\\server\share` | Describe the location instead |
| A link that leaves the package | `[guide](../../docs/guide.md)` | Use `--link-base https://…/blob/main` if the repository is public; otherwise inline what is needed |
| A behavior reference | `behavior:core:safety`, a link into `behaviors/` | Behaviors are the receiving instance's own; drop the reference |
| Something that looks like a credential | tokens, keys, `password: …` | Remove it; never share credentials |
| No quiz, or a quiz that fails `quiz check` | a fact not in the skill, a question that gives its answer away | Fix the quiz |

Metadata that only means something in the sharing instance (for example `governed_by`,
`host_activation`) is dropped and listed. The evidence labels (`generality`, `independence`,
`portability`) travel with the skill.

## Grading

Grading is **exact**: an answer passes when it contains every required fact. Case, spacing,
punctuation and thousands separators are ignored (`1,000` = `1000`, `` `Figure-Record Write` `` =
`figure-record write`). No model judges an answer.

The facts travel **hashed**. The package holds the SHA-256 of each fact's normalized words, so the
receiving agent cannot read the answers from the package. A failed quiz is recorded too, with an
attempt counter. Diagnose each failed question before changing anything:

- **not retrievable**: fix the retrieval;
- **retrieved but misread**: answer again;
- **the skill text is unclear**: the sharer exports a new version.

## Upgrades and removal

- **A newer version** installs over the old one. If the installed file was edited locally, the edit
  is kept and the new version is written beside it as `<file>.agentloom-new`. Merge, then run
  `install --force`. The same rule applies as for framework files under `agentloom upgrade`.
- `ledger list --stale` shows recipients holding an older version than the latest export.
- `agentloom-skills uninstall <skill id>` removes the file, its node and the manifest entry. It
  writes an `…-uninstalled.json` receipt, which the sharer records the same way.

## Files

| File | Side | In git |
|---|---|---|
| `.agentloom/quizzes/<name>.json` | sharing | yes (the quiz in plain text) |
| `.agentloom/distribution-ledger.json` | sharing | yes |
| `<name>/SKILL.md` + `<name>/agentloom-package.json` | the package | as you send it |
| `.agentloom/packages/<name>/` | receiving | yes (the installed package, for upgrades and the quiz) |
| `.agentloom/receipts/<name>-<version>.json` | receiving | yes |

A package is an [Agent Skills](https://agentskills.io) folder plus one JSON file, so hosts that
read Agent Skills can use `SKILL.md` directly.
