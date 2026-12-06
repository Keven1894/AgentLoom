# Module 3: Building & Governing Your Agent

**Who this is for:** Agent builders and knowledge stewards maintaining an AgentLoom instance (little or no Python required).

---

## 1. Instance Anatomy & `.agentloom/instance.json`

Every AgentLoom instance is described by a single manifest at `.agentloom/instance.json` (schema: [`src/agentloom/schemas/instance.schema.json`](../../src/agentloom/schemas/instance.schema.json)). Both `AgentLoom` and `agentloom-runtime` walk up from your current directory to locate it, so CLI tools automatically operate on *your* instance.

### Managed vs. Instance-Owned Files

| Ownership | Examples | How `agentloom upgrade` Treats Them |
|---|---|---|
| **Framework-managed** | `agents/AGENT_BOOTSTRAP.md`, `.env.example`, the 4 general builder skills, installed domain-pack files, generated IDE rule files (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/...`) | Tracked by normalized SHA-256 hash in `managed_files`. Updated automatically if unedited; preserved if edited. |
| **Instance-owned** | `agents/knowledge-graphs/*.json`, your custom skills, `docs/`, `docs/plan/`, `.agentloom/hostrules.json`, `.env` | Created once (by `init`) and **never overwritten** by framework upgrades. |

### Adopting an Existing Repository

If you already have a repository with `agents/knowledge-graphs/` from an earlier template, generate its manifest without changing any other file:

```bash
agentloom adopt            # preview the manifest JSON
agentloom adopt --write    # write .agentloom/instance.json
agentloom show             # verify resolved root, manifest, and graph mappings
```

`adopt` automatically records legacy graph filenames (for example `domain-behaviors.json`) and absent graphs (`null`), so validators and `agentloom ui` work immediately without renaming files.

---

## 2. Growing the 3-Track Knowledge Graph

AgentLoom stores durable agent knowledge in six JSON graphs split by **role** (*Builder* vs. *Domain*) and **track** (*Skills*, *Knowledge*, *Behaviors*), indexed by `master-graph.json`.

**Golden rule:** Never hand-edit graph JSON files directly to add knowledge. Use the **Propose → Review → Accept** loop so every durable fact has a justification and an audit trail.

![Propose-review flow](../assets/propose-review-flow.svg)

### Step-by-step loop

1. **Propose a node** (usually run by your coding agent):
   ```bash
   python -m agentloom.kg.propose_node \
     --type knowledge \
     --slug crs-standard \
     --target-role domain \
     --justification "All spatial layers in this project must be reprojected to EPSG:4326 before export." \
     --source-context "Team data standard decided in kickoff"
   ```
   This writes a timestamped proposal JSON and a matching `UPDATE_LOG_*.md` into `agents/knowledge-graphs/proposals/`.
2. **Review in the Workbench**: Open `agentloom ui` → **Proposals**, read the justification and update log, and copy the dry-run or accept command.
3. **Accept or reject (human gate)**:
   ```bash
   python -m agentloom.kg.accept_proposal --proposal <filename>.json --dry-run
   python -m agentloom.kg.accept_proposal --proposal <filename>.json
   # Or reject with a recorded reason:
   python -m agentloom.kg.accept_proposal --proposal <filename>.json --reject "Out of scope for this instance"
   ```
4. **Validate**:
   ```bash
   agentloom-kg-validate    # JSON schema + referential integrity
   agentloom-validate       # 8 Tier-A executable governance validators
   ```

Deep dive: [Propose–Review Protocol](../builder/protocols/propose-review-protocol.md) · [Governance Tiers](../builder/governance/governance-tiers.md).

---

## 3. Authoring Skills Under the Skill Contract

In AgentLoom, a **skill** is a reusable, executable procedure stored as a Markdown file under `agents/skills/` with a YAML frontmatter contract (invariants **S1–S8**).

### Minimal skill template

```markdown
---
name: validate-csv-schema
description: Validate incoming CSV files against the project column schema before ingestion.
metadata:
  id: skill:domain:validate-csv-schema
  category: data-quality
  status: draft
  audience: domain
  cursor_activation: 'true'
---

# Validate CSV Schema

## When to use
...

## Steps
1. ...
```

### Syncing and validating (never hand-edit IDE pointers)

After creating or editing any skill Markdown file:

```bash
agentloom-skills sync        # updates graph node contract fields + IDE pointer files
agentloom-skills validate    # checks invariants S1-S8 (must report 0 violations)
```

In CI, run `agentloom-skills sync --check` to catch forgotten syncs before merging.

Deep dive: [Skill Contract Specification](../builder/concepts/skill-contract.md).

---

## 4. Sharing Skills Between Agents (Channel C1)

Copying skill files over chat or git causes silent drift. `agentloom-skills` turns skill transfer into an audited, verified package flow:

```mermaid
sequenceDiagram
    participant S as Sharing Instance
    participant H as Human Acceptor
    participant R as Receiving Instance
    S->>S: Write quiz & run "agentloom-skills quiz check"
    S->>H: "agentloom-skills export" (scans leaks, hashes quiz facts)
    H->>R: "agentloom-skills install --accepted-by Name"
    R->>R: "quiz questions" -> Agent answers via its own retrieval
    R->>S: "agentloom-skills receipt" (deterministic exact grading)
    S->>S: "agentloom-skills ledger record" (share complete)
```

### On the sharing instance

1. **Write a short comprehension quiz** in `.agentloom/quizzes/<skill-name>.json` (3–5 questions, each with 1–3 literal facts copied from the skill; have a second agent check the questions without seeing the facts):
   ```bash
   agentloom-skills quiz check skill:domain:validate-csv-schema
   ```
2. **Export the package**:
   ```bash
   agentloom-skills export skill:domain:validate-csv-schema --version 1.0.0 --out ../outbox
   ```
   `export` **refuses** packages containing machine-local paths (Windows drive paths, `/home/...`, or UNC shares), broken relative links leaving the package, instance-specific behavior references, credential-shaped strings, or an invalid quiz. Facts are hashed (SHA-256) inside the package so the receiving agent cannot read answers from the file.
3. **Record the returning receipt** and track stale recipients:
   ```bash
   agentloom-skills ledger record validate-csv-schema-1.0.0.json
   agentloom-skills ledger list
   agentloom-skills ledger list --stale
   ```

### On the receiving instance

1. **Install with named human acceptance**:
   ```bash
   agentloom-skills install ../inbox/validate-csv-schema --accepted-by "Dana Reviewer"
   ```
   If the sharer uses a different ID scheme (for example `skill:development:x` vs. `skill:builder:x`), `install` maps it to a valid local ID automatically while preserving `source_id` for receipts and ledgers.
2. **Have the receiving agent answer the quiz through its own retrieval**:
   ```bash
   agentloom-skills quiz questions skill:domain:validate-csv-schema
   ```
   Save numbered answers (`1. ...`) to `answers.md`.
3. **Grade deterministically and generate the receipt**:
   ```bash
   agentloom-skills receipt skill:domain:validate-csv-schema --answers answers.md --answered-by my-agent
   ```
   Send `.agentloom/receipts/validate-csv-schema-1.0.0.json` back to the sharer.

To remove a shared skill cleanly and emit an uninstall receipt, run `agentloom-skills uninstall <skill-id>`.

Deep dive: [Sharing a Skill Between Agents](../guides/skill-sharing.md) · [Knowledge Propagation Lifecycle](../builder/protocols/knowledge-propagation-lifecycle.md).

---

## 5. Non-Destructive Upgrades & Multi-IDE Rule Projection

### Upgrading when a new AgentLoom or pack release arrives

1. Upgrade the installed package in your instance's `.venv`:
   ```bash
   .venv/bin/python -m pip install -U "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/vX.Y.Z.tar.gz"
   ```
2. Preview what would change without modifying any file:
   ```bash
   agentloom upgrade --check
   ```
3. Apply the upgrade:
   ```bash
   agentloom upgrade
   # Or move installed domain packs to a newer co-agenticOS tag:
   agentloom upgrade --co-agenticos-version vX.Y.Z
   ```

**How local edits stay safe (3-way hash rule):**

```mermaid
flowchart TD
    F["Managed file during agentloom upgrade"] --> Q1{"Matches recorded base hash?"}
    Q1 -->|"Yes (unedited)"| Q2{"Upstream version changed?"}
    Q2 -->|"No"| OK1["Unchanged"]
    Q2 -->|"Yes"| UPD["Updated cleanly & hash refreshed"]
    Q1 -->|"No (locally edited)"| Q3{"Upstream version changed?"}
    Q3 -->|"No"| OK2["Kept untouched (local edit preserved)"]
    Q3 -->|"Yes"| CONF["Conflict: keep local file + write file.agentloom-new"]
```

- Unedited managed file + upstream changed → **updated cleanly**.
- Edited managed file + upstream unchanged → **kept untouched**.
- Edited managed file + upstream also changed → **never overwritten**; the new framework version is written beside it as `<file>.agentloom-new` so you can diff and merge at your own pace.

### Keeping editor rule files in sync (`agentloom-hostrules`)

Edit your single canonical bootstrap file (`agents/AGENT_BOOTSTRAP.md`) and project it to every configured IDE:

```bash
agentloom-hostrules sync
agentloom-hostrules check --diff    # CI gate for drifted rule files
```

Adding a new editor target (Cursor, Claude Code, Cline, Copilot, Windsurf, `AGENTS.md`) is a single entry in `.agentloom/hostrules.json` — no Python code required.

Deep dive: [Host Rule Projection](../builder/architecture/host-rule-projection.md).
