# Module 2: Using the Local Workbench (`agentloom ui`)

**Who this is for:** End users, agent builders, and especially **PIs, team leads, and reviewers** who want to inspect an agent's knowledge, proposals, skills, sessions, and operational state in a browser **without opening an IDE**.

---

## 1. Launching the Workbench

Run `agentloom ui` inside any AgentLoom instance folder (or pass `--root`):

```bash
agentloom ui                     # opens http://127.0.0.1:8760
agentloom ui --port 8770         # use another local port
agentloom ui --no-browser        # print the URL without opening a browser
agentloom ui --root /path/to/repo
```

### Why it is safe by design

The workbench is intentionally **local-only and read-only**:
- **Loopback only:** It binds to `127.0.0.1` (refusing `--host 0.0.0.0`) and checks the `Host` header to block DNS rebinding.
- **Zero off-site network requests:** All front-end assets (`cytoscape`, `marked`, `DOMPurify`) are vendored inside the package; strict CSP headers (`default-src 'self'`) prevent external script execution.
- **Strict file boundaries:** Documents are served through `PathGuard` inside configured folders only — it never opens `.env`, `.agentloom/`, or paths outside the repository.
- **Read-only governance:** Every route is `GET`. Mutations (accepting a proposal, parking a lane, running an upgrade) are shown as **copyable CLI commands** so every state change stays auditable and deliberate.

Files are read fresh on every panel load, so edits made in your editor or terminal appear immediately without restarting `agentloom ui` (the **Docs** index has a **Refresh list** button).

---

## 2. Progressive Modes — Panels Light Up Automatically

The workbench adapts to what your instance has configured, so it works immediately after `git clone` with zero database setup:

```mermaid
flowchart LR
    Browser["Local Browser (Offline vendored JS, CSP 'self')"] -->|"GET + X-AgentLoom-Workbench"| WB["agentloom ui (127.0.0.1:8760)"]
    WB -->|"Mode A: PathGuard (Zero DB)"| Files["Repo Files: KG, Proposals, Skills, Plans, Docs"]
    WB -->|"Mode B: Read-Only Runtime"| L0["Layer 0: SQLite / MySQL / Session Service"]
    WB -->|"Mode C: Bearer Token (Server-Side, readOnlyHint=true)"| MCP["Instance MCP Service (Messages, Tasks, Projects, Team)"]
```

| Mode | Requirement | Panels Enabled |
|---|---|---|
| **Mode A — Repo Files** | Any AgentLoom repository (zero DB) | **Overview**, **Knowledge graph** (Graph & Table), **Proposals**, **Timeline**, **Skills**, **Plans**, **Evaluations**, **Docs** |
| **Mode B — Working Sessions** | `agentloom-runtime` + Layer 0 store (`.env`) | **Sessions** (SQLite, MySQL, or Session Service) and **Transcripts** (MySQL or Session Service) |
| **Mode C — Operations** | `workbench.operational` in `.agentloom/instance.json` + service token in env | **Operations** (Messages, Tasks, Projects, Team read server-side from your MCP service) |

---

## 3. Panel-by-Panel Tour

### Mode A: Authoring, Knowledge & Governance Panels

#### Overview
Your starting dashboard for the instance:
- Instance identity, recorded vs. installed framework versions (`AgentLoom`, `agentloom-runtime`), active editors (`hosts`), and installed `co-agenticOS` domain packs.
- Managed-file drift summary (runs `agentloom upgrade --check` without touching files).
- **On-demand Checks button:** runs KG schema/integrity, 8 Tier-A validators, and skill contract checks live.
- **Copy Citation:** generates exact BibTeX, APA, or Methods citations for the framework versions and packs this instance uses (identical to `agentloom cite`).

#### Knowledge Graph (Graph & Table Views)
- Interactive Cytoscape graph across all declared graphs, color-coded by track (Skills, Knowledge, Behaviors) and bordered by role (Builder vs. Domain).
- Filter by role, track, type, or search text; click any node to inspect its description, links, and source file.
- Switch to **Table** view for quick sorting and deep-linking (`#graph/<id>` and `#table/<id>`).

![The Knowledge graph panel with an accepted node selected and its details on the right](../assets/figures/workbench-knowledge-graph.png)

#### Proposals & Timeline
- **Proposals** lists every pending JSON proposal under `<kg dir>/proposals/` together with its justification, matched `UPDATE_LOG`, and one-click copyable commands for `--dry-run`, accept, and `--reject`.
- **Timeline** displays all `UPDATE_LOG_*.md` records in reverse chronological order so reviewers can audit how the agent's knowledge evolved.

![The Proposals panel with one pending proposal and its dry-run, accept and reject commands](../assets/figures/workbench-proposals.png)

#### Skills
- Lists every skill file and any orphan graph node: role, category, status, installed pack metadata, host pointer files, and exact **S1–S8 contract violations** (if any).
- Click a skill to read its rendered Markdown body right inside the workbench.

#### Plans, Evaluations & Docs
- **Plans:** Reads `plan_registry.json` (if present) or scans Markdown files under `docs/plan/`, showing date, status, and lifecycle (`todo`, `completed`, etc.).
- **Evaluations:** Displays `docs/evaluations/README.md` (the registry) and lets you browse individual evaluation reports.
- **Docs:** Lists every Markdown document under configured `docs_dirs` (installed governance packs first), renders images safely, and opens relative links inside the workbench — including this User Manual.

---

### Mode B: Sessions & Transcripts Panels

When `agentloom-runtime` is installed and `.env` configures Layer 0:
- **Sessions:** Shows the exact resume pack an agent sees at startup, all other open lanes, and every session for this agent and workspace (with forks nested as a tree), checkpoints, decisions, and copyable `checkpoint` / `park` / `open --fork-from` commands.
- **Transcripts:** Pages archived conversations with collapsible tool calls and lexical search that jumps straight to the matching turn.
  - *Note:* Local SQLite stores support **Sessions** cleanly and show a clear notice on **Transcripts** (archiving and full-text transcript search require MySQL or a Session Service).
  - Opening these panels is strictly read-only: it never creates a missing `.agentloom/local.db`, never marks your machine as active, and never calls an external embedding API.

---

### Mode C: Operations Panel (Connected to a Running MCP Service)

If your instance connects to a deployed MCP service (such as a team coordinator agent), add a `workbench.operational` block to `.agentloom/instance.json`:

```json
"workbench": {
  "operational": {
    "url": "http://127.0.0.1:8765/mcp",
    "token_env": "MY_AGENT_TOKEN",
    "agent_env": "MY_AGENT_NAME",
    "panels": {
      "messages": {"tool": "messages/list", "args": {"caller": "{agent}", "limit": 50}},
      "message":  {"tool": "messages/get", "args": {"message_id": "{id}", "caller": "{agent}"}},
      "tasks":    {"tool": "tasks/my_tasks", "args": {"user_id": "user-1"}},
      "projects": {"tool": "projects/list"},
      "team":     {"tool": "teams/members/list", "args": {"team_id": "team-1"}}
    }
  }
}
```

Security guarantees built into Mode C:
1. **Token stays server-side:** `token_env` names an environment variable (never stored in `instance.json`). The workbench sends it as `Authorization: Bearer` server-side and scrubs the token from every response before anything reaches the browser.
2. **Read-only tool enforcement:** Before calling any tool, the workbench checks `tools/list` and refuses any tool that does not declare `readOnlyHint: true`.
3. **Fault isolation:** If the MCP service is down or the token is unset, only the Operations tab shows an unavailable notice; Modes A and B keep working normally.

---

## 4. Customizing Workbench Paths

Every setting under `workbench` in `.agentloom/instance.json` is optional:

```json
"workbench": {
  "title": "Field Station Agent",
  "plans_dir": "docs/plan",
  "evaluations_dir": "docs/evaluations",
  "docs_dirs": ["docs"]
}
```

---

## 5. Quick Workflow for PIs & Non-Developer Reviewers

If you supervise an agent or a team and do not want to use an IDE:
1. Pull the latest repository changes (or ask a team member to run `agentloom ui` locally).
2. Open **Overview** → click **Run checks** to confirm the instance is healthy (`0 violations`).
3. Open **Proposals** → read pending knowledge changes and their justifications; copy the `accept` or `reject` command (or approve the corresponding GitHub/Gitea PR).
4. Open **Skills** and **Docs** → inspect installed domain packs and governance rules.
5. Open **Operations** (if configured) → review open messages, tasks, and team progress.
6. When writing a paper, click **Copy Citation** on **Overview** to grab the exact BibTeX and Methods sentence.

For full technical details on workbench security headers and routes, see the [Workbench Guide](../guides/workbench.md).
