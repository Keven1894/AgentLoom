---
name: code-quality-check
description: Check code before it is committed - lint, format, type-check, a basic security scan and the test suite - and explain every finding in plain words. Use before every commit that changes code, and when CI reports a lint, type or test failure.
metadata:
  id: skill:builder:code-quality-check
  category: software-engineering
  status: development
  audience: both
---

# Skill: Code Quality Check

Part of the **software-engineering pack** of AgentLoom's general skill set: every AgentLoom agent
is trained in it, so that people without software training can build products with the agent.

## Purpose

Catch the problems a reviewer would otherwise catch (style, types, obvious security mistakes,
broken tests) before they reach a commit, and tell the person what each one means.

## When to use

- Before every commit that changes code.
- When CI fails on lint, formatting, types or tests.
- **Not** as a replacement for review of what the code does; this checks how it is written.

## Procedure

1. **Find the project's own tools first.** Read the configuration that already exists
   (`pyproject.toml`, `setup.cfg`, `package.json`, `Makefile`, pre-commit config). Use the project's
   linters and settings; do not impose new ones.
2. **Format**, then **lint** (for Python, for example `ruff format` and `ruff check`, or `black` and
   `flake8`; for JavaScript, `prettier` and `eslint`). Apply automatic fixes only for formatting and
   for lint rules the tool marks as safe.
3. **Type-check** if the project uses types (`mypy`, `pyright`, `tsc`).
4. **Security scan** of the changed files: no credentials, tokens or private hosts in code or
   configuration; dependency audit if the project has one (`pip-audit`, `npm audit`).
5. **Run the tests** that cover the change, then the full suite if it is fast.
6. **Report** in plain words: what failed, why it matters, what was fixed automatically, and what
   needs a decision.

## Checks

- **Exact** (may block the commit): test failures, type errors, a credential pattern in the diff,
  formatter differences.
- **Judgment** (report, do not block): style warnings the project has not made errors, complexity
  hints.

## Never

- Never disable a rule, a test or a hook to make the check pass. If a rule is wrong for the project,
  say so and let the person decide.
- Never commit on the person's behalf unless asked.

## Status

- **Generality**: general (screened 2026-11-30; confirmed as part of the software-engineering pack by
  the framework owner).
- **Status line**: *a manual procedure in the reference deployment; not yet automated as one command.*
