# Module 6: Developer API & Production Operations Handbook

**Who this is for:**
- **Part A (Developers):** Python engineers integrating `agentloom-runtime`, building authenticated MCP tools, or writing custom validators and IDE readers.
- **Part B (Deployment / DevOps / Security Engineers):** Operators hosting shared MySQL databases, `agentloom-session-service`, multi-instance masters/followers, or network-exposed MCP/GAS endpoints.

---

## Part A — Developer Handbook

### 1. `agentloom_runtime` Module Map

Install `agentloom-runtime` (via `agentloom[runtime]` or directly from its GitHub release archive) to access these framework-neutral Python modules:

| Module | What It Provides |
|---|---|
| `agentloom_runtime.config` | Unified configuration resolution (process env → `AGENTLOOM_ENV_FILE` → nearest `.env`) |
| `agentloom_runtime.db` | MySQL 8+ and SQLite connection adapter, dialect helpers, checksummed migration runner |
| `agentloom_runtime.session` | Layer 0 checkpoints, lanes, fork guard, transcript archive/locator, `migrate-store`, Session Service |
| `agentloom_runtime.hostrules` | Single-source multi-IDE rule projection (`sync`, `check --diff`, link rebasing) |
| `agentloom_runtime.kg` | `search_kg()`, `format_for_prompt()`, and one-way file → DB `kg.sync.rebuild` / `validate` |
| `agentloom_runtime.memory` | In-process embedding indexes (`kg_index`, `plan_index`, `message_index`, `docshare_index`), DB watermark sync, Tier 2/3 writers (`plan_sync`, `message_sync`, `chunking`) |
| `agentloom_runtime.retrieval` | `StoreCatalog`, caller policy, bounded parallel `map_stores`, RRF `merge_items`, `rerank`, `deep` cascade + OpenAI/Anthropic readers |
| `agentloom_runtime.execution` | `RoleResolver` and `EffectGate` (master/follower outbound effect gating) |
| `agentloom_runtime.service` | Hashed `als_` caller tokens (`auth`), effect & caller-class policy (`policy`), MCP-over-HTTP server (`mcp_http`, `agentloom-server`) |
| `agentloom_runtime.fair` & `quality` | FAIR metadata compliance scoring and KG JSON Schema / health validators |

### 2. Building an Authenticated MCP Tool Service (`agentloom_runtime.service`)

Before exposing agent tools over a network, every call needs three checks: **who is calling**, **what effect the tool has**, and **an audit record**.

```mermaid
flowchart TD
    Req["HTTP POST /mcp (Bearer als_... or anonymous)"] --> Auth["service.auth: SHA-256 token lookup"]
    Auth -->|"Invalid token"| R401["HTTP 401 (reason in audit only)"]
    Auth -->|"Valid / Anonymous"| Pol["service.policy: Caller Class x Tool Effect + per_person"]
    Pol -->|"Denied in observe"| Obs["Log would_deny -> continue to EffectGate"]
    Pol -->|"Denied in enforce"| R403["Refuse before handler runs"]
    Pol -->|"Allowed"| Gate["execution.EffectGate: Master vs Follower"]
    Obs --> Gate
    Gate -->|"Follower + write/external"| RGate["Refused (enforced in both modes)"]
    Gate -->|"Master or read-only"| Run["Execute tool handler + record audit row"]
```

1. Declare each tool with its effect (`read` | `write` | `external`) and whether it returns per-person data (`per_person=True`):
   ```python
   from agentloom_runtime.service import Tool

   def list_notes(args, principal):
       # Scope per-person reads to principal.agent
       return {"notes": get_notes_for(principal.agent)}

   TOOLS = [
       Tool(
           name="notes/list",
           description="List the caller's own notes.",
           effect="read",
           per_person=True,
           handler=list_notes,
       ),
   ]
   ```
   `tools/list` automatically derives MCP `readOnlyHint` from each tool's declared `effect` (which `agentloom ui` Mode C checks before calling any tool).
2. Initialize the service auth tables and start the HTTP server in **observe** mode first:
   ```bash
   agentloom-session init --group service
   agentloom-server --tools mypkg.tools:TOOLS --audience my-agent --mode observe --host 127.0.0.1 --port 8790
   ```
3. Once audit logs confirm every legitimate client presents a valid token, switch `--mode enforce`.

### 3. Adding Effect Gating (`RoleResolver` & `EffectGate`)

When multiple instances share one database (for example a production server plus a developer's local checkout), gate outbound side effects (email, webhooks, external writes) so only the registered master executes them:

- `RoleResolver` resolves the active role (`MASTER` vs. `FOLLOWER`) from your instance registry and supports forced-down-only overrides (a follower can never promote itself via an env flag).
- `EffectGate` refuses mutating/external handlers *before* the handler runs — even in `observe` mode, effect gating always enforces.

### 4. Extending Governance & Host Support

- **Custom Tier-A Validator:** Add a Python validator under `src/agentloom/validators/` paired with a Tier-A behavior node in `builder-behaviors-graph.json`. See the [Validator Authoring Guide](../builder/concepts/validator-authoring-guide.md).
- **New IDE Transcript Reader:** Subclass `agentloom_runtime.session.readers.base` following the host-adapter contract (read-only access, credential redaction before write, never mutate the editor's private chat store).

---

## Part B — Deployment & Security Operations

### 1. Promoting Local SQLite to MySQL 8+

When a single-user instance grows into a multi-machine or team deployment:

```bash
# 1. Configure AGENTLOOM_DB_* (or DATABASE_URL) pointing to MySQL 8+
# 2. Apply schema migrations (idempotent, checksummed in agentloom_schema_history)
agentloom-session init --group session        # Layer 0 only
agentloom-session init --group core           # Operational tables + KG embeddings
agentloom-session init --group service        # Hashed caller tokens + audit log
# Or all groups at once:
agentloom-session init --group all

# 3. Copy existing local SQLite session history into MySQL
agentloom-session migrate-store --to "mysql://user:pass@db-host:3306/app_db"
```

Verify with `agentloom-session init --status` and `agentloom-session doctor`.

### 2. Hosting `agentloom-session-service`

For teams, avoid distributing MySQL credentials to every workstation. Run `agentloom-session-service` centrally behind TLS and a reverse proxy:
- Bind the application process to `127.0.0.1` behind HTTPS (Apache/Nginx/Coolify).
- Issue per-operator tokens (`als_<id>_<secret>`, stored SHA-256 hashed only) with `agentloom-session-admin`.
- Restrict network access to campus LAN / VPN ranges and give the service a dedicated least-privilege MySQL account.
- Clients connect with only `AGENTLOOM_SESSION_URL` and `AGENTLOOM_SESSION_TOKEN` in their `.env`.

### 3. Production Security Checklist

Before exposing any AgentLoom service on a LAN or public network:

1. **Never bind an unauthenticated UI or static directory to `0.0.0.0`.**
   - `agentloom ui` enforces `127.0.0.1` by design.
   - Any custom web dashboard mounted on a network port must filter served file extensions (never serve `.py`, `.bak`, `.env`, or raw graph backups) and require authentication on operational and document routes.
2. **Roll out authentication in stages (`observe → enforce`).**
   - Import legacy tokens as SHA-256 hashes (no plaintext stored), rotate any token that ever appeared in logs or git history, audit calls for one working week in `observe` mode, then enable enforcement stage by stage (writes → per-person reads → dashboard/REST routes).
3. **Protect worker nodes (`:3020` or local MCP servers).**
   - Restrict local worker servers to loopback plus an explicit allowlist of your coordinator's IP — never leave `/manual` or `/mcp` open to an entire subnet.
4. **Apply least-input filtering at public edges.**
   - For public read-only endpoints (such as a GAS discovery service), place a thin edge wrapper that rejects unexpected input fields/URLs, caps request body size (e.g., 64 KB), overwrites client-supplied proxy headers, and runs without repository write credentials.
5. **Keep secrets out of git and public archives.**
   - Never commit `.env`, `*.bak_*`, or local DB files (`local.db`, `*.db`). Run the release scanner (`0 BLOCK`) before any public PR or tag.

Deep dive: [Execution Boundaries](../builder/execution/README.md) · [Service Shell Guide](https://github.com/Keven1894/agentloom-runtime/blob/main/docs/service/service-shell.md) · [Operational Agent Productization Playbook](https://github.com/Keven1894/agentloom-runtime/blob/main/docs/agents/operational-agent-productization-playbook.md).
