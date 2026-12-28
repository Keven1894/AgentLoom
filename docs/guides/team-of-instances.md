# A team of instances

One instance, the **owner**, runs a service and the store behind it. Other instances, the
**partners** (a student's agent, a collaborator's agent), publish their curated knowledge to it
and search the team's knowledge through it. A partner holds one token and no database
credential.

| Role | Has | Does |
|---|---|---|
| owner | the store, the service (agentloom-runtime ≥ 0.8, `service.team_tools`), the admin token | issues partner tokens, shares or revokes its own nodes, removes a partner |
| partner | its repository, `AGENTLOOM_MCP_TOKEN` in `.env` | `agentloom kg sync`, `agentloom kg search` |

The service side (tables, tools, sharing rules) is described in agentloom-runtime's
[`docs/memory/team-of-instances.md`](https://github.com/Keven1894/agentloom-runtime/blob/main/docs/memory/team-of-instances.md).
This page is the partner's side, in detail. New to this? [Working as a Team](../manual/08-working-as-a-team.md) is the short
version, and [Run a Team Server](../manual/09-run-a-team-server.md) installs a server in which nobody is the owner: every
member is a partner, and everything is private until shared.

## Become a partner

A new instance:

```bash
agentloom init alice --team-of lab-owner --service-url https://lab.example.org/mcp
```

An existing one:

```bash
agentloom kg join --owner lab-owner --service-url https://lab.example.org/mcp
```

Both write `"team": {"owner": ..., "service_url": ...}` into `.agentloom/instance.json`, add a
**Team knowledge** section to `agents/AGENT_BOOTSTRAP.md` (and so to every editor's rule file),
add the team keys to `.env.example`, and add `AGENTLOOM_MCP_TOKEN=` to `.env`. If you edited the
bootstrap, it is left alone and the new version is written beside it as
`AGENT_BOOTSTRAP.md.agentloom-new` for you to merge; when you have, run
`agentloom resolve agents/AGENT_BOOTSTRAP.md` so `doctor` stops reporting it.

Get this computer's access. On a server installed with `agentloom-team-server`, register it; a code is emailed to you and
the tokens go straight into `.env`:

```bash
python3 scripts/enroll_device.py --device work-laptop
```

On any other service, put the token the owner gave you after `AGENTLOOM_MCP_TOKEN=` in `.env`. Then:

```bash
agentloom doctor        # [ok] team service  lab-owner: reachable, token accepted for kg:sync (as alice)
```

The token goes only into `.env` (which `agentloom init` git-ignores) and is sent only as
`Authorization: Bearer`. No command prints it.

## Publish: `agentloom kg sync`

```bash
git add agents && git commit -m "..." && git push
agentloom kg sync                  # agentloom kg sync --dry-run shows the diff first
```

A sync sends this instance's knowledge at `HEAD`, built by the same extractors as the owner's own
sync, and leaves out two kinds of content that are not this instance's knowledge: files the
framework manages (the general skill set and installed pack skills, identical in every instance)
and graph root nodes. It prints what the store did: insert, update, unchanged, delete.

It is refused, before anything is sent, when:

| Refusal | Why | Do |
|---|---|---|
| `dirty` | `agents/` has uncommitted changes | commit |
| `unpushed` | `HEAD` is not on its upstream branch | push |
| `stale` | the store was last synced from a commit this clone does not have, or that `HEAD` does not contain | pull (and merge), sync again |
| `credential` | a page looks like it has a key or a token in it | take it out and replace the key: it is in Git already |

The service checks the last two again on its side, so an older AgentLoom or a script cannot
skip them. `--force` skips the first three checks; the service records the sync as forced. A sync refused by these
three exits 3, any other refusal 2.

### Why the stale check matters: switching computers

You work on a desktop and a laptop. On the desktop you add a skill, push, and sync. On the laptop,
which has not pulled, you sync: its set lacks the new skill, and a plain replace would delete it
from the store. The check catches exactly this: the store names the commit it was last synced
from, the laptop does not have that commit, so the sync is refused until you pull.

On a new computer: clone, run `python3 scripts/check_setup.py` (`py -3` on Windows) for what is
missing, follow `docs/setup-check.md` (it registers the computer or puts `.env` in place), run `agentloom doctor`. Nothing else
lives on the old machine.

## Search: `agentloom kg search`

```bash
agentloom kg search "how are the tide gauges calibrated"
```

The results are this instance's own knowledge plus what others share with it. Each hit names the
instance it came from. Nothing that was not shared with this instance is visible, whether it belongs
to the owner or to another partner. A hit is an excerpt; on a service with sharing labels,
`agentloom kg read <item> --from <instance>` prints the item whole. `--json` prints the
service's reply as it is.

## What the owner can see

It depends on the service. With sharing labels (agentloom-runtime 0.11 and later, `team_tools(spaces=...)`; always on a
server installed with `agentloom-team-server`), an item is private to the instance that published it until that instance
shares it, and the owner is no exception. Without them, the owner can read everything a partner syncs.
`agentloom-team share list` tells you which you have: a service without labels says that it has no such tool.

Either way, keep credentials and personal matters out of `agents/`; the service
also refuses text that looks like a credential (API keys, tokens, private keys) and names the
chunk without echoing the match.

## Doctor

`agentloom doctor` adds two rows for a partner:

- **team service**: the endpoint answers and the token is accepted for `kg:sync`, or what is
  wrong (no token, no URL, token refused, token without the scope). Neither the token nor the URL
  is printed.
- **team sync**: whether `agents/` changed since the commit of the last sync, never synced, nothing of
  its own to publish yet, or the last sync's commit is not in this clone (pull).

The row **session store** says whether the session service, if the instance uses one, takes this
computer's checkpoints.

## Leaving

The owner removes a partner in one step (`kg/team_remove`): its knowledge, its sync state and its
tokens. To leave on your side, delete the `team` block from the manifest and run `agentloom upgrade`.
