# Set up {name} on a new computer

Follow this when you cloned `{id}` onto a computer that has not run it before, when `.venv` or
`agentloom-session` is missing, or when `agentloom-session resume` fails. An AI coding assistant
opened in this folder can run every step. It asks before it installs anything outside this
folder (Python, `uv`).

## Quick check

The preflight uses only the Python standard library, changes nothing, and never prints a `.env`
value, so it runs before anything is installed:

```bash
python3 scripts/check_setup.py        # macOS / Linux
py -3 scripts/check_setup.py          # Windows
```

Exit code `0`: ready, run `agentloom-session resume`. Exit code `1`: it names the step below that
is missing. Run it again after each fix.

## Step 1: Python 3.11 or newer, or `uv`

```bash
uv --version
python3 --version        # Windows: py -3 --version
```

If neither `uv` nor Python 3.11+ is there, ask the person first, then install one:
macOS `brew install uv`, Windows `winget install astral-sh.uv` (or install Python 3.12 from python.org).

## Step 2: create `.venv` and install AgentLoom {agentloom_version}

Install **from the release archive, never `pip install agentloom`**: that name on PyPI belongs to
an unrelated project. Inside this folder:

```bash
# macOS / Linux
python3 -m venv .venv
.venv/bin/python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v{agentloom_version}.tar.gz"

# Windows (PowerShell)
py -3 -m venv .venv
.venv\Scripts\python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v{agentloom_version}.tar.gz"
```

With `uv` (it can fetch Python 3.12 for you):

```bash
# macOS / Linux
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v{agentloom_version}.tar.gz"

# Windows (PowerShell)
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v{agentloom_version}.tar.gz"
```

The version to install is the one recorded in `.agentloom/instance.json` (`framework.agentloom`);
`agentloom doctor` warns when the installed one differs.

## Step 3: put `.env` in place

<!-- agentloom:team:begin -->
This instance is a partner in the team of `{owner}`. If its server registers computers by email (a
server installed with `agentloom-team-server` does), this one command writes `.env`:

```bash
python3 scripts/enroll_device.py --device <a short name for this computer>     # Windows: py -3 ...
```

It emails you a code; type it in, or tell it to the assistant, which finishes with `--code`. Each
computer has its own access, so a lost one is ended without touching the others (`--revoke <name>`).
Then go to step 4. The rest of this step is for a service without it: put the token `{owner}` sent
you after `AGENTLOOM_MCP_TOKEN=` (the service URL is in `.agentloom/instance.json`).

<!-- agentloom:team:end -->
`.env` is never committed. Copy `.env.example` to `.env` and fill it in, or save the `.env` the
person who runs your session service sent you. Keys, by what this instance does:

- `AGENTLOOM_AGENT_ID={id}` always.
- A session service (resume from any computer): `AGENTLOOM_SESSION_URL` and `AGENTLOOM_SESSION_TOKEN`
  (starts with `als_`).
- Or your own MySQL: `AGENTLOOM_DB_DRIVER=mysql`, `AGENTLOOM_DB_HOST`, `AGENTLOOM_DB_NAME`,
  `AGENTLOOM_DB_USER`, `AGENTLOOM_DB_PASSWORD`.
- Or `AGENTLOOM_DB_DRIVER=sqlite`: a local SQLite store. Its memory stays on this computer. Name one
  of the three stores; with none set the runtime assumes MySQL and `resume` fails.

Never paste a token into chat, a note, or a commit. A variable exported in your shell beats `.env`;
the preflight warns when one differs.

## Step 4: check, then resume

```bash
# macOS / Linux                         # Windows (PowerShell)
.venv/bin/agentloom doctor              # .venv\Scripts\agentloom doctor
.venv/bin/agentloom-session resume      # .venv\Scripts\agentloom-session resume
```

`resume` prints the instance, the operator and the workspace key, then where the last session
stopped. "No previous session" is a normal first result. On a brand-new local SQLite store it
says the schema is missing: run `agentloom-session init` once, then `resume` again. (A session
service or a shared MySQL already has its schema.)

## When it goes wrong

- **A tunnel or 403 error reaching the service**: your editor's shell sandbox blocks the network.
  Run the command with network access enabled.
- **401 from the service**: `.env` is not in the repository root, or this computer's access is wrong,
  revoked or over. Register it again with `scripts/enroll_device.py` if this instance has that file,
  else ask the person who issued the token.
- **`resume` shows the wrong agent or workspace**: open the instance's own folder in the editor, and
  check for `AGENTLOOM_*` variables exported in your shell (the preflight lists them).
- **Two computers working at once**: give each stream of work its own lane
  (`agentloom-session resume --lane <name>`), and `git pull --ff-only` before you edit the graphs.
