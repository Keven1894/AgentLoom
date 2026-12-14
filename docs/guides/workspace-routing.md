# Workspace Routing and Explanation

When one machine hosts multiple governed agent instances and multiple project
repositories, `agentloom route status` resolves which instance, domain, and
session mode govern one or more workspace directories—**before** loading
instance tools and **without** modifying any repository.

## Registry format (`instances.toml`)

Store a local routing registry (default `~/.agentloom/instances.toml`, or pass
`--registry` / `AGENTLOOM_ROUTING_REGISTRY`):

```toml
version = 1

[defaults]
unbound = "dormant"

[instances.lab-assistant]
repo = "~/agents/lab-assistant"
workspace = "example.invalid/org/lab-assistant"
domains = ["instance", "research", "demo"]
domain_policy = "isolate"
visibility = { instance = "shareable", research = "owner", demo = "shareable" }

[[roots]]
remote = "example.invalid/org/lab-assistant"
instance = "lab-assistant"
domain = "instance"

[[roots]]
remote = "example.invalid/org/field-sensor-pipeline"
instance = "lab-assistant"
domain = "research"

[[roots]]
path = "~/agents/partner-agent"
exclude = true
note = "partner instance managed separately"
```

## Resolution rules

1. **Exclusions always win**: a root with `exclude = true` matching the
   governing path or Git remote resolves to `dormant`.
2. **Remote roots match every clone and linked worktree**: a remote-only root
   matches any checkout or `git worktree` whose `origin` remote normalizes to
   the same `host/path` (credentials, scheme, port, and `.git` are stripped).
   A remote root beats catch-all path roots registered above the repository root.
3. **Specific path roots shadow parents**: symlink aliases resolve to their
   canonical target. Ambiguous roots at the same directory, remote mismatches on
   a path+remote root, or disagreeing path and remote roots fail closed to
   `dormant` (`conflict: ...`).
4. **Multi-root workspaces**:
   - Any conflicting root, cross-instance mix, or registered+unbound mix
     resolves to `dormant`.
   - Cross-domain roots within the same instance resolve to `dormant` when
     `domain_policy = "isolate"`, and are allowed (taking the strictest mode)
     when `domain_policy = "label"`.
5. **Pinned session workspace**: a bound project directory resolves its
   `session_workspace` to the instance's `workspace` key (not the project
   repository's remote) and warns when `cwd_workspace != session_workspace` so
   callers pin `AGENTLOOM_WORKSPACE`.
6. **Zero project Git pollution**: `agentloom route status` never writes files
   into a project directory and flags any tracked router targets (`AGENTS.md`,
   `CLAUDE.md`, `.mcp.json`, `.cursor/rules`, etc.) inside bound project repos.

## CLI usage

```bash
agentloom route status /path/to/project --registry ~/.agentloom/instances.toml
agentloom route status /path/a /path/b --registry ~/.agentloom/instances.toml --json
agentloom route status /path/to/project --session-mode incognito --json
```
