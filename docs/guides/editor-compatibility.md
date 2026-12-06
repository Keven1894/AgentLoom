# Which editors load the bootstrap rule

An AgentLoom instance starts every session with one rule: run `agentloom-session resume`, so the
agent knows where the last session stopped. That only works if the editor loads the rule file. This
page says which file each editor reads, what AgentLoom generates for it, and how to check in a minute
that it worked on your machine.

**Short answer.** The default `agentloom init` writes three files: `AGENTS.md`, `CLAUDE.md` and a Cursor
rule. Between them they cover Claude Code, Cursor, Antigravity, Codex and most other current editors.
Cline, Copilot and Windsurf have their own file (`--hosts`), and Gemini CLI and Aider need a one-line
setting. The table says which, and how each statement was checked.

## 1. Editor by editor

How a row was checked: **measured** (we ran it, on the date given), **official** (the vendor's own
documentation, read on 2026-12-06), **list** (the community list at [agents.md](https://agents.md),
which names the tools that read `AGENTS.md`), **not checked**.

| Editor | Reads | AgentLoom host (`--hosts`) | Checked | Notes |
|---|---|---|---|---|
| **Claude Code** (command line and extension) | `CLAUDE.md` | `claude-code` (default) | **measured** | Claude Code CLI 2.1.210 did **not** load `AGENTS.md`: a fresh agent in a repository with only `AGENTS.md` named just its own memory index as loaded instructions. With `CLAUDE.md` it did. |
| **Cursor** | `.cursor/rules/*.mdc` (rules with `alwaysApply: true` go into every chat); `AGENTS.md` too | `cursor` (default) | **official** | A Cursor forum thread (version 3.1.15) reports `AGENTS.md` not being injected and a staff reply calling it a bug, so the rule file is the safe target. |
| **Antigravity** | `AGENTS.md` or `GEMINI.md` in the workspace folder and its parents up to the repository root; `.agents/rules/` (legacy `.agent/rules/`); global files under `~/.gemini/` | `agents-md` (default) | **official** | Rules marked `always_on` are put in the system prompt on every turn. A single rule file over **24,000 bytes** is truncated. Rules in folders *below* the workspace folder are not loaded. Not run by us. |
| **Gemini CLI** | `GEMINI.md`; reads `AGENTS.md` only if told to | add a manifest row with path `GEMINI.md`, or set `context.fileName` | **official** | In `.gemini/settings.json`: `{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}`. Do not generate `GEMINI.md` as well if the same folder is also opened in Antigravity, unless you want the text twice. |
| **Codex, Zed, Warp, JetBrains Junie, Amp, Roo Code, Kilo Code, Jules, Devin, Factory, Augment, goose, opencode** | `AGENTS.md` | `agents-md` (default) | **list** | Not run by us. |
| **GitHub Copilot** (coding agent, VS Code) | `AGENTS.md`; also `.github/copilot-instructions.md` | `copilot` for the second file | **list** | |
| **Windsurf** | `.windsurf/rules/`; `AGENTS.md` | `windsurf` | **list** | One third-party guide gives limits of 6,000 characters per rule file and 12,000 in total; we did not confirm them. |
| **Cline** | `.clinerules/` | `cline` | not checked whether it also reads `AGENTS.md` | |
| **Aider** | nothing by default | none | **list** | Add `read: AGENTS.md` to `.aider.conf.yml`. |
| Kiro and anything else | | | **not checked** | Add a row to `.agentloom/hostrules.json` (section 5). |

## 2. What to pick

| You use | `--hosts` |
|---|---|
| Claude Code, Cursor, Antigravity, Codex, Zed, Copilot in VS Code | the default, `agents-md,claude-code,cursor` |
| the above and Cline | `agents-md,claude-code,cursor,cline` |
| the above and Windsurf or the Copilot instructions file | add `windsurf` or `copilot` |
| Gemini CLI | the default, plus the `context.fileName` setting above |

Every host file is generated from one source, `agents/AGENT_BOOTSTRAP.md`. Edit that file, run
`agentloom-hostrules sync`, and `agentloom-hostrules check` (or `agentloom doctor`) tells you if a copy
has drifted. Never edit a generated file by hand.

Keep the bootstrap short. The one `agentloom init` writes is under 3 KB; the biggest limit we found is
Antigravity's 24,000 bytes per file, and a long rule file also costs context on every turn.

## 3. Check it in a minute

Open a **fresh** session in your editor and type only `hi`. A correct setup makes the agent run
`agentloom-session resume` before it answers, then tell you who it is, where the last session stopped
and anything that needs your attention.

To test Claude Code without opening it, from the instance folder:

```bash
claude -p "hi" --allowedTools "Bash(agentloom-session resume:*)" --no-session-persistence --output-format stream-json --verbose
```

The first tool call in the output should be `agentloom-session resume`. A different first action, or none,
means the rule did not load or was not followed. Run it a few times: an agent's behaviour is not
deterministic, and a single success is not a guarantee.

Two things we measured while building this, so you know what to expect:

- **A greeting is not a task.** With the rule "run `agentloom-session resume` first", a fresh Claude Code
  agent answered "hi" without running anything. After the rule said that the first action comes
  **before the first reply, a greeting included**, five of five "hi" runs started with `resume`.
- **A missing `PATH` is survivable.** With the instance's virtual environment off `PATH`, the agent's
  first call was still `resume`, and it then found the environment's copy of the command itself.

## 4. If the agent did not resume

| Symptom | Likely cause | Fix |
|---|---|---|
| Claude Code answers without running anything | No `CLAUDE.md` (it does not read `AGENTS.md`) | `agentloom-hostrules sync` with `claude-code` in the manifest |
| Cursor answers without running anything | The `.mdc` file is missing, or its front matter lost `alwaysApply: true` | Regenerate with `agentloom-hostrules sync` |
| Antigravity or Gemini CLI answers without running anything | The rule file is in a subfolder, or over the size limit, or (Gemini CLI) `AGENTS.md` is not listed in `context.fileName` | Put it in the workspace root; check the size; set `context.fileName` |
| The agent runs `resume` and it fails | The command is not found, or `.env` is missing on this machine | Activate the virtual environment, or copy `.env.example` to `.env`; `agentloom-session doctor` names the cause |
| It resumes but does not say who it is | The bootstrap has no "Who you are" section | Add one to `agents/AGENT_BOOTSTRAP.md` and sync |

## 5. Adding an editor

A host is one row in `.agentloom/hostrules.json`: a path, and optional front matter. No code is needed.
See [Host Rule Projection](../builder/architecture/host-rule-projection.md).

```json
{ "path": "GEMINI.md", "note": "Gemini CLI" }
```

Run `agentloom-hostrules sync`, then the one-minute test above.

## Sources

- Antigravity, rules: <https://www.antigravity.google/docs/rules?tab=ide> (read 2026-12-06)
- Gemini CLI, `GEMINI.md` and `context.fileName`: <https://google-gemini.github.io/gemini-cli/docs/cli/gemini-md.html> (read 2026-12-06)
- AGENTS.md and the tools that read it: <https://agents.md> (read 2026-12-06)
- Cursor, rules: <https://cursor.com/docs/context/rules>; the `AGENTS.md` injection report: <https://forum.cursor.com/t/agents-md-not-automatically-injected/158448>
- Claude Code reading `CLAUDE.md` and not `AGENTS.md`: measured with Claude Code 2.1.210 on 2026-12-06 (the runs are described in section 3).
