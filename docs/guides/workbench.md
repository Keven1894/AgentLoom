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

## Panels

| Panel | Shows | Reads |
|---|---|---|
| Overview | Instance, framework versions (recorded and installed), editors, packs, every declared graph, managed-file state; validators on a button | `.agentloom/instance.json`, the graphs, `agentloom upgrade --check` |
| Knowledge graph | Graph and table views of every declared graph, filters, each node's links; `#graph/<id>` and `#table/<id>` links | Graph files named by the manifest |
| Proposals | Pending proposals with their justification and the commands to dry-run, accept or reject | `<kg dir>/proposals/` |
| Timeline | Every UPDATE_LOG, newest first | `<kg dir>/proposals/UPDATE_LOG_*.md` |
| Skills | Each skill file and each skill node without a file: role, category, status, pack metadata, pointer files, and its contract problems (S1–S8) | The skill registry and `agentloom.skills validate` |
| Plans | Plans with date, status and lifecycle; the plan itself on the right | `plan_registry.json` in the plans folder if present, otherwise the Markdown files under it |
| Evaluations | The evaluations README (the registry) and every report under the folder | The evaluations folder |
| Docs | Every Markdown file under the docs folders, installed governance packs first | The docs folders |

Links between documents open inside the workbench. Images are shown from the
instance. Other files (code, data) are named but not opened.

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
- The hand-written user-manual pages some instances carried.
