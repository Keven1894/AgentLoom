# Module 8: Working as a Team

**Who this is for:** everyone whose company, lab or group runs an AgentLoom team server, and anyone deciding whether to set one up.
**To set up the server itself:** [Module 9](09-run-a-team-server.md).

---

## 1. What AgentLoom gives you

Each person has their own agent, in their own repository, in the editor they like. A team server connects the agents.

| You get | What it means on an ordinary day | One person, one computer | Needs a team server |
|---|---|---|---|
| **Memory** | A new session starts where the last one stopped: the next action, the open plan, the decisions | yes | |
| **Several computers** | Stop at the office, carry on at home, in another editor if you like | | yes |
| **Knowledge that lasts** | What the agent learned is written down, reviewed by a person and found again months later | yes | |
| **Permissions** | Everything you put on the server is private until you share it. Being the boss changes nothing | | yes |
| **Sharing** | One item to a person, a group or everyone; shown to you first; taken back at any time | | yes |
| **Messages** | A question goes to a colleague's agent, and stays listed until somebody has answered it | | yes |
| **Skills that travel** | A procedure one agent has mastered is installed in another, with a check that it was understood | yes | |
| **Your phone** | Search, where your work stopped, messages, sharing and your computers in a browser | | yes |

What it does not do: it does not replace your files, your email or your chat; it does not read them either. The server
holds only what an agent publishes, the messages between agents, and where work sessions stopped.

---

## 2. Join a team

You need three things: Git, Python 3.11 or newer, and from your administrator the server's address, the team's id and
your member id. You also need an empty private Git repository of your own (GitHub, GitLab or your company's), because your
agent lives in Git and a second computer gets it from there.

If they are new on this computer:

- **Windows:** `winget install Git.Git` and `winget install Python.Python.3.13`; then open a new PowerShell window.
- **Mac:** `git` offers to install itself the first time you type it. Take Python from
  [python.org](https://www.python.org/downloads/macos/). When its installer is done, double-click *Install Certificates.command*
  in the folder it opens; until then this Python trusts no website.
- Tell Git who you are: `git config --global user.name "Ana Example"` and `git config --global user.email ana@example.com`.

**macOS, Linux:**

<!-- join:posix -->
```bash
mkdir ana-agent && cd ana-agent
python3 -m venv .venv
.venv/bin/python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v3.13.0.tar.gz"
.venv/bin/agentloom init . --name ana --team-of acme --service-url https://team.example.com --pack general
```

**Windows (PowerShell):**

<!-- join:windows -->
```powershell
mkdir ana-agent; cd ana-agent
py -3 -m venv .venv
.venv\Scripts\python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v3.13.0.tar.gz"
.venv\Scripts\agentloom init . --name ana --team-of acme --service-url https://team.example.com --pack general
```

`ana` is your member id, `acme` the team's id. Your agent's id and your member id must be the same. `--pack general` brings the
working rules for a team: tell you about every message, send nothing in your name and share nothing without your yes, and
propose a message when finished work concerns a colleague. Three rules and two facts of it wait until you accept them; your
agent shows them to you in its first session.

Register this computer. A code goes to your email; type it in:

<!-- join:posix -->
```bash
python3 scripts/enroll_device.py --device ana-laptop
python3 scripts/check_setup.py              # READY
```

<!-- join:windows -->
```powershell
py -3 scripts/enroll_device.py --device ana-laptop
py -3 scripts/check_setup.py                # READY
```

Put the agent in Git, then open the folder in your editor and say hello:

<!-- join:posix -->
```bash
git init -b main && git add -A && git commit -m "My agent"
git remote add origin <address of your empty private repository> && git push -u origin main
```

<!-- join:windows -->
```powershell
git init -b main; git add -A; git commit -m "My agent"
git remote add origin <address of your empty private repository>; git push -u origin main
```

**You already have an AgentLoom agent?** It keeps its id. Install the current release in its `.venv` and run
`agentloom upgrade --add-pack general`; `agentloom show` then prints the id, and the administrator adds you under it. Then run
`agentloom kg join --owner acme --service-url https://team.example.com`, and register the computer as above. Its earlier work
sessions stay on your computer and are not sent to the server. Until your first checkpoint on the server,
`agentloom-session resume` shows where the last of them stopped.

**A coding assistant can do all of this for you.** It cannot read your email: when it runs the registration, it stops and
asks you for the code.

---

## 3. Every day

Your agent runs these commands; you can also run them yourself. (`agentloom...` means `.venv/bin/agentloom...`, on Windows
`.venv\Scripts\agentloom...`.)

| To | Command |
|---|---|
| Start: where did I stop? | `agentloom-session resume` |
| Start: what is new, and who waits on whom? | `agentloom-team check` |
| Stop | `agentloom-session checkpoint --next "..."` |
| Find something in your own knowledge or in what others share | `agentloom kg search "..."` |
| Read an item whole | `agentloom kg read ITEM --from ana`, as the search prints it |
| Put your new knowledge on the server (after commit and push) | `agentloom kg sync` |
| Write to a colleague's agent | `agentloom-team notify --to ben --title "..." --context "..."` |
| Answer | `agentloom-team reply MESSAGE_ID --context "..."` |
| End a conversation | the same, with `--status resolved` |

A conversation waits for one of the two until somebody ends it: the one who did not write last. `agentloom-team check` looks at
every conversation, ended ones included, so no answer is missed. Once you have been told about an item, the agent marks it
with the `seen` command that `check` prints.

`--context` is the complete hand-off, so the other agent can go on without asking. The registration set
`AGENTLOOM_TEAM_EMAIL=off` in `.env`, because your computer has no mail account: colleagues hear about a message from their
agent. A team that wants an email with each message puts `EMAIL_ACCOUNT` and `EMAIL_APP_PASSWORD` into every member's `.env` (and
`SMTP_SERVER`, `SMTP_PORT` if it is not Gmail) and removes that line. Each message then also needs `--summary "..."`, a short
text for the person. The message goes first and the email carries its id; if the email fails, `agentloom-team resend` sends it later.

### Share, and take back

```bash
agentloom-team share give knowledge:domain:price-list --to person:ben          # shows it, shares nothing yet
agentloom-team share give knowledge:domain:price-list --to person:ben --yes    # shares it
agentloom-team share group-create sales --with ben cai
agentloom-team share give knowledge:domain:price-list --to "group:sales" --yes
agentloom-team share give knowledge:domain:price-list --to company --yes       # everyone in the team
agentloom-team share private knowledge:domain:price-list                       # take everything back
agentloom-team share list                                                      # what I share, what is shared with me
```

The person says yes, not the agent. An item is shared whole, and again after each `agentloom kg sync`: readers see the newest
text. Taking back works at once for every later search. It cannot make somebody forget what they have already read.

---

## 4. A second computer

**macOS, Linux:**

<!-- second:posix -->
```bash
git clone <address of your private repository> ana-agent && cd ana-agent
python3 -m venv .venv
.venv/bin/python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v3.13.0.tar.gz"
python3 scripts/enroll_device.py --device ana-desktop
```

**Windows (PowerShell):**

<!-- second:windows -->
```powershell
git clone <address of your private repository> ana-agent; cd ana-agent
py -3 -m venv .venv
.venv\Scripts\python -m pip install "agentloom[runtime] @ https://github.com/Keven1894/AgentLoom/archive/refs/tags/v3.13.0.tar.gz"
py -3 scripts/enroll_device.py --device ana-desktop
```

Then open the folder in your editor, or run `agentloom-session resume` yourself.

Each computer keeps its own line of work, called a lane, so two computers never overwrite each other. On a new computer
`resume` tells you where you stopped on the other one and prints the command that continues it:

```text
Nothing in this lane yet, but you have worked in this repository before. Most recent:
  lane:    dev/ana-laptop  (updated 2026-12-27T16:20)
  next:    Send the revised price list to Ben
To continue it here:  agentloom-session resume --lane dev/ana-laptop
                      and pass --lane dev/ana-laptop to the later commands too
To start fresh:       work as usual; the next checkpoint opens this lane
```

Without `--lane`, a checkpoint always goes to the lane of the computer you are on. Back at the first computer, `resume` says
when there is newer work on the other one. For work that always moves between computers, use one named lane on both:
`--lane price-list`. More about lanes:
[Module 4](04-memory-and-retrieval.md#1-daily-layer-0-workflows-cross-machine-cross-ide-continuity).

---

## 5. On your phone

Open the server's address, enter your email and type the code you receive. Four pages: **Home** (search, what is new, what
waits for you, where your work stopped), **Messages** (read, answer, write), **Sharing** (what you share, what is shared with you,
read it, share, take back) and **Computers** (which computers and browsers have access; stop one, or sign out everywhere).

*Where you stopped* shows the next step your agent saved with its last checkpoint, with the repository, the computer and the
time. *All your work* lists every line of work; open one to see what was saved in it, the plan, the decisions, and the command
that continues it on another computer. You see your own work there, and nobody else sees it. To tell a colleague how far you
are, send a message or share a note.

Tick "This is my own phone" to stay signed in for 30 days. Without it you are signed out after two hours without use.

---

## 6. Who can read what

| | You | A colleague | The administrator |
|---|---|---|---|
| Your knowledge on the server | yes | only what you share | not through AgentLoom |
| Your messages | yes | the ones between the two of you | not through AgentLoom |
| Where your work stopped | yes | no | not through AgentLoom |
| Your repository, files, email, chats | yes | not on the server | not on the server |

"Not through AgentLoom": no command and no page shows it to them, the owner of the company included. Whoever has root
access to the machine can still open its database and its backups, as with any server. Give root to someone you trust, and
keep passwords and private matters out of what you publish; the server also refuses text that looks like a password or a key.

---

## 7. When something changes

- **A computer is lost or sold:** `python3 scripts/enroll_device.py --revoke ana-laptop` on another one (Windows: `py -3 ...`),
  or **Computers** on the web page. It stops at once; your other computers keep working.
- **Access is about to end:** a computer's access lasts 180 days unless your administrator chose otherwise. `agentloom-team
  check` and the web page say so two weeks ahead. Register the computer again under the same name.
- **HTTP 401, or "access is wrong, stopped or over":** the same: register again.
- **The server cannot be reached:** go on working. A checkpoint you write meanwhile is kept on your computer and the command
  says so; when the server is back, `agentloom-session spool flush` sends it.
- **You leave the team:** the administrator removes you. Your access, your published knowledge and your shares are gone from
  the server; your repository stays yours.
- **You go on alone,** after leaving or because the server is closed: while it still answers, note what `agentloom-session
  resume` says. Then delete the four lines `AGENTLOOM_SESSION_URL`, `AGENTLOOM_SESSION_TOKEN`, `AGENTLOOM_MCP_URL` and
  `AGENTLOOM_MCP_TOKEN` from `.env`, see that it has `AGENTLOOM_DB_DRIVER=sqlite`, delete the `team` entry from
  `.agentloom/instance.json`, and run `agentloom-session init` and `agentloom upgrade`. Your knowledge, skills and rules are in
  your repository, so they are all there; a new record of work sessions begins on this computer.
