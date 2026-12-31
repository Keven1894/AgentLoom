# Module 7: Evaluation, Citation, Troubleshooting & CLI Reference

**Who this is for:** Evaluators, paper authors, and every user looking up a command or diagnosing a `doctor` warning.

---

## 1. Evidence & Evaluation Labels (Quick Guide)

Public AgentLoom documents and domain packs attach explicit evidence labels so readers can distinguish established patterns from single-instance hypotheses:

| Axis | Scale | Meaning |
|---|---|---|
| **Binding strength** | `B0` → `B3` | `B0`: single reference instance only (hypothesis); `B1`: sibling agents in one deployment; `B2`: separate instance by the same team; `B3`: verified against an external independent protocol or party. |
| **Portability** | `P0` → `P2` | `P0`: one domain; `P1`: piloted in a second domain; `P2`: adopted across multiple domains. |
| **Evaluation maturity** | `E0` → `E4` | `E0`: anecdote; `E1`: ad-hoc manual check; `E2`: pre-registered contract with hard gates and validated grader; `E3`: repeated runs with uncertainty / calibrated labels; `E4`: independent replication. |
| **Label provenance** | `GOLD`, `CALIBRATED`, `UNCALIBRATED` | `GOLD`: deterministic or verified ground truth; `CALIBRATED`: human-agreement checked; `UNCALIBRATED`: LLM-only or single-annotator (may inform, never promote a change). |

To see a complete production case study with honest limits (*"two frameworks, one wired"*), read [`docs/case-studies/envistor.md`](../case-studies/envistor.md). *(A dedicated evaluation toolkit chapter will be added here in Wave 3 / Phase C3 once an E3 study closes.)*

---

## 2. Citing AgentLoom in Publications

Every AgentLoom release is archived on Zenodo with a persistent DOI. Rather than looking up version DOIs manually, let `agentloom cite` generate citations matching the exact versions and domain packs your instance actually uses.

### Using the CLI

Run from inside your instance folder (or pass `--root`):

```bash
agentloom cite                     # BibTeX entries (default)
agentloom cite --format apa        # APA reference list
agentloom cite --format methods    # Ready-to-paste Methods sentence
```

What `agentloom cite` includes automatically:
- **AgentLoom** at your installed version (with its version DOI, or the concept DOI `10.5281/zenodo.17561540` if a brand-new release DOI is not yet in the shipped table);
- **agentloom-runtime** at your installed (or manifest-recorded) version (concept DOI `10.5281/zenodo.24698894`);
- **co-agenticOS** at the release version of each installed domain pack (concept DOI `10.5281/zenodo.24815413`).

### Using the Workbench (No Terminal Needed)

Open `agentloom ui` → **Overview** → click **Copy Citation** (BibTeX / APA / Methods). Both the CLI and the workbench call the same generator (`agentloom.cite.for_instance`), so their output is always identical.

### Concept DOIs (Always Resolve to the Latest Release)

| Repository | Concept DOI (All Versions) |
|---|---|
| **AgentLoom** | [`10.5281/zenodo.17561540`](https://doi.org/10.5281/zenodo.17561540) |
| **agentloom-runtime** | [`10.5281/zenodo.24698894`](https://doi.org/10.5281/zenodo.24698894) |
| **co-agenticOS** | [`10.5281/zenodo.24815413`](https://doi.org/10.5281/zenodo.24815413) |

Each repository also ships a machine-readable `CITATION.cff` file (GitHub renders it via the **Cite this repository** button). Check each repository's `LICENSE` file for current usage terms.

---

## 3. Troubleshooting & Self-Diagnosis

Start every diagnosis with the two built-in health checks:

```bash
agentloom doctor               # instance manifest, versions, packs, graphs, validators, skills
agentloom-session doctor       # Layer 0 store, .env resolution, migrations, identity, embeddings;
                               # with a team server: whether it takes this computer's work
```

![AgentLoom doctor diagnostic triage decision flow](assets/diagrams/m7-doctor-triage.png)

### Common Issues & Fixes

| Symptom | Likely Cause | Fix |
|---|---|---|
| `agentloom` command is missing features or behaves strangely | Accidentally ran `pip install agentloom` (installs an unrelated PyPI package) or an editable install points at a stale clone | Uninstall `agentloom` (`pip uninstall -y agentloom`), then reinstall from the official GitHub release archive (`agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/vX.Y.Z.tar.gz`). Check package path with `agentloom-session doctor`. |
| `error: the session store has no schema yet (table agent_sessions is missing)` | Freshly cloned repository where `.agentloom/local.db` is git-ignored; `resume` ran before `init` | Copy `.env.example` to `.env`, then run `agentloom-session init` once. |
| `error: no agent id` | `.env` is missing `AGENTLOOM_AGENT_ID` | Add `AGENTLOOM_AGENT_ID=<your-instance-id>` to `.env` (matching `instance.id` in `.agentloom/instance.json`). |
| `agentloom doctor` prints `[warn] framework versions ...` | Installed `AgentLoom` or `agentloom-runtime` is newer than `.agentloom/instance.json` | Run `agentloom upgrade --check` to preview changes, then `agentloom upgrade` to update managed files and record the new version. |
| `agentloom upgrade` writes `<file>.agentloom-new` | You customized a framework-managed file and a newer framework version also changed it | Diff `<file>` against `<file>.agentloom-new`, merge the changes you want, delete the `.agentloom-new` file, and re-run `agentloom doctor`. When the merge is done, run `agentloom resolve <file>` (or settle it at once with `--use upstream` or `--use mine`): `doctor` keeps warning and `upgrade` keeps rewriting the side file until you do. |
| The agent answers your first message without running `agentloom-session resume` | The editor did not load the rule file (Claude Code reads `CLAUDE.md`, not `AGENTS.md`), or it is over the editor's size limit | See [Which editors load the bootstrap rule](../guides/editor-compatibility.md#4-if-the-agent-did-not-resume) |
| `[warn] packs ... not checked` | Machine is offline or `--offline` was passed and the pack tag is not in the local cache | Run `agentloom doctor` while online (downloads and verifies the pack into cache), or pass `--co-agenticos /path/to/co-agenticOS`. |
| `agentloom ui` Transcripts panel returns `409` | Instance uses the local SQLite store (which stores sessions/checkpoints, not transcript archives) | Expected on SQLite. Switch to MySQL or a Session Service (`agentloom-session migrate-store`) when you need archived transcript search. |
| `workspace key` warns `local:` in `agentloom-session doctor` | Repository has no `git remote origin`, so sessions cannot match across machines | Add a git remote (`git remote add origin <url>`). |
| Archive search returns plausible but lower-quality results | `OPENAI_API_KEY` is missing at query time, silently downgrading hybrid search to lexical-only | Put `OPENAI_API_KEY` in the runtime environment or `.env` and verify with `agentloom-session doctor`. |
| PowerShell refuses `.venv\Scripts\Activate.ps1` | Windows default script execution policy | Run `Set-ExecutionPolicy -Scope Process Bypass`, or call `.venv\Scripts\agentloom` directly without activating. |
| Windows: accented letters or other scripts are garbled when you pipe or store our output in PowerShell | Our commands write UTF-8 into pipes, as coding assistants expect; Windows PowerShell reads them in the encoding of the country | Run `[Console]::OutputEncoding = [Text.Encoding]::UTF8` in that window first. |
| `agentloom kg sync` refused `(stale)` | Another machine synced newer work that this clone has not pulled | `git pull`, then sync again. Use `--force` only when you know the store should go back to this clone's knowledge. |
| `[FAIL] team service ... token refused` | `AGENTLOOM_MCP_TOKEN` in `.env` is missing, revoked or for another service | Ask the owner for a new token; put it in `.env`. |
| Multiple instances interfere with each other | `AGENTLOOM_REPO_ROOT`, `AGENTLOOM_AGENT_ID`, or `DATABASE_URL` is set in global OS environment variables | Remove those variables from your global shell/system profile so each instance reads its own `.env`. |

---

## 4. CLI & Configuration Quick Reference

### `agentloom` (Instance Lifecycle & Workbench)

| Command | Purpose |
|---|---|
| `agentloom init [DIR] --name "..." [--pack gis] [--hosts ...]` | Create a new instance, install packs, initialize SQLite Layer 0, and run all validators |
| `agentloom adopt [--write] [--id ...] [--name ...]` | Generate `.agentloom/instance.json` for an existing repository |
| `agentloom show` | Print resolved instance root, manifest path, and graph file mappings |
| `agentloom doctor [--offline] [--co-agenticos PATH]` | Run full instance health check (manifest, versions, packs, managed files, session store, validators, skills) |
| `agentloom upgrade [--check] [--co-agenticos-version vX.Y.Z]` | Update framework-managed files non-destructively (`--check` exits 1 on drift for CI) |
| `agentloom upgrade --add SKILL` / `--add-pack PACK` | Install a built-in skill or a domain pack in an existing instance |
| `agentloom news` | List newer releases, built-in skills this instance lacks, and files that differ; changes nothing |
| `agentloom exchange push BUNDLE` / `publish` / `pull` / `apply` | Send a skill up to co-agenticOS, or try and take over upstream changes ([guide](../guides/skill-exchange.md)) |
| `agentloom ui [--port 8760] [--no-browser]` | Launch the local, read-only browser workbench on `127.0.0.1` |
| `agentloom cite [--format bibtex\|apa\|methods]` | Output citations for AgentLoom, runtime, and installed domain packs |
| `agentloom init ... --team-of OWNER [--service-url URL]` / `agentloom kg join --owner OWNER` | Make the instance a partner in a team of instances ([guide](../guides/team-of-instances.md)) |
| `agentloom kg sync [--dry-run] [--force]` | Publish `agents/` at `HEAD` to the team store (exit 3 when refused: dirty, unpushed, stale) |
| `agentloom kg search "<query>" [--top-k N] [--json]` | Search this instance's knowledge plus what others shared with it |
| `agentloom kg read ITEM [--from MEMBER] [--kind KIND] [--json]` | Print one item whole: this instance's own, or one that is shared with it |
| `python3 scripts/enroll_device.py --device NAME` / `--list` / `--revoke NAME` | Register this computer with the team server by an emailed code, list your computers, stop one |

### `agentloom-team` & `agentloom-team-server` (from `agentloom-runtime`)

| Command | Purpose |
|---|---|
| `agentloom-team check` / `seen KEY...` | Everything new in every conversation, and who waits on whom; mark it after the person was told |
| `agentloom-team notify --to ID --title T --context C --summary S` / `reply MESSAGE_ID --context C --summary S` | Write to a colleague, answer: the complete hand-off goes to their agent, then a short email to them |
| `agentloom-team resend` / `directory` | Send the emails that did not go out; list the team |
| `agentloom-team share give ITEM --to person:<id>` / `"group:<name>"` / `company` `[--yes]` | Show what would be shared; with `--yes`, share it |
| `agentloom-team share take` / `private` / `list` / `group-create` / `log` | Take back, make private, see shares and groups, see the record |
| `agentloom-team-server install` / `check` / `member` / `backup` / `restore` / `upgrade` | On the server, as root: set it up and look after it ([Module 9](09-run-a-team-server.md)) |

### `agentloom-skills` (Skill Contract & Sharing)

| Command | Purpose |
|---|---|
| `agentloom-skills validate` | Check invariants S1–S8 across all skill files and graphs |
| `agentloom-skills sync [--check]` | Regenerate graph node contract fields and IDE pointer files from frontmatter |
| `agentloom-skills quiz check <skill-id>` | Verify a skill's quiz facts appear literally in the skill text |
| `agentloom-skills export <skill-id> --version X.Y.Z --out DIR` | Export a scanned, self-contained skill package and log it in the distribution ledger |
| `agentloom-skills install <pkg-dir> --accepted-by "Name"` | Install a shared skill package with named human acceptance |
| `agentloom-skills quiz questions <skill-id>` | Display quiz questions for the receiving agent to answer via retrieval |
| `agentloom-skills receipt <skill-id> --answers FILE --answered-by AGENT` | Grade answers deterministically (hashed facts) and write a receipt |
| `agentloom-skills ledger record <receipt.json>` / `ledger list [--stale]` | Record a recipient's receipt or list outdated recipients |
| `agentloom-skills uninstall <skill-id>` | Remove a shared skill and write an uninstall receipt |

### `agentloom-session` & `agentloom-hostrules` (from `agentloom-runtime`)

| Command | Purpose |
|---|---|
| `agentloom-session init [--group session\|core\|service\|all]` | Apply checksummed schema migrations (SQLite or MySQL) |
| `agentloom-session doctor` | Diagnose package path, `.env`, DB connectivity, migrations, identity, and embeddings; with a team server, ask it whether it takes this computer's work |
| `agentloom-session resume [--lane NAME]` | Recover the latest checkpoint, open plan, and working-tree state |
| `agentloom-session checkpoint --next "..." [--plan PATH] [--decision "..."]` | Save a terse resume point for the next session |
| `agentloom-session park [--lane NAME]` | Mark a finished work stream as parked so it stops appearing active |
| `agentloom-session open --lane NAME --title "..."` / `--fork-from ID` | Open a parallel lane or fork a session on host switch |
| `agentloom-session tree` / `list` | View session lineage DAG or all open lanes |
| `agentloom-session archive --all` / `index --all` / `search "..."` / `replay --ref ID --around N` | Archive, index, search, and replay conversations (MySQL / Session Service) |
| `agentloom-session migrate-store --to mysql://...` | Promote local SQLite session history to MySQL |
| `agentloom-hostrules sync` / `check [--diff]` | Generate per-IDE rule files from one canonical bootstrap source |
| `agentloom-server --tools mod:TOOLS --audience NAME [--mode observe\|enforce]` | Run an authenticated MCP-over-HTTP tool service |

### Key Instance Files

| Path | Owned By | In Git? | Purpose |
|---|---|---|---|
| `.agentloom/instance.json` | Instance (updated by `init`/`upgrade`) | Yes | Declares instance ID, framework versions, graphs, packs, workbench config, and managed-file hashes |
| `.agentloom/hostrules.json` | Instance | Yes | Maps bootstrap source sections to per-editor rule files |
| `.agentloom/local.db` | Runtime (SQLite) | **No** (git-ignored) | Local Layer 0 session store and optional local KG index |
| `.env` | Local machine | **No** (git-ignored) | Machine-local agent ID, DB/Session Service settings, and tokens |
| `agents/knowledge-graphs/*.json` | Instance | Yes | 3-Track knowledge graphs (grown via propose–review–accept) |
| `agents/skills/**/*.md` | Instance / Managed | Yes | Canonical skill procedures (frontmatter = source of truth) |
