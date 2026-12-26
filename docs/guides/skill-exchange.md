# Exchanging skills with upstream

An instance grows a skill that others could use. The framework releases something the instance should have. Both
directions are commands: code does the steps, models of different vendors judge what code cannot, and a named person says
yes.

```bash
agentloom news                         # is there anything new? changes nothing
agentloom exchange push team-messaging # prepare a skill for co-agenticOS
agentloom exchange pull                # try upstream changes in a temporary copy
```

Needs agentloom-runtime 0.12 or later with its `workflow` extra (`pip install "agentloom[exchange]"`) and, for the reviews,
API keys of at least two model vendors. How the engine limits money, records requests and keeps keys away from the models:
[workflow engine](https://github.com/Keven1894/agentloom-runtime/blob/main/docs/workflow/workflow-engine.md).

## Settings

`.agentloom/workflow.json` names the models, their prices and the limits (see the engine's guide).
`.agentloom/exchange.json` says what may go up:

```json
{
  "schema_version": 1,
  "allowed_classes": ["biz", "instance"],
  "never": ["docs/dossiers/*", "docs/plan/*"],
  "private_terms": ".agentloom/private-terms.txt",
  "red_lines": ".agentloom/red-lines.md",
  "language": "en",
  "pull_checks": [["{python}", "-m", "pytest", "-q", "tests"]],
  "bundles": {
    "team-messaging": {
      "class": "instance",
      "pack": "general",
      "nodes": ["skill:domain:team-messaging", "behavior:domain:complete-message-check", "knowledge:domain:team-messaging-model"],
      "replace": {"python3 scripts/team_msg.py": "agentloom-team"}
    }
  }
}
```

| Setting | Meaning |
|---|---|
| `allowed_classes`, `class` | A bundle of any other class is refused. The class is the person's decision, not the agent's |
| `never` | Paths that never leave, whatever a bundle says |
| `private_terms` | One name per line. `Zelda => the person` is replaced by code before a model sees it; a name without a replacement stops the run |
| `red_lines` | What upstream changes are checked against. It is sent to the reviewer, so it must hold nothing private |
| `language` | Of the summaries: `en` or `zh` |
| `pull_checks` | Your own tests, run on the temporary copy without network, keys or your other files |
| `replace` | Exact strings, for example a local script that became a command of the runtime |

## Push

1. **Collect** the skill, its rules and its knowledge from the graphs, and cut them into blocks.
2. **Private content** is searched on your computer. Anything found stops the run; no model was called.
3. **The worker** says for each block: keep, rewrite or leave out. It also writes a short quiz. What code can already see in
   the source (dead links, unknown ids and commands) is told to it at once, so that no round is spent on it.
4. **Code checks** the result: private content again, links, ids, commands and scripts that do not exist upstream,
   public commands of the source that were lost, the quiz, and an installation in an empty instance.
5. **The reviewer**, of another vendor, compares source and result. A finding counts only if the words it quotes are there.
6. **Rework**, at most `rework_rounds` times. Without agreement the run is "not settled" and goes to the person.
7. **The reader**, of a third vendor, answers the quiz from the installed files. Code grades; an answer in other
   words than expected goes to the reviewer. Only for a new bundle, a full review or a changed rule.
8. **The person** reads `summary.md`. `agentloom-workflow approve RUN --by NAME`, then `agentloom exchange publish RUN` opens
   the pull request with exactly the approved files. It refuses when one of them changed upstream since the run.

## Pull

1. **Upgrade in a temporary copy** of what is committed.
2. **Files of the same name**: a file that is the origin of the upstream one is replaced by it. If you changed yours after
   it went up, nothing is taken and you are told. When both sides changed a file, the worker merges and the reviewer
   checks that nothing of yours was lost.
3. **The reviewer** reads the new texts nobody has reviewed, with your red lines beside them.
4. **Validators and your `pull_checks`** run on the copy.
5. **The person** reads the summary and approves; `agentloom exchange apply RUN` writes a new branch. New rules and new
   knowledge are proposals that the person accepts one by one.

`--without-models` runs everything except the reading. The summary then says that no model looked at the changes.

## What it costs

| Situation | Models | Cost |
|---|---|---|
| First push of a bundle | worker, reviewer, reader | the full price |
| Nothing changed | none | $0 |
| A paragraph changed | worker and reviewer, for that paragraph | a small part |
| Something accepted no longer passes the checks | the worker repairs it, and a check is added for next time | a small part |
| Pull of what you sent up yourself | none | $0 |

`.agentloom/exchange/<bundle>.json` holds the accepted text of each block, the checks learned from findings and the quiz.
Keep it in git. Everything is reviewed in full again after ten runs, when the reviewer model changes and when the
instructions to the models change; `--full` asks for it.

## Deciding about a file yourself

```bash
agentloom resolve <file> --use upstream   # take the upstream version; refused when git does not have yours
agentloom resolve <file> --use mine       # keep yours; you are asked again when upstream changes
```
