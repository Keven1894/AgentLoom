# Changelog

All notable changes to the AgentLoom **executable framework** (code under
`src/agentloom/`). Documentation and research artifacts may evolve on separate
cadences.

## Unreleased

## 3.13.0 — 2026-12-30

A message between colleagues has two texts, with agentloom-runtime 0.14.0.

### Changed
- **`agentloom[runtime]` pins agentloom-runtime v0.14.0** (3.12 pinned v0.13.0). `agentloom-team notify` and `reply` take the
  complete hand-off for the colleague's agent (`--context`) and a short email for the colleague (`--summary`). The message goes
  first, and neither goes out alone. See the [runtime changelog](https://github.com/Keven1894/agentloom-runtime/blob/main/CHANGELOG.md).
- `scripts/enroll_device.py` writes `AGENTLOOM_TEAM_EMAIL=off` on a computer without a mail account, so that the team uses messages
  only. **A computer that was registered before needs this line in `.env`**, or a mail account; without either, `notify` and
  `reply` refuse and say so.
- The bootstrap of an instance in a team tells the agent how to write to a colleague and to show its person both texts first.
- New instances take their packs from **co-agenticOS 1.5.0** (3.12.0: 1.4.0), whose messaging skills work the same way.

## 3.12.0 — 2026-12-30

AgentLoom for a whole team, with agentloom-runtime 0.13.0.

### Changed
- **`agentloom[runtime]` pins agentloom-runtime v0.13.0** (3.11 pinned v0.12.0). It brings `agentloom-team-server`, which
  puts a team's server on an empty Ubuntu machine. See the
  [runtime changelog](https://github.com/Keven1894/agentloom-runtime/blob/main/CHANGELOG.md).
- The bootstrap of an instance in a team tells the agent to run `agentloom-team check` at the start of a session, and says
  who can read what the instance publishes: on a server with sharing labels nobody, until its person shares an item. The
  old text said that the owner reads everything, which is true only without labels.
- `agentloom show` prints the instance's id, which is also the person's member id on a team server.
- New instances take their packs from **co-agenticOS 1.4.0** (3.11.1: 1.3.0). Its `general` pack has the working rules for a team:
  messages, sharing only on the person's word, and telling a colleague when work that concerns them is finished.

### Added
- **`scripts/enroll_device.py`**, written by `agentloom init --team-of` and `agentloom kg join`: registers this computer with
  a team server. A code is emailed to the person; the tokens go straight into `.env` and are never printed. `--list` and
  `--revoke NAME` show and stop computers. Standard library only, so it works before `.venv` exists. An existing partner gets
  it with `agentloom upgrade`. It writes nothing while git tracks `.env`: the next commit would publish the access. On a new
  Windows computer it has Windows fetch the authority behind the server's certificate, which Python alone does not; on a Mac
  whose Python knows no authority yet it says which file to double-click.
- **Manual: [Working as a Team](docs/manual/08-working-as-a-team.md) and
  [Run a Team Server](docs/manual/09-run-a-team-server.md)**, and what AgentLoom gives you, on the first page of the manual and
  on the landing page.
- **The manual's commands for joining a team are run as they stand**, on Linux, macOS and Windows, for every pull request
  (`tests/from_zero/join.py`): two people join, write, share and answer in several languages, lose the server for a moment,
  and one goes on at a second computer.
- **`agentloom kg read ITEM [--from MEMBER]`** prints one item whole: the instance's own, or one that a colleague shares
  (`--kind plan_doc` for a plan document).
  `agentloom kg search` prints excerpts; it now shows each item's title with its id, and the command that reads all of it.
- `agentloom cite` knows the version DOIs of AgentLoom 3.11.1 and of agentloom-runtime 0.8.1 to 0.12.0.

### Fixed
- **Windows: all commands read and write UTF-8 through pipes.** They used the encoding of the country, and assistants run them
  through pipes: one character outside it ended `agentloom doctor`, `agentloom kg search` or `propose_node` with an error, and
  other text arrived garbled. A terminal keeps its encoding and shows `?` for what it does not have. Commands that the
  framework prints say `py -3` there, not `python3`.
- **`agentloom doctor` asks a session service whether it works** with this computer's access, and names the reason when it does
  not. Every computer in a team got four warnings that nothing had been verified, at every start of a session.
- Two `agentloom init` on one computer at the same time, before any pack was cached: the second to finish its download deleted
  the packs while the first read them, and that one ended with `FileNotFoundError`.
- **`agentloom init` puts `.venv/` in `.gitignore`**, and so does `agentloom kg join` for an older instance. Without it the
  first `git add -A` committed the whole environment, which does not work on a second computer. `kg join` says how to take
  it out when git has it already.
- The `agentloom kg` commands say what to do when this computer's access is wrong, stopped or over, instead of only `HTTP 401`.
- `agentloom kg sync` refuses text that looks like a credential before anything is sent, not after. It sends text as UTF-8,
  which halves a sync in Chinese, and when a large one fails the message names its size.
- `agentloom kg sync` from an instance that has nothing of its own to publish yet says so and succeeds, instead of `an empty set
  would delete every row of this instance`. `agentloom doctor` does not ask for a sync then.
- **`agentloom-skills export` finds more credentials**: GitLab, Google and temporary AWS keys, an AWS secret key, signed web tokens
  (JWT), an address with a password in it, names such as `DB_PASSWORD`, and Chinese (`密码：`). It no longer refuses a value that
  is read from the environment, or `your-…`.
- The quickstart installed v3.7.0. A test now compares the version in every install command of the docs with the package.
- The manual's menu had no entry for four guides: a team of instances, revising knowledge-graph nodes, runtime readiness and
  workspace routing.

## 3.11.1 — 2026-12-27

Three fixes from the first real use of `agentloom exchange` (#75, #76), and co-agenticOS 1.3.0.

### Changed
- **New instances take their packs from co-agenticOS v1.3.0** (3.11.0 used v1.2.0). Its `general` pack adds the skills
  `team-messaging` and `sharing-labels`, two rules and two knowledge pages. An existing instance keeps the release in its
  manifest; to move it, run `agentloom upgrade` or `agentloom exchange pull` with `--co-agenticos-version v1.3.0`.
- `agentloom cite` knows the version DOIs of AgentLoom 3.9.1 to 3.11.0 and of co-agenticOS 1.3.0.

### Fixed
- **`agentloom exchange push`: a right answer in other words no longer ends the run as undecided.** Code still grades the
  quiz; an answer whose wording differs goes to the reviewer. An empty answer or an incomplete grading does not pass.
- **`agentloom exchange publish` refuses when a file it would write changed upstream since the run.** Two bundles of one
  pack both add rows to its README; the second would have removed the rows of the first.
- **`agentloom exchange push` puts the rows for new pages inside the pack README's Contents table.** They were added at the
  end of the file when anything followed the table.

## 3.11.0 — 2026-12-26

Skills go up to co-agenticOS and upstream changes come in (#74), with agentloom-runtime 0.12.0, and two skills that check
how a paper reads (#72, #73).

### Changed
- **`agentloom[runtime]` pins agentloom-runtime v0.12.0** (3.10.0 pinned v0.10.1). Runtime 0.11 lets an instance share an
  item with a person, a group or the company, and 0.12 adds the workflow engine and `agentloom-team`. A service that turns
  sharing on needs its migrations first (`agentloom-session init --group all --status`, then without `--status`). See the
  [runtime changelog](https://github.com/Keven1894/agentloom-runtime/blob/main/CHANGELOG.md).
- `agentloom exchange` needs the new extra `agentloom[exchange]` (the workflow engine and three vendor SDKs) and API keys
  of at least two model vendors. Everything else works without it.

### Added
- **`agentloom exchange`: a skill goes up to co-agenticOS and upstream changes come in.** `push` collects a skill with its
  rules and knowledge, searches it for private content before any model is called, lets one vendor's model rewrite it and
  another's review it, installs the result in an empty instance and has a third model answer a quiz from it; `publish`
  opens the pull request after a named person's yes to exactly that content. `pull` upgrades a temporary copy, reviews what
  nobody reviewed yet against the owner's red lines and runs the instance's own tests; `apply` writes an approved result on
  a new branch. Accepted text is kept per block, so an unchanged skill costs nothing the next time.
  Guide: `docs/guides/skill-exchange.md`. New built-in skill: `exchange-with-upstream`.
- **`agentloom news`**: newer releases of AgentLoom, agentloom-runtime and co-agenticOS, built-in skills the instance lacks,
  and files that differ. `upgrade` and `doctor` name what the installed version knows, without a network request.
- **`agentloom upgrade --add SKILL` and `--add-pack PACK`** install a built-in skill or a pack in an existing instance.
- **Packs carry knowledge and rules** (`knowledge/`, `behaviors/`). Their graph nodes are proposed and a person accepts them;
  a rule that changes upstream waits for a yes (`review`).
- **`agentloom resolve <file> --use upstream|mine`** settles a conflict at once, also for pack files and for the instance's
  own file that has the name of an upstream one; both could not be resolved before.
- **Skills `paper-readability-review` and `reader-cognitive-load`** (#72, #73), with an offline gate in
  `scripts/paper_readability/`: code checks required and forbidden wording and whether a review still matches the text;
  a blind reader retells the draft before anyone sees the evidence. They are in this repository's own skill set and are
  not installed by `agentloom init`.

## 3.10.0 — 2026-12-20

agentloom-runtime 0.10.1 (#64, #70 and this release), read-only reports of Runtime readiness (#63), workspace routing
(#66) and session modes in the workbench (#67), and governed revisions of existing knowledge-graph nodes (#68, #69).

### Changed
- **`agentloom[runtime]` pins agentloom-runtime v0.10.1** (3.9.1 pinned v0.8.1). Runtime 0.9 and 0.10 bring guarded
  checkpoints (two computers that resume the same checkpoint no longer overwrite each other), explicit conversation
  archives, a transactional queue for index writes, reviewed catalog publishing and rollback, the device token that wrote
  each checkpoint, session participation modes (`active` / `incognito` / `dormant`), and a default lane per device.
  0.10.1 keeps a release stored before `schema_version` reusable and lets a session service opt agents into device
  lanes with `--device-lane-agent`. See the
  [runtime changelog](https://github.com/Keven1894/agentloom-runtime/blob/main/CHANGELOG.md).
- **Upgrade order for a team that shares a session service.** Upgrade the service first: run its migrations
  (`agentloom-session init --group all --status`, then `agentloom-session init --group all`). Then, on each computer,
  send any offline queue with the old client (`agentloom-session spool flush`) before upgrading the client: a 0.10
  client keeps an older queue entry and marks it for review instead of sending it. An old client keeps checkpointing
  against the new service unless its agent is listed with `--guarded-agent` (guarded checkpoints need the new
  protocol), but its `archive` is refused (`unknown_operation`), so upgrade clients soon after the service.

### Added
- **`agentloom doctor` and `upgrade` report Runtime readiness without writing** (#63). The installed Runtime's
  capabilities are detected independently of its version number; local schema readiness (a read-only look at an
  existing SQLite migration ledger) is reported separately from the remote service's. `docs/guides/runtime-readiness.md`
  covers guarded handoff, explicit archive indexing, catalog activation and rollback, with two worked examples that
  `tests/test_runtime_walkthroughs.py` runs end to end (#65).
- **`agentloom route status` explains which workspace a folder belongs to** (#66), read-only: remote roots across
  clones and linked worktrees, symlink aliases, a specific root shadowing its parent, `exclude = true`, and a conflict
  that fails closed to `dormant`; multi-root `domain_policy = isolate | label`; and IDE router files tracked inside a
  bound project. Guide: `docs/guides/workspace-routing.md`.
- **Session modes in the workbench** (#67). The workbench refuses to touch a local store or a session service while the
  session is `incognito` or `dormant` (or `AGENTLOOM_SWITCH_FILE` says so), honours `AGENTLOOM_WORKSPACE`, and adds the
  read-only `GET /api/session-status`. `?view=cropped` (a Full / Cropped toggle in the UI) hides private hosts, IDE and
  path hints, machine lists, device lane IDs, operator and token IDs, working-tree summaries and free-text notes.
- **Governed revisions of existing knowledge-graph nodes** (#68, #69). `propose_node` and `accept_proposal` accept
  `proposal_kind: "revision"`: controlled fields are read deterministically from a verified Git ref (no model, network
  or script), identity and permission fields are refused, the same evidence from two devices is one proposal, a rejected
  one is not raised again, conflicting sources are kept side by side, and a failed validator rolls the graph back byte
  for byte. An accepted revision stays `accepted_pending_release` until an active, unrevoked published release reads it
  back; `prepare_release_policy_update` computes only the reviewed file hashes for the release policy. `revisions status`
  and `GET /api/revisions/status` report device, trusted source, published release and blocking reasons separately.
  Guide: `docs/guides/kg-revisions.md`.

- **`agentloom resolve <file>` records that an upgrade conflict was merged**
  ([#58](https://github.com/Keven1894/AgentLoom/issues/58)). After an owner merged what they wanted from
  `<file>.agentloom-new` and deleted it, the manifest still held the old base hash: `doctor` warned for ever and every
  `upgrade` wrote the side file again; the only way out was editing `.agentloom/instance.json` by hand. `resolve` moves
  the recorded base to the current framework version, so the file is `kept` (as edited) until the framework changes it
  again. It acts only on a managed file that is in conflict (anything else reports "nothing" and changes nothing), and
  while the side file is still there it refuses unless `--yes` (the side file is then removed). `doctor` and `upgrade`
  name the command. The upgrade rule itself is unchanged; `upgrade` and `resolve` now share one classification
  (`lifecycle._classify`).
- **`agentloom kg join` warns when `.env` overrides `--service-url`.** `.env` wins over the manifest on one machine, so a join
  whose `--service-url` disagrees with an existing `AGENTLOOM_MCP_URL` would silently not take effect there. The two are
  compared as endpoints (`https://x` and `https://x/mcp` agree).

### Fixed
- **A team service URL without `/mcp` no longer fails with a 404 that blames the token**
  ([#57](https://github.com/Keven1894/AgentLoom/issues/57)). The runtime service answers only `POST /mcp`, but
  `AGENTLOOM_MCP_URL` (or the manifest's `team.service_url`) was posted to exactly as written, and `.env` files written by
  earlier team scripts often hold the base URL. An empty path (or `/`) is now completed with `/mcp`; a URL that names a path
  is used as written. When the service still answers 404 or 405, `agentloom kg sync`, `kg search` and `doctor` say what was
  tried and where the service usually answers ("no MCP endpoint at <url>; the service usually answers at <origin>/mcp").
  `doctor` names `AGENTLOOM_MCP_TOKEN` only for HTTP 401 and 403 (it used to for every 4xx), and neither the token nor
  the path for a 5xx. `OpError` and `TeamError` carry the HTTP `status`.

## 3.9.1 — 2026-12-12

A new-computer preflight (#55) and agentloom-runtime 0.8.1 (#56).

### Changed
- **`agentloom[runtime]` pins agentloom-runtime v0.8.1.** v0.8.1 serialises `kg/sync` per instance (a MySQL named lock;
  `BEGIN IMMEDIATE` on SQLite), so two concurrent syncs from one partner can no longer both pass the
  `expected_last_commit` check: the second is refused as `busy` and retried after a pull
  ([agentloom-runtime#37](https://github.com/Keven1894/agentloom-runtime/issues/37)). Nothing changes on the client.

### Added
- **A new-computer preflight, `scripts/check_setup.py`, and its guide, `docs/setup-check.md`** (both framework-managed,
  written by `agentloom init`). On a computer with no `.venv` yet there was no tool to run: `agentloom doctor` needs the
  install this step is about. The script uses only the standard library and runs on any Python 3.8+, then checks
  Python (the `.venv` interpreter when there is one, >= 3.11), `agentloom[runtime]` in `.venv` against the versions the
  manifest records, `.env` (the agent id matches the instance; a session store is actually named, because the runtime
  assumes MySQL when none is and `resume` then fails; the session token has the `als_` prefix; a partner has its team
  token), shell variables that shadow `.env`, and the git remote that keys the session. It names what to do next and
  never prints a value. Exit 0 means ready, 1 means action needed. The guide gives the install commands from the
  release archive for macOS, Linux and Windows, with pip and with uv. The bootstrap's Step 0 points a new computer
  there, after the unchanged resume rule. Existing instances receive the two files on `init` only; `upgrade` updates
  them once recorded.
- `{agentloom_version}` is a template placeholder.

## 3.9.0 — 2026-12-07

A team of instances, partner side (#51; the service is agentloom-runtime 0.8.0).

### Added
- **`agentloom kg sync`**: publishes this instance's knowledge at `HEAD` to the owner's team store through its
  service, with `AGENTLOOM_MCP_TOKEN` from `.env` and no database credential. Framework-managed files (the general
  skill set, pack skills) and graph root nodes are left out. Refused (exit 3) for uncommitted changes under
  `agents/`, an unpushed `HEAD`, and a clone behind the last sync (the store's last commit is missing here or not an
  ancestor of `HEAD`); the service checks the last case again. `--dry-run`, `--force` (recorded by the service),
  `--allow-empty`. Prints insert / update / unchanged / delete.
- **`agentloom kg search "<query>"`**: this instance's knowledge plus the owner's nodes shared with it; each hit names
  its instance. `--json`, `--top-k`.
- **`agentloom init --team-of OWNER --service-url URL`** and **`agentloom kg join`** for an existing instance: the
  manifest's new `team` block, a **Team knowledge** section in the bootstrap (when to search, when to sync, what the
  owner can see), the team keys in `.env.example`, and `AGENTLOOM_MCP_TOKEN=` in `.env`. An instance outside a team
  renders exactly as before.
- **`agentloom doctor`**: `team service` (reachable, token accepted for `kg:sync`) and `team sync` (`agents/` changed
  since the last sync, never synced, or the last commit not pulled). The token and URL are never printed.
- Guide: `docs/guides/team-of-instances.md`; manual M4 and M7.

## 3.8.0 — 2026-12-06

A new instance's agent resumes before it replies, and says who it is.

### Added
- **User manual (`docs/manual/`) and MkDocs Material site**: role-navigated, from quickstart through building and
  governing agents to developer and operations reference, with pre-rendered workflow diagrams.

### Changed
- **The bootstrap `agentloom init` writes now says who the agent is, and that `resume` comes before the first
  reply.** A fresh agent answered a bare "hi" without running `agentloom-session resume` when the rule only said
  "run it first"; with "before you reply to the first message, a greeting included", it resumed every time in our
  runs. The new `Who you are` section names the instance and asks the owner to write the agent's purpose; the first
  reply is asked to give who the agent is, where the last session stopped, and anything needing attention.
  Existing instances get the new text from `agentloom upgrade` while their bootstrap is unedited (an edited one
  gets it beside the file as `AGENT_BOOTSTRAP.md.agentloom-new`).

## 3.7.0 — 2026-12-04

How to cite what you use: `agentloom cite` and a Cite section in the workbench.

### Added
- **`agentloom cite`: how to cite what you use.** Prints BibTeX (default), APA references or one Methods sentence for
  AgentLoom, agentloom-runtime and the co-agenticOS release of each installed pack, at the versions in use, each with its
  own Zenodo DOI. It works in any directory, with or without an instance. A version with no DOI yet falls back to the
  concept DOI, and the note about it goes to stderr, so the text on stdout can be pasted as it is.
- **Copy Citation in the workbench.** The Overview has a **Cite** section with a button for each format; it shows the
  same text, from `/api/cite`.
- `scripts/verify_cite_table.py` checks the DOI table (`agentloom.cite.VERSION_DOIS`) against Zenodo and prints the line
  to add for a new release. `tests/test_cite.py` checks the table against `CITATION.cff` on every run.

## 3.6.0 — 2026-12-04

Packs without a second clone. `agentloom init --pack` downloads the co-agenticOS release it was published with,
verifies it and caches it, instead of requiring you to clone co-agenticOS and point at it.

### Added
- **`init --pack` no longer needs a second clone.** Without `--co-agenticos PATH`, AgentLoom downloads the
  co-agenticOS release it was published with (`v1.2.0`), verifies it, caches it, and reads the packs from there.
  See `docs/guides/packs.md`.
  - **Verified:** the SHA-256 of the extracted tree must equal the hash AgentLoom ships for that release, or the one
    recorded in the manifest (`packs[].tree_sha256`, new). A mismatch is refused, never ignored.
  - **Safe to unpack:** `https` from GitHub only, a time and size limit, and only `domains/` is written; a link,
    device, absolute path, drive letter, backslash or `..` refuses the archive. The release is unpacked beside the
    cache and renamed into place after the check, so an interrupted run leaves nothing.
  - **Who downloads:** `init`, `upgrade` and `doctor` (announced, verified; `doctor` only fills the cache). The
    workbench never does. `--offline` or `AGENTLOOM_OFFLINE=1` turns downloading off.
  - **Which release:** `init` uses the one shipped, or `--co-agenticos-version vX.Y.Z`; `upgrade` and `doctor` use the
    one in the manifest; `upgrade --co-agenticos-version` moves the instance. A release with no shipped hash needs
    `--trust-new-pack-release`.
  - A checkout given with `--co-agenticos` or `AGENTLOOM_CO_AGENTICOS` is used exactly as before.

### Changed
- `agentloom doctor` on an instance with packs and no checkout now fetches the pack and reports it checked, where it
  used to warn `packs … not checked`. Offline it still warns.
- Docs: README and START_HERE (section 6) say how several instances share a machine and the pitfalls: the PyPI name
  `agentloom` is an unrelated project, one environment holds one version, which folder commands run in, the real
  environment overriding `.env`, the workbench port, and the git-ignored session store.

## 3.5.3 — 2026-12-04

### Changed
- The `runtime` and `dev` extras pin **agentloom-runtime 0.7.1** (was 0.6.2). Since 0.6.2 the runtime adds:
  the plan and message embedding writers (`agentloom_runtime.memory.plan_sync` and `message_sync`, 0.7.0), a
  `__version__` attribute, and `python -m` entry points that no longer print a `RuntimeWarning` (0.7.1).
  Nothing in AgentLoom changes behaviour.
- `pyproject.toml` declares the licence as the SPDX string `license = "MIT"` (build requirement
  `setuptools>=77`). The old table form is deprecated and setuptools stops accepting it on 2027-02-18.
- This repository's own manifest (`.agentloom/instance.json`) records the framework versions it runs.
  It said 3.1.0, so `agentloom doctor` run here warned.
- README: the setup note no longer says `init` is still to come, and the worked-instance paragraph
  leads with the reference instance.

## 3.5.2 — 2026-12-04

### Fixed
- **`agentloom ui` answered every request with HTTP 500 on a fresh install.**
  - opentelemetry-api 1.46.0 (released 2026-12-04) changed `get_logger()`. FastAPI 0.165.x, which
    requires `opentelemetry-api>=1.44` with no upper bound, still calls it the old way, so its
    request middleware raised a `TypeError`.
  - AgentLoom now requires `opentelemetry-api<1.46` until FastAPI is compatible.
  - Every earlier 3.x release installs the broken combination today. Installing 3.5.2, or adding
    `opentelemetry-api<1.46`, fixes it.

### Changed
- The `runtime` and `dev` extras pin **agentloom-runtime 0.6.2** (was 0.6.0).
  - In 0.6.2, any `agentloom-session` command run before `agentloom-session init` says the
    session store has no schema yet and how to create it, instead of failing with a traceback.
  - A newcomer meets this first on a fresh clone, where `.agentloom/local.db` is git-ignored.

## 3.5.1 — 2026-12-04

Found by the first real share between two instances.

### Fixed
- **`agentloom-skills install` refused skills from instances that name skills by category.** A
  sharer's `skill:development:x` matched no role in a receiver that expects `skill:builder:x`.
  - The skill now takes the local id `skill:<role>:<name>`, with the role from its `audience`.
  - The sharer's id is kept as `source_id` in the skill and as `id` in the manifest (the new
    `local_id` field holds the local one), so receipts still match the sharer's ledger.
  - `quiz questions`, `receipt` and `uninstall` accept either id.
- `export`'s refusals name the whole behavior reference (`behavior:builder:notebook-editing`, not
  `behavior:b`), and point to the `share-skill` procedure by its real name.

## 3.5.0 — 2026-12-03

Skill sharing. One agent can now hand a skill to another as a recorded share:
- `agentloom-skills export` writes a self-contained package;
- `install` needs a named person's acceptance;
- the receiving agent passes a short quiz through its own retrieval;
- the sharing instance's ledger records who holds which version.

This implements channel C1 of the knowledge-propagation lifecycle, which until now was only
specified. The `runtime` and `dev` extras still pin agentloom-runtime 0.6.0.

### Added
- **Skill sharing with receipts (C1 of the knowledge-propagation lifecycle).** New
  `agentloom-skills` commands; see `docs/guides/skill-sharing.md`.
  - `export SKILL_ID --version X.Y.Z --out DIR`: an Agent Skills folder (`SKILL.md`) plus
    `agentloom-package.json`. It refuses, listing every problem: machine paths, links that leave
    the package (rewritten with `--link-base` when the repository is public), behavior references,
    anything that looks like a credential, and a missing or unchecked quiz. Instance-only metadata
    is dropped; evidence labels travel. The export is recorded in
    `.agentloom/distribution-ledger.json`.
  - `install PACKAGE_DIR --accepted-by "NAME"`: nothing is installed without a named person. The
    package's hash and invariants are checked again; the skill gets a graph node and a manifest
    `skill_packages` entry. An edited installed skill is kept on upgrade, with the new version
    beside it as `.agentloom-new`.
  - `quiz check` (3-5 questions, literal facts present in the skill, no question giving its answer
    away, a second agent named as `checked_by`), `quiz questions`, and
    `receipt --answers FILE --answered-by AGENT`. Grading is exact; the facts travel hashed, so
    the package does not reveal the answers.
  - `ledger record RECEIPT` and `ledger list [--stale]` on the sharing side; `uninstall` writes
    a receipt too.
- **`share-skill`** joins the general skill set: the same flow as a procedure for agents,
  including the second-agent quiz check and how to diagnose a failed quiz.

### Changed
- The manifest schema's `skill_packages` entries gain `accepted_by`, `path`, `sha256`, `quiz` and
  `receipt`.

### Fixed
- README quick start: the Windows `agentloom ui` line had lost its backslash to a control character.

## 3.4.0 — 2026-12-03

Operational panels. `agentloom ui` gains an Operations tab that shows what an instance's
MCP service holds for this workbench's token: messages with their replies, tasks,
projects and team. It reads server-side and only through tools the service announces as
read-only, and the token never reaches the browser. The `runtime` and `dev` extras pin
agentloom-runtime 0.6.0 (federated and deep retrieval, the service shell with
authenticated callers).

### Added
- **Operational panels in the workbench (mode C).** `agentloom ui` gains an Operations tab: my
  messages (with a message's replies), tasks, projects and team, read from the instance's MCP
  service.
  - Configured by `workbench.operational` in `.agentloom/instance.json` (schema updated): the
    service URL, the environment variable holding the token, and a tool per panel.
  - **Server-side and read-only.** The workbench calls the service with
    `Authorization: Bearer <token from the environment>`. The token never reaches the browser:
    it is absent from every response, and responses are scrubbed of it as a last guard. Only
    tools the service announces with `readOnlyHint: true` are ever called; anything else is
    refused before a call.
  - Who sees what is the service's decision, made from the token (agentloom-runtime 0.6.0's
    service shell scopes a worker token to its own records).
  - Failures (no token, service down, a tool error) are shown per panel; the rest of the
    workbench is unaffected. The loopback, `Host` and read-only rules apply unchanged.

### Changed
- The `runtime` and `dev` extras pin agentloom-runtime 0.6.0 (was 0.4.0).

## 3.3.0 — 2026-12-02

The local workbench. `agentloom ui` opens one read-only page on this machine for an
instance: the overview, the knowledge graph and table, proposals and the timeline,
skills, plans, evaluations and docs, and, with agentloom-runtime, its working sessions
and archived conversations. It works offline and replaces the KG dashboard. The
`runtime` and `dev` extras pin agentloom-runtime 0.4.0, which deprecates the runtime's
own session viewer in its favour.

### Added
- **Workbench session panels** (G7 W3), through agentloom-runtime's
  `session.backend.store`, so they work on every store the runtime supports. See
  "Session memory" in `docs/guides/workbench.md`.
  - **Sessions:**
    - the resume pack exactly as an agent sees it;
    - the other open lanes, with stale ones marked;
    - every session of this agent in this workspace as a fork tree;
    - per session: checkpoints (next action, plan link, branch, working tree),
      decisions including those of forked-from sessions, lineage, and machines;
    - checkpoint, fork, park and lineage commands to copy.
  - **Transcripts:**
    - archived conversations, paged 120 turns at a time, with tool calls folded;
    - lexical search, whose hits open the conversation at the matching turn;
    - links in conversation text: repository paths open in Docs, web links in a
      new tab.
  - **Store support:**
    - local SQLite: sessions work; the archive answers 409 with the reason, and the
      panel shows it;
    - MySQL and a session service: everything works;
    - no runtime or no store: the panel says how to set one up.
  - **Read-only:**
    - `resume` runs with `peek`, so no machine is recorded as active;
    - search computes no query embedding;
    - a missing SQLite file is reported, never created;
    - a test checks that the store's contents are unchanged after every panel is read.
  - **Scoped** to this instance's agent and this workspace. Another agent's session or
    transcript answers 404 and is left out of the lists and search, even on a shared
    database.
- **Workbench content panels** (G7 W2). Guide: `docs/guides/workbench.md`.
  - **Skills:** every skill file, and every skill node without a file. Each shows its
    role (from the id, otherwise from its graph), category, status, pack metadata
    (`pack_status`, `source`, evidence labels), pointer files and graph node. Contract
    problems (S1–S8) from `agentloom.skills validate` are attached to the skill they
    concern, with filter chips per invariant. The skill file is rendered below.
  - **Plans:** from `plan_registry.json` when the plans folder has one, otherwise from
    the Markdown files under it (title, date from the file name, `Status:` line,
    lifecycle from the first folder). Statuses are shown as written.
  - **Evaluations:** the evaluations README (the registry) and every report under the
    folder, grouped by study folder. No study names are built in.
  - **Docs:** every Markdown file under the docs folders, with installed governance
    packs (`docs/governance/<pack>/`) first. The list is built once in the background
    (a large `docs/` can take seconds to walk) and has a Refresh button.
  - **Reading documents:**
    - Markdown is rendered through DOMPurify, and YAML frontmatter is shown collapsed.
    - Links stay inside the workbench: documents open in the panel, folders open the
      Docs list, and images come from `/files/`.
  - **What can be read (path guard):** files inside the configured folders (docs, plans,
    evaluations, skills) and Markdown at the instance root. No `..`, no hidden paths,
    and no symlink or junction escapes. Markdown over 2 MB is not rendered.
  - **`/files/`:** serves images only, under a CSP with `sandbox` and no script source,
    so an SVG cannot run code.
- **`workbench` key in `.agentloom/instance.json`** (optional, schema version 1):
  `plans_dir`, `evaluations_dir`, `docs_dirs` and `title`. The Overview shows the folders
  in use. agentloom-runtime ignores the key.
- **`agentloom ui`: the workbench**, a local, read-only page for an instance on
  `http://127.0.0.1:8760` (`--root`, `--port`, `--no-browser`). It replaces the KG dashboard.
  - **Overview:** manifest, framework versions (recorded and installed), editors, packs,
    every graph the manifest declares (present, missing, declared absent, unreadable) with
    node counts, and the managed-file state from `upgrade --check`. The validators run only
    when asked, with a button.
  - **Knowledge graph:** every declared graph, including renamed and extra ones, as a graph
    and as a sortable table, with shared filters (text, type, graph), a detail pane with each
    node's incoming and outgoing links, and deep links (`#graph/<id>`, `#table/<id>`). The
    reader accepts the shapes long-running instances use: nodes in any top-level array of
    objects with an `id`, fields at the top level or under `data`, and edges from `parent`,
    `relationships`, `links`, `contains` and top-level `from`/`to` lists.
  - **Proposals:** each pending proposal with its justification and UPDATE_LOG, and the
    exact dry-run, accept and reject commands to copy.
  - **Timeline:** every UPDATE_LOG, newest first.
  - **Safety:**
    - it listens on loopback only, and `agentloom ui` refuses any other address;
    - a request whose `Host` is not this machine at the served port gets 400 (DNS rebinding);
    - there are no CORS headers and no `/docs` or `/openapi.json`;
    - `/api/*` requires an `X-AgentLoom-Workbench` header, which other sites cannot send;
    - every route is GET, and nothing writes to the instance or opens the session store;
    - the Content-Security-Policy allows only the page's own files, and Markdown goes
      through DOMPurify.
  - **Offline:** Cytoscape 3.35.0, marked 18.4.0 and DOMPurify 3.5.0 are vendored in the
    package with their licenses (`workbench/static/vendor/`); the page loads nothing from
    the network.
- `upgrade(..., session_store=False)` skips the Layer 0 migration probe (used by the
  workbench, which must not open or create the session store).

### Deprecated
- `agentloom.dashboard.app` and `make dashboard`: both now serve the workbench and warn.
  They are removed in the next minor release; use `agentloom ui` (`make ui`).

### Fixed
- Guides pointed at the dashboard on port 8000 and, in the old page, at `scripts/kg/…`
  commands that do not exist; they now use `agentloom ui` and `python -m agentloom.kg.…`.
- The Cline host notes passed a path to `accept_proposal --proposal`, which takes the file
  name inside `proposals/`.
- **Commands that only worked inside an AgentLoom checkout.** `propose_node` told the
  reviewer to run `python src/agentloom/kg/accept_proposal.py`, a path that does not
  exist in an instance; the docstrings, the KG README/MAINTENANCE notes and three builder
  skills said the same for the other tools. All now use the module form
  (`python -m agentloom.kg.accept_proposal`), which works wherever the package is
  installed. (Found in the G7 W4 pilot on a clean install.)
- **Workbench knowledge graph** (W4 pilot):
  - a legend explains the colours: fill is the track, border is the role;
  - selecting a node no longer zooms a small neighbourhood to fill the screen;
  - the view now centres correctly when the detail pane opens.
- **`pip install agentloom[dev]` could not run the workbench tests.** Starlette 1.x's test
  client needs `httpx2`, which the dev extra did not list. It now lists both `httpx2` and
  `httpx` (for earlier Starlette). Found by the release check: a clean `[dev]` install now
  runs the whole suite.

## 3.2.0 — 2026-12-01

The first mile. A new governed agent is one command (`agentloom init`, optionally
from a co-agenticOS domain pack), runs with working-session memory and no database
server, and stays current with `agentloom upgrade`, which never overwrites what the
instance edited. Requires agentloom-runtime 0.3.0 for the runtime features.

### Added
- **`agentloom init --pack <id>`** (with `--co-agenticos PATH` or `AGENTLOOM_CO_AGENTICOS`):
  installs co-agenticOS domain packs. Governance, README and evaluation rubrics go to
  `docs/governance/<pack>/`; skills are mapped to the skill contract into
  `agents/skills/domain/` (id `skill:domain:<name>`, category = pack, status seed -> draft /
  in use -> development / established -> production, original kept as `pack_status`, evidence
  labels and source kept). Relative links point at the copies, or at the pack repository for
  files not copied. Packs not yet restructured (no `governance.md`) are refused before anything
  is written. Pack files are framework-managed: `upgrade --co-agenticos PATH` follows a new pack
  version (including skills added upstream) under the same rule, and without a checkout reports
  the packs as not checked rather than retired.
- **`agentloom init`**: a new instance in one command: knowledge graphs (root nodes),
  the general skill set, the bootstrap source and its per-editor rule files (`--hosts`),
  `.env.example`, the manifest, `.gitignore` entries, and, with agentloom-runtime, a local
  SQLite session store with a first checkpoint. It then runs every validator.
- **`agentloom upgrade [--check]`**: framework-managed files follow the framework without
  overwriting edits. The rule compares the recorded base, the current file and the new
  version: unedited files are updated, edited files are kept, and an edited file whose
  framework version also changed gets the new version beside it as `<file>.agentloom-new`.
  Line endings alone are not an edit. Session-store migrations run automatically only for
  the local SQLite store; for a shared database the command is reported. `--check` writes
  nothing and fails on drift.
- **`agentloom doctor`**: manifest, framework versions, graphs, managed files, session
  store, and the validators, in one report.
- `[runtime]` extra (agentloom-runtime from its repository).
- **Instance manifest** `.agentloom/instance.json` (`src/agentloom/instance.py`,
  JSON Schema `src/agentloom/schemas/instance.schema.json`): instance id, framework
  versions, hosts, knowledge-graph directory and file names (`kg.files`, with
  `null` for a graph the instance does not have), skills layout, packs, skill
  packages, and framework-managed files with their hashes. Every tool now takes
  its root and graph paths from it; agentloom-runtime reads the same fields.
- **`agentloom` command**: `show` (where the tools look) and `adopt` (describe an
  existing repository in a manifest; prints by default, `--write` to create).
- This repository's own manifest.

### Changed
- **Host rule files go through `agentloom-hostrules` only.** This repository's
  `.clinerules/01-builder-agent-prompt.md` is a row in `.agentloom/hostrules.json` (the `PROMPT`
  section of the builder system prompt; its header now records `section-sha1`, equal to
  `prompt_version`). The Tier-A validator `clinerules_must_match_system_prompt_kg_node` checks every
  host rule file in the manifest through agentloom-runtime, with a diff on drift; with no manifest
  there is nothing to check, and without the runtime it says it is skipping. The `[dev]` extra
  installs the runtime so CI enforces it. `make sync-clinerules` calls `agentloom-hostrules sync`.

- The "checking graphs outside the current directory" note is printed by the tools that
  check graphs, not on import.
- `agentloom adopt` hashes files with line endings normalized, like `upgrade`.
- `clinerules_must_match_system_prompt_kg_node` has nothing to check in an instance without
  AgentLoom's builder system prompt, and says so instead of failing.
- Instance root: `AGENTLOOM_REPO_ROOT`, then the nearest manifest above the current
  directory, then (as before) this package's own checkout, now with a one-line
  note when that means checking graphs outside the current directory.
- Validators, KG tools, the dashboard and the skill contract read graph file names
  from the manifest; a graph declared absent is skipped instead of failing as
  missing. `agentloom-skills` takes `skills.dir`, `skills.folder_is` and the
  skills-graph files from the manifest (`.agentloom/skills.json` still overrides).

### Deprecated
- `agentloom-sync-clinerules` is a wrapper around `agentloom-hostrules sync` / `check --diff` that
  prints a deprecation notice; it will be removed in the next minor release.

### Fixed
- `agentloom upgrade` treats a file as unedited when its recorded hash is the raw-byte
  hash the first `agentloom adopt` wrote, so a CRLF checkout of an unedited file is
  updated rather than reported as a conflict (seen on the reference deployment); the
  normalized hash is recorded from then on.
- An instance whose graph files are named differently from the canonical layout
  can now be checked: the reference deployment passes the KG schema and integrity
  validators through its manifest.

## Why v3.0.0 after v1.10?

Version **1.x** on `main` was the **research + protocol** era: dual-helix
architecture docs, 9-phase manuals, and a flat `scripts/` + `server/` layout.

Version **3.0.0** is a **major packaging and scope reset**, not a linear v2:

- **Executable framework only** — KG governance, Tier-A validators,
  propose→review→accept, dashboard (authoring time).
- **`src/agentloom/` installable package** with `pyproject.toml` and CLI entry
  points (`agentloom-validate`, `agentloom-kg-validate`, `agentloom-sync-clinerules`).
- **Historical protocol** moved to `archive/protocol/` (reference, not the product).
- **Runtime memory/retrieval** lives in the sibling repo
  [agentloom-runtime](https://github.com/Keven1894/agentloom-runtime) (run time).
- **MCP server integration** deferred to v4 (preview in the
  [workshop repo](https://github.com/Keven1894/ucgis-agentloom-2026-workshop)).

There is no v2.0.0 tag on this repository; v3 reflects the public four-quadrant
ecosystem split (co-agenticOS → AgentLoom → agentloom-runtime → workshop).

---

## 3.1.0 — 2026-11-30

The framework review of November 2026: memory and retrieval as the core, the
execution mechanisms that enforce co-agenticOS's governance principles, and the
skill contract as code.

### Added
- **`agentloom-skills`** (`src/agentloom/skills/`): the skill contract as code.
  A skill is a procedure (one Markdown file with Agent Skills frontmatter); code is
  an optional capability. Invariants S1–S8, one-way sync from skill files to graph
  nodes and host pointer files (`sync --check` fails on drift), configuration in
  `.agentloom/skills.json`. `make skills-validate` is part of `validate-all`.
- **General skill set** in the builder role: software-engineering pack
  (`code-quality-check`, `git-workflow`) and `benchmark-llm-providers`.
- **Execution boundaries** (`docs/builder/execution/`): effect gating,
  intent-scoped idempotency, memory boundary enforcement, published contract
  surfaces, each with its maturity stated.
- **Architecture**: memory and retrieval (the four tiers, store catalog,
  federated retrieval, and what agentloom-runtime ships today), host rule
  projection, agent service descriptor (MCP and GAS bindings); research note on
  the role maturity ladder.
- **Protocols**: knowledge propagation lifecycle (instance manifest, distribution
  ledger, single-skill quiz) and the promotion path with its cross-repository gate.
- Eleven knowledge-graph proposals for the new documents (awaiting review).

### Changed
- A skill is a procedure; executable code is a capability (architecture page;
  the behavior `every-skill-must-have-script` now reads "must have a procedure
  file"; id unchanged). The six builder skills gained frontmatter.
- Case-study contributions must show evidence of real use and apply the
  framework's Stage 0–4; co-authorship is offered after review, not automatically.
- Repository allocation between co-agenticOS (principles, domain packs) and
  AgentLoom / agentloom-runtime (enforcement mechanisms) updated.
- New dependency: `pyyaml`.

### Fixed
- The seven builder behavior files referenced by the behaviors graph were missing;
  restored.
- Institution names, internal hosts, people's institutional addresses, an agent
  mailbox address and private-repository links removed from public text.

---

## 3.0.0 — 2026-06-11

### Added

- Installable Python package under `src/agentloom/` (`pip install -e .[dev]`).
- Makefile targets: `validate-all`, `kg-validate`, `sync-clinerules`, `dashboard`.
- Pytest wrappers for the governance gate (`tests/test_validators.py`).
- GitHub Actions CI: `make validate-all` + pytest on push/PR.
- GitHub Release `v3.0.0` + Zenodo archive
  [10.5281/zenodo.20650518](https://doi.org/10.5281/zenodo.20650518) (concept DOI
  [10.5281/zenodo.17561540](https://doi.org/10.5281/zenodo.17561540) for latest).
- `SECURITY.md` vulnerability reporting policy.
- Four-quadrant ecosystem positioning in README (co-agenticOS, AgentLoom,
  agentloom-runtime, workshop).

### Changed

- **Breaking:** framework code moved from flat `scripts/` + `server/` to
  `src/agentloom/{kg,validators,agent,dashboard,viz}`.
- **Breaking:** invoke tools via `python -m agentloom.*` or installed CLI scripts,
  not `python scripts/kg/...`.
- KG JSON schema validator paths updated for the new package layout.
- `.clinerules/` regenerated from builder KG canonical prompt.

### Removed / archived

- Research layer removed from the flagship tree (use `archive/protocol/` for
  historical v1/v3 design docs).
- Workshop-only and MCP scripts excluded from this repo (v4 boundary).

### Migration (v1.10 flat layout → v3)

```bash
pip install -e .[dev]
make validate-all          # expect PASS on all Tier-A validators + KG schemas
python -m agentloom.sync_clinerules --check
```

Old paths such as `scripts/kg/validate_all.py` → `python -m agentloom.kg.validate_all`.

---

## 1.10 and earlier

See git history on `main` before the v3 merge (`release v1.10` and prior tags).
Those releases documented the dual-helix research framework and protocol manuals;
they remain available via tags and `archive/protocol/`.
