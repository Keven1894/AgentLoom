---
name: git-workflow
description: Run everyday Git work safely - branch, commit with clear messages, keep the branch current, open a pull request - following the team's conventions and never rewriting shared history. Use for any change that will be committed, and whenever a person asks to save, share or publish work in a repository.
metadata:
  id: skill:builder:git-workflow
  category: software-engineering
  status: development
  audience: both
---

# Skill: Git Workflow

Part of the **software-engineering pack** of AgentLoom's general skill set.

## Purpose

Let a person who does not use Git day to day still keep a clean, reviewable history: one branch per
piece of work, small commits that say why, and changes that reach the main line only through review.

## Procedure

1. **Start**: check the state (`git status`). If on the default branch, create a working branch first.
   Bring the branch up to date with the main line before starting.
2. **Commit** small, related changes together. Message: a short summary line, then why the change
   was made. Use the team's convention (for example conventional commits: `type(scope): summary`).
   Stage named files; review the staged diff before committing.
3. **Before pushing**: run the [code quality check](skill-code-quality-check.md); pull and resolve
   conflicts locally.
4. **Share** through a pull request with a description of what changed, why, how it was checked, and
   what the reviewer should look at.
5. **After review**: the reviewer merges. Delete the working branch once merged.

## Gates

- **Commit and push only when the person asks.** Pushing to a shared or public repository and opening
  a pull request are outward-facing: confirm first unless the person has already said to proceed.
- **Merging into the main line** is the reviewer's act, not the agent's.

## Never

- Never force-push to a shared branch or rewrite published history.
- Never skip hooks (`--no-verify`) or signing.
- Never commit credentials, `.env` files, local databases or backups; if one was committed, stop and
  tell the person (removing it from history is their decision).
- Never stage other people's uncommitted work you did not make.
- When showing a remote URL, mask any credential embedded in it.

## Status

- **Generality**: general; the framework owner confirmed it belongs to the software-engineering pack
  (2026-11-30).
- **Status line**: *a manual procedure in the reference deployment; the rules above are enforced by
  agent instructions, not by tooling.*
- Renamed from `git-workflow-automation` in the reference deployment: nothing here is automated yet.
