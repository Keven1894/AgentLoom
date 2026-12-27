# Module 1: 15-Minute Quickstart

**Who this is for:** End users, domain practitioners, agent builders, and developers trying AgentLoom for the first time.  
**What you need:** Python **3.11+** and **Git**. No database server, no cloud account, and no API key.

Choose one of two paths:
- **Path A (Fastest tour):** Clone the pre-built [agentloom-reference-instance](https://github.com/Keven1894/agentloom-reference-instance) and reach your first checkpoint in ~15 minutes.
- **Path B (Your own new agent):** Create a fresh instance from scratch in one command with `agentloom init`.

![AgentLoom 15-minute quickstart workflow from install to first governed run](assets/diagrams/m1-quickstart-flow.png)

---

## Path A — Clone the Reference Instance (~15 Minutes)

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/Keven1894/agentloom-reference-instance.git
cd agentloom-reference-instance
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**macOS / Linux:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

> **Warning:** Do **not** run `pip install agentloom` — that PyPI name belongs to an unrelated project. `requirements.txt` installs AgentLoom and `agentloom-runtime` from their official GitHub release archives.

### 2. Initialize the local SQLite session store

The reference instance stores Layer 0 working-session memory in a git-ignored local SQLite file (`.agentloom/local.db`).

**Windows (PowerShell):**

```powershell
Copy-Item .env.example .env
.venv\Scripts\agentloom-session init
```

**macOS / Linux:**

```bash
cp .env.example .env
.venv/bin/agentloom-session init
```

Expected output includes `applied: 1`.

### 3. Run the instance health check

```bash
# Windows: .venv\Scripts\agentloom doctor
.venv/bin/agentloom doctor
```

Expected: every check prints `[ok  ]`, including:
- `PASS — all 8 Tier-A validator(s) succeeded.`
- `Checked ... skill file(s) ... 0 violation(s).`
- `session store: up to date`

*(On AgentLoom 3.6.0+, `doctor` automatically downloads and SHA-256-verifies the recorded `co-agenticOS` domain pack into your local cache if it is not cached yet. Pass `--offline` on air-gapped machines.)*

### 4. Record your agent's first checkpoint

```bash
# Windows: replace .venv/bin/ with .venv\Scripts\
.venv/bin/agentloom-session resume
.venv/bin/agentloom-session checkpoint --next "Read AGENTS.md, then add my first domain skill"
.venv/bin/agentloom-session resume
```

What happens:
1. The first `resume` reports `No previous session found for this identity. Starting fresh.`
2. `checkpoint` writes a concise resume pointer into `.agentloom/local.db`.
3. The second `resume` prints that pointer under `NEXT ACTION` — the exact handoff your coding agent will read on its next session.

### 5. Open the local workbench in your browser

```bash
# Windows: .venv\Scripts\agentloom ui
.venv/bin/agentloom ui
```

Your browser opens **http://127.0.0.1:8760** showing the knowledge graph, skills, governance docs, and the session you just checkpointed. Press `Ctrl+C` in the terminal to stop it.

---

## Path B — Create Your Own New Instance in One Command

If you want to start your own project repository right away:

### 1. Create a folder and install AgentLoom with runtime support

```bash
mkdir my-lab-agent && cd my-lab-agent
git init
python -m venv .venv
```

Install the current release archive (check the [Releases page](https://github.com/Keven1894/AgentLoom/releases) for the latest tag):

```bash
# Windows: replace .venv/bin/python with .venv\Scripts\python
.venv/bin/python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v3.12.0.tar.gz"
```

### 2. Initialize the instance (with optional domain packs)

```bash
# Minimal instance (no domain pack):
.venv/bin/agentloom init --name "My Lab Agent"

# Or include one or more co-agenticOS domain packs (auto-downloaded and hash-verified):
.venv/bin/agentloom init --name "My Lab Agent" --pack general --pack gis
```

Available domain packs in `co-agenticOS v1.3.0`: `general`, `gis`, `digital-libraries`, `scientific-visualization`.

In one step, `agentloom init` creates:
- All 7 knowledge-graph files under `agents/knowledge-graphs/` (`builder-*`, `domain-*`, `master-graph.json`);
- `.agentloom/instance.json` and `.agentloom/hostrules.json`;
- `agents/AGENT_BOOTSTRAP.md` and generated editor rule files (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/agentloom-bootstrap.mdc`);
- The 5 general builder skills (`code-quality-check`, `git-workflow`, `benchmark-llm-providers`, `share-skill`, `exchange-with-upstream`) plus any chosen domain pack's governance docs and skills;
- `.env` + `.agentloom/local.db` initialized with a first checkpoint;
- A full validation run (KG schemas, 8 Tier-A validators, and skill contract checks).

> **Tip:** To pick different editors at init time, pass `--hosts agents-md,claude-code,cursor,cline,copilot,windsurf`. To skip network downloads on an offline machine, pass `--offline --co-agenticos /path/to/co-agenticOS`.

---

## Your First Session with a Coding Agent (IDE)

Once your folder is initialized, open it in your editor. The default init writes three rule files, which between them cover **Claude Code** (`CLAUDE.md`), **Cursor** (`.cursor/rules/agentloom-bootstrap.mdc`), and **Antigravity**, **Codex** and most other current editors (`AGENTS.md`). **Cline**, **Copilot** and **Windsurf** need their own file (`--hosts`), and **Gemini CLI** needs one setting: see [Which editors load the bootstrap rule](../guides/editor-compatibility.md).

1. Your editor loads its rule file, and the rule tells the agent to run `agentloom-session resume` first. To check that on your machine, open a fresh session and type only `hi`: the agent should run `agentloom-session resume` before it answers ([the one-minute test](../guides/editor-compatibility.md#3-check-it-in-a-minute)).
2. If it did not, or to be sure, start by saying:
   > *"Follow the bootstrap instructions in `AGENTS.md`: resume our session, check the instance with `agentloom doctor`, and tell me what our next action is."*
3. Ask the agent to propose your first domain knowledge node (for example, a unit convention or data rule for your project):
   > *"Propose a domain knowledge node documenting our project's coordinate reference system using `python -m agentloom.kg.propose_node`."*
4. Open `agentloom ui` → **Proposals** to inspect the proposal, copy the accept command, and run it in your terminal.
5. Before ending the session, ask the agent to save a checkpoint:
   > *"Write a Layer 0 checkpoint with our next action."*

For a timed, step-by-step Cursor walkthrough, see [First run with Cursor](https://github.com/Keven1894/agentloom-reference-instance/blob/main/docs/first-run-with-cursor.md) in the reference instance.

---

## Where to Go Next

- **Prefer a browser over an IDE?** Continue to [Module 2: Using the Local Workbench](02-workbench.md).
- **Ready to build graphs, share skills, or run upgrades?** Read [Module 3: Building & Governing Your Agent](03-building-and-governing.md).
- **Working with colleagues, or on several computers through a team server?** Read [Module 8: Working as a Team](08-working-as-a-team.md).
- **Working across multiple machines or tuning retrieval?** Read [Module 4: Working Sessions & Four-Tier Retrieval](04-memory-and-retrieval.md).
- **Hit an install or `doctor` error?** Jump to [Module 7: Troubleshooting](07-reference-and-troubleshooting.md#3-troubleshooting--self-diagnosis).
