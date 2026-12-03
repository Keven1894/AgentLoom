---
name: share-skill
description: Share one skill with another agent as a recorded package, or install one shared with you - export with a checked quiz, install only with a named person's acceptance, answer the quiz through your own retrieval, send the receipt back, record it in the ledger. Use whenever a skill should move between instances, and whenever someone hands you a skill package.
metadata:
  id: skill:builder:share-skill
  category: knowledge-propagation
  status: development
  audience: both
---

# Skill: Share a Skill

Part of AgentLoom's general skill set. It is channel C1 of the
[knowledge-propagation lifecycle](https://github.com/Keven1894/AgentLoom/blob/main/docs/builder/protocols/knowledge-propagation-lifecycle.md);
the commands are described in the
[skill-sharing guide](https://github.com/Keven1894/AgentLoom/blob/main/docs/guides/skill-sharing.md).

## Purpose

Move one skill to another agent so that it is **absorbed, not just copied**: the receiving agent can
find it and read it correctly, a named person on the receiving side accepted it, and the sharing side
knows who holds which version. A share is complete only when the sharer's ledger row exists and the
quiz is passed.

## Sharing side

1. **Check the skill is shareable**: general enough for the other agent, and free of machine paths,
   behaviors, credentials and links into this repository (`export` refuses these; give `--link-base`
   only if this repository is public).
2. **Write the quiz** in `.agentloom/quizzes/<skill name>.json`: three to five questions, each with one
   to three short **facts copied literally from the skill** (a number, a name, a command, a threshold).
   A question must not contain its own answer.
3. **Have a second agent check the questions** without showing it the facts: it reads only the
   questions and the skill, and says whether each question can be answered from the skill alone and
   has one right answer. Record its name as `checked_by`. Then run
   `agentloom-skills quiz check <skill id>`.
4. **Export**: `agentloom-skills export <skill id> --version X.Y.Z --out <folder>`. The export is
   recorded in `.agentloom/distribution-ledger.json`; commit it.
5. **Send** the package folder (git, an archive, or a message with the files). The facts travel hashed.
6. **When the receipt comes back**: `agentloom-skills ledger record <receipt>`; commit the ledger. A
   failed quiz stays recorded; help diagnose it (below).

## Receiving side

1. **Show the person the package**: what the skill does, where it comes from, its version. Install
   only when that person accepts:
   `agentloom-skills install <folder> --accepted-by "<their name>"`.
2. **Answer the quiz through your own retrieval**, as you would for real work: list the questions
   with `agentloom-skills quiz questions <skill id>`, find the answers in the installed skill the way
   you normally find knowledge, and write them numbered in a file. Do not open
   `.agentloom/packages/`; the answers are not there anyway.
3. **Grade**: `agentloom-skills receipt <skill id> --answers <file> --answered-by "<your name>"`.
4. **Send the receipt** (`.agentloom/receipts/…`) back to the sharer; commit the manifest and receipt.

## When the quiz fails

Name the cause for each failed question before changing anything:

| Cause | Fix |
|---|---|
| **Not retrievable**: the agent did not find the skill | Fix the retrieval (sync the graph, the skill's description, the host pointer), then answer again |
| **Retrieved but misread** | Re-read and answer again; if the same misreading recurs, the text is the problem |
| **The skill text is unclear** | The sharer fixes the skill, exports a new version, and the share starts again |

## Gates

- **Installing needs a named person's acceptance** on the receiving side; an agent never accepts for
  itself.
- **Exporting from a private repository** shares its text: the person responsible for the skill
  decides that it may leave.

## Never

- Never put the facts into the questions, and never let the answering agent see the quiz file.
- Never edit a package after export: install refuses a changed file. Raise the version instead.
- Never share credentials, behaviors or private paths, even when `export` would not catch them.

## Status

- **Generality**: general (any instance that shares skills).
- **Status line**: *the commands ship in AgentLoom 3.5.0; the procedure around them (the second-agent
  check, diagnosing a failed quiz) is followed by agents, not enforced by tooling.*
