# The workbench (`agentloom ui`)

The workbench is a local, read-only page for one AgentLoom instance. Run it from
the instance (or pass `--root`):

```bash
agentloom ui                 # opens http://127.0.0.1:8760
agentloom ui --no-browser    # print the address only
agentloom ui --port 8770     # another port
```

It reads the instance's files each time you open a panel, so it shows edits
without a restart. The Docs list is the exception: it is built once and has a
**Refresh list** button.

## A first look

On a new instance (`agentloom init`), the graph shows the root nodes and the
general skills. An agent then proposes the first domain fact:

```bash
python -m agentloom.kg.propose_node --type knowledge --slug streamflow-units --target-role domain \
  --justification "Gauges report cubic feet per second; the models expect cubic metres per second." \
  --source-context "first domain fact"
```

**Proposals** shows it with its justification and the commands to decide it:

![The Proposals panel with one pending proposal and its dry-run, accept and reject commands](../assets/figures/workbench-proposals.png)

After you run the accept command in a terminal, the node is in **Knowledge
graph**. Fill colour is the track and the border is the role; selecting a node
shows its links:

![The Knowledge graph panel with an accepted node selected and its details on the right](../assets/figures/workbench-knowledge-graph.png)

## Panels

| Panel | Shows | Reads |
|---|---|---|
| Overview | Instance, framework versions (recorded and installed), editors, packs, **Cite** (BibTeX, APA and a Methods sentence, each with a Copy button), every declared graph, managed-file state; validators on a button | `.agentloom/instance.json`, the graphs, `agentloom upgrade --check`, the DOI table in `agentloom.cite` |
| Knowledge graph | Graph and table views of every declared graph, filters, each node's links; `#graph/<id>` and `#table/<id>` links | Graph files named by the manifest |
| Proposals | Pending proposals with their justification and the commands to dry-run, accept or reject | `<kg dir>/proposals/` |
| Timeline | Every UPDATE_LOG, newest first | `<kg dir>/proposals/UPDATE_LOG_*.md` |
| Skills | Each skill file and each skill node without a file: role, category, status, pack metadata, pointer files, and its contract problems (S1–S8) | The skill registry and `agentloom.skills validate` |
| Plans | Plans with date, status and lifecycle; the plan itself on the right | `plan_registry.json` in the plans folder if present, otherwise the Markdown files under it |
| Evaluations | The evaluations README (the registry) and every report under the folder | The evaluations folder |
| Docs | Every Markdown file under the docs folders, installed governance packs first | The docs folders |
| Sessions | The resume pack an agent sees, other open lanes, every session of this agent in this workspace (forks nested), and per session its checkpoints, decisions, lineage and machines; fork, park and checkpoint commands to copy | The session store (agentloom-runtime) |
| Transcripts | Archived conversations, paged, with tool calls folded; lexical search that opens a conversation at the hit | The transcript archive (MySQL or a session service) |
| Operations | My messages (and a message with its replies), my tasks, my projects, my team | The instance's MCP service, read by the workbench with the instance's token (see below) |

Links between documents open inside the workbench. Images are shown from the
instance. Other files (code, data) are named but not opened.

## Session memory

The Sessions and Transcripts panels need agentloom-runtime
(`pip install agentloom[runtime]`). They read the store the instance already uses,
configured in its `.env` exactly as for `agentloom-session`:

| Store | Sessions | Transcripts and search |
|---|---|---|
| Local SQLite (`agentloom init`) | Yes | No: the archive needs MySQL; the panel says so |
| MySQL (`AGENTLOOM_DB_*`) | Yes | Yes |
| Session service (`AGENTLOOM_SESSION_URL` and a token) | Yes | Yes, when the service runs on MySQL |
| None configured | The panel explains how to set one up | — |

They show only this instance's agent (`AGENTLOOM_AGENT_ID`) in this checkout's
workspace (or the workspace pinned by `AGENTLOOM_WORKSPACE`), even on a database
shared by many agents. Opening them never creates a store, never records a machine
as active, and never calls an embedding service: search is word-based.

### Participation modes, routing status, and cropped views

- **Session modes (`active` / `incognito` / `dormant`)**: the workbench enforces
  `AGENTLOOM_SESSION_MODE` and `AGENTLOOM_SWITCH_FILE` before opening any store
  or calling a remote session service. Unknown or malformed settings fail closed
  to `dormant`, in which case `/api/sessions`, `/api/transcripts`,
  `/api/archive/search`, and `/api/session-status` make zero store or service
  requests.
- **Read-only status (`/api/session-status`)**: reports the effective session
  mode, cropped workspace-routing explanation for the current instance root only
  (when a routing registry is present), store availability, and cropped
  checkpoint capabilities without exposing other registered instances.
- **Cropped read-only view (`?view=cropped` or the Full / Cropped toggle)**:
  reuses the same read-only session payloads with private host/IDE hints, live
  machine lists, `dev/<id>` device lane identifiers, operator IDs, internal
  token IDs, working-tree summaries, and free-text resume/checkpoint/decision
  notes removed. Hosted portals, login channels, and domain allowlists stay
  outside the local workbench core.

## Operations (mode C)

The Operations panel shows the operational state an instance's service keeps: your
messages, tasks, projects and team. The workbench reads it **server-side**. It calls
the service's MCP tools with a token taken from its own environment, and the page only
ever talks to the workbench.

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

- **The token never reaches the browser.** It is read from the variable `token_env` names,
  sent as `Authorization: Bearer`, and kept out of every response. It is never written to
  `instance.json`.
- **Read-only.** A panel may call only a tool the service announces as read-only
  (`readOnlyHint` in `tools/list`). Any other tool, or an unannotated one, is refused and
  never called.
- **Who sees what is the service's decision**, made from the token. An agentloom-runtime
  service (`agentloom_runtime.service`, 0.6.0) gives an operator token everything and a
  worker token its own records.
- `{agent}` in an argument is replaced by the value of `agent_env`; `{id}` by the item
  opened. Panels without a mapping show "not configured". If the service is down or the
  token is missing, the panel says so and the rest of the workbench is unaffected.

## Configuration

Defaults fit an `agentloom init` instance. To change them, add a `workbench` key
to `.agentloom/instance.json`; every field is optional:

```json
"workbench": {
  "plans_dir": "docs/plan",
  "evaluations_dir": "docs/evaluations",
  "docs_dirs": ["docs"],
  "title": "Field Station"
}
```

`title` replaces the instance name in the header. agentloom-runtime ignores this
key.

## Safety

The workbench shows plans, graphs and documents without asking anyone to log in,
so it is limited to this machine:

- It listens on `127.0.0.1` only; `agentloom ui --host 0.0.0.0` is refused.
- It answers only requests addressed to `127.0.0.1`, `localhost` or `[::1]` at its
  port, so a web page that points its own domain at your machine is refused.
- Other web sites cannot read its data or trigger the validators. It sends no
  CORS headers, and its API needs a header that only its own page sends.
- It only reads. Every route is GET. Accepting a proposal or fixing a skill is a
  command you copy and run.
- It opens files only inside the configured folders (and Markdown at the instance
  root). A path with `..`, a hidden folder, or a link that leads outside is
  refused. It never opens `.env` or `.agentloom/`.
- The page loads nothing from the network. Rendered Markdown is sanitized, and
  images are served so that they cannot run scripts.

## Replaces

- The KG dashboard on port 8000 (`agentloom.dashboard.app`, `make dashboard`).
  Both still start the workbench for one minor release, with a deprecation warning.
- The runtime's session viewer (`agentloom-session ui`, port 8766), which the
  Sessions and Transcripts panels cover.
- The hand-written user-manual pages some instances carried.
