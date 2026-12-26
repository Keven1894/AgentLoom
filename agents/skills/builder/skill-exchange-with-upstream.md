---
name: exchange-with-upstream
description: Send a skill this instance grew up to the public framework, or take in what is new there - run agentloom exchange, show the person the summary, act only after their yes. Use whenever the person says a skill should go to AgentLoom or co-agenticOS, asks "is there anything new upstream?", or an upgrade reports a conflict or a file of the same name.
metadata:
  id: skill:builder:exchange-with-upstream
  category: knowledge-propagation
  status: development
  audience: both
  code: agentloom exchange
---

# Skill: Exchange with Upstream

Part of AgentLoom's general skill set. Commands, settings and costs are in the
[skill-exchange guide](https://github.com/Keven1894/AgentLoom/blob/main/docs/guides/skill-exchange.md).

## Purpose

A useful skill leaves the instance it grew in without taking anything private with it, and comes back to every instance
without overwriting what people changed. The commands do the work and the checks. You choose the command, show the
person the result, and wait.

## Who does what

| Step | Done by |
|---|---|
| Collect, replace private names, check, install in an empty instance, keep records, stop at the money limit | Code |
| Rewrite for the public | A model |
| Look for leaks, lost rules and hidden instructions | A model of another vendor |
| Let it out, or let it in | The person |

You are neither the worker nor the reviewer. Do not rewrite the files of a run by hand: the yes is for exactly the
content the person saw.

## Sending a skill up

1. **Is it listed?** The bundle is in `.agentloom/exchange.json`: the skill with its rule and its knowledge, its pack and
   its class. If it is not there, propose the entry and let the person confirm the class. A skill without code that runs
   is not ready to go.
2. **Prepare**: `agentloom exchange push <name>`. If it stops on private content, show the lines. The person decides
   whether to add a replacement to the private terms file or to change the source.
3. **Show `summary.md`** of the run: what becomes public, what was left out, open points, cost. Wait for a yes.
   "Not settled" means the models did not agree: say so first.
4. **After the yes**: `agentloom-workflow approve <run> --by "<name>"`, then `agentloom exchange publish <run>`. It opens
   a pull request. Merging it and making a release are two more questions.
5. **Commit** `.agentloom/exchange/<name>.json`. The next run is cheap because of it.

## Taking upstream changes in

1. **What is new?** `agentloom news`. It changes nothing.
2. **Try it**: `agentloom exchange pull`, with `--co-agenticos-version vX.Y.Z`, `--add <skill>` or `--add-pack <pack>` for
   what the person wants. It works in a temporary copy. Without model keys, use `--without-models`; then the person
   reads the changes, and you point out every rule among them.
3. **Show the summary**: which files change, which rules, what is left for the person to decide. Wait for a yes.
4. **After the yes**: `agentloom-workflow approve <run> --by "<name>"`, then `agentloom exchange apply <run>`. The changes
   are on a new branch; merge it the way this repository is normally merged.
5. **New rules and knowledge** are proposals. The person accepts each one.

## Common mistakes

- Recording a yes the person did not give to this summary. Every new run needs its own.
- Calling a run that stopped "passed". No answer, an error and a reached limit all mean no.
- Choosing `--use upstream` for a file the person improved after it went up. Push the improvement first.

## Gates and evidence

- **Human gate**: a named person approves each run; the merge and the release are asked separately.
- **Exact checks** (may block): private content, links, ids, commands, the quiz, an installation in an empty instance.
- **Evidence**: `agentloom-workflow show <run> --full` prints everything each model received and answered.
