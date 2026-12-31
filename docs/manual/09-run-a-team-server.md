# Module 9: Run a Team Server

**Who this is for:** the person who sets up AgentLoom for a company, a lab or a group, and looks after it.
**What the team gets from it:** [Module 8](08-working-as-a-team.md).

One small machine serves one team. One command installs everything; the only file you write is a short settings file.

---

## 1. Before you start

| You need | Notes |
|---|---|
| A machine with **Ubuntu 24.04 or 26.04**, used for nothing else | 2 GB of memory is enough for a small team; about 700 MB is in use when idle. At a cloud provider, or your own hardware |
| Permission for that machine to **send mail** | Some providers block it, on port 587 too: [DigitalOcean](https://docs.digitalocean.com/support/why-is-smtp-blocked/) on every machine, Linode on new accounts. Ask yours before you decide, or use a mail service that also listens on another port, such as 2525 |
| Root access to it (`sudo`) | |
| A **domain name** for it, such as `team.example.com` | An A record that points at the machine's fixed public address. At Cloudflare, *DNS only*, not *Proxied* |
| Ports **80 and 443** open from the internet, 22 for you | The certificate is requested and renewed through them. Nothing else needs to be open |
| A **mailbox that may send** | It sends the sign-in codes. Google Workspace or Gmail: an [app password](https://support.google.com/accounts/answer/185833). Any other SMTP server that takes a name and a password works too. Microsoft 365 [is ending that way of sending](https://techcommunity.microsoft.com/blog/exchange/updated-exchange-online-smtp-auth-basic-authentication-deprecation-timeline/4489835), so take another sender there |
| Each member's name and email address | The mailbox proves who they are, so it must be theirs alone |

Allow half an hour, most of it for the DNS record and the app password.

---

## 2. Install

On the server:

```bash
sudo -i
apt-get update && apt-get install -y python3-venv
V=0.14.0
python3 -m venv /opt/agentloom-team/versions/$V
/opt/agentloom-team/versions/$V/bin/pip install \
  "agentloom-runtime[server] @ https://github.com/Keven1894/agentloom-runtime/archive/refs/tags/v$V.tar.gz"
/opt/agentloom-team/versions/$V/bin/agentloom-team-server init
```

(`Could not get lock` in the first minutes: a new machine is installing its own updates. Wait a little and repeat the command.)

`init` writes `/etc/agentloom-team/team.toml`. Edit it: the team's id and name, the domain, the mailbox, the members. It
holds no passwords. An **id** cannot be changed later. A member's id is also the id of their agent: somebody who already has
an agent gets its id, which `agentloom show` prints; for everybody else choose a short one, in lower case.

```toml
[team]
id = "acme"
name = "Acme Services"
contact = "ana"                 # hears about new computers and failed backups
timezone = "America/New_York"

[server]
domain = "team.example.com"

[mail]
account = "robot@example.com"
server = "smtp.gmail.com"
port = 587

[[member]]
id = "ana"
name = "Ana Example"
email = "ana@example.com"
```

Then:

```bash
/opt/agentloom-team/versions/$V/bin/agentloom-team-server set-secret EMAIL_APP_PASSWORD    # asks; shows nothing
/opt/agentloom-team/versions/$V/bin/agentloom-team-server install
agentloom-team-server test-mail
```

`install` adds MySQL and Caddy from Ubuntu's own packages, creates the database, starts three services that only this
machine can reach, puts HTTPS in front of them, and schedules a nightly backup and an hourly check. The first time, it
waits for the domain's certificate, usually some seconds. It ends with a list of findings; every line should say `ok`, apart
from `backup copy` until you have done section 4. Run it again whenever you change the settings or a secret: it changes only
what differs, and it finishes what an interrupted run left.

Open `https://team.example.com` on your phone and sign in with your own address. If that works, the server is ready.

---

## 3. People

```bash
agentloom-team-server member add ben --name "Ben Example" --email ben@example.com
agentloom-team-server member invite ana           # prints what to send to somebody who is in team.toml already
agentloom-team-server member list                 # and which computers each one has registered
agentloom-team-server member revoke ben laptop    # stop one computer; without a name: all of them, and the web page
agentloom-team-server member remove ben           # Ben has left
```

`member add` prints what to send to the new person, and so does `member invite`. They register their own computers with a code
from their email; you never handle anybody's access. Removing someone ends their access at once and deletes their published
knowledge and shares. Their messages stay in their colleagues' conversations.

**Never give a used id to another person.** Old messages and work sessions belong to the id. `member add` refuses an id
under which the server still has anything, unless you say `--same-person`.

---

## 4. Backups

A backup is made every night, and before every upgrade and restore. It is unpacked and checked, once a week it is restored
into a scratch database and compared, and the contact gets an email when any of this fails. The ten newest are kept, and
one per day, week and month beyond that.

**Copy them off the machine**, or you lose them with it. In `team.toml`, name a command that copies one file; it runs after
every backup, for the backup and for `team.toml` itself:

```toml
[backup]
copy_command = ["rclone", "copy", "{file}", "remote:acme-backups"]
```

The files hold everyone's knowledge and messages, unencrypted. Use a private place, or a remote that encrypts. Run
`agentloom-team-server install` and then `agentloom-team-server backup`, and look whether the files arrived.

| To | Command |
|---|---|
| Back up now | `agentloom-team-server backup` |
| Prove that the newest one can be restored | `agentloom-team-server restore-test` |
| Go back to an earlier state | `agentloom-team-server restore FILE`, which explains; then with `--yes` |

A restore first loads the file into a database of its own and says what it holds; the services stop only then. If anything
breaks off, the state before comes back.

**The machine is gone.** First fetch the last backup made **before** the loss and the copied `team.toml`: a new server makes
and copies backups of its own, which are empty. Then prepare a new machine with section 2, using that `team.toml`, point the
domain at it, and run `agentloom-team-server restore FILE --yes`. Look at the line that says what the file holds. Members keep
working with the access they have. Computers that were stopped after that backup work again: look at `member list` and stop
them once more.

---

## 5. Upgrades

```bash
agentloom-team-server upgrade 0.15.0        # the version you want
```

It installs the new version beside the old one, makes a backup, switches, and checks that every service answers. If one
does not, it goes back to the version before, with the settings it ran with. Read the
[changelog](https://github.com/Keven1894/agentloom-runtime/blob/main/CHANGELOG.md) first.

Ubuntu's own updates are yours to install, as on any server. **Do not turn the machine into a newer Ubuntu release in place**
(`do-release-upgrade`): that replaces the Python the server runs on. Take a new machine and move to it as in section 4, "The
machine is gone", with a backup made just before.

---

## 6. Search by meaning (optional)

Search matches words, in any language, and no text leaves the server. To find things that are said in other words, set
`embedding_model = "text-embedding-3-small"` under `[search]`, then:

```bash
agentloom-team-server set-secret OPENAI_API_KEY
agentloom-team-server reindex                     # tries the key first; if it does not work, nothing changes
```

From then on every published item and every search is sent to OpenAI. Ask the team before you turn it on. To go back, remove
the line and run `reindex` again.

---

## 7. Looking after it

`agentloom-team-server check` shows what works and what does not. The hourly check mails the contact when something needs
attention: a service, the database or the public address does not answer, the certificate was not renewed, a backup is late,
the disk is nearly full, or `team.toml` cannot be read. Each problem at most once a day, from the second hour on.

| You see | Do |
|---|---|
| `domain ... has no DNS record` | Create the A record and wait until `dig +short team.example.com` shows the machine's address |
| `https does not work: there is no certificate for it yet` | Open ports 80 and 443 in the provider's firewall, then run `install` again: it asks for the certificate at once. `journalctl -u caddy -n 50` names the reason |
| `mail: no password`, or `test-mail` says that the password was refused | `set-secret EMAIL_APP_PASSWORD`, `install`, `test-mail`. Gmail wants an app password, not the one you sign in with |
| `test-mail` says that nothing answers at the mail server | The machine's provider blocks outgoing mail: section 1 |
| `test-mail` works, but nobody receives codes | Look in the spam folder; compare the addresses in `team.toml` |
| A service `does not answer` | `journalctl -u agentloom-team-mcp -n 50` (also `-session`, `-web`) |
| `database: does not answer` | `systemctl status mysql`, `journalctl -u mysql -n 50`; look at `df -h` too |
| `settings: team.toml or a secret changed` | Run `install` |
| `settings:` with a line of `team.toml` | Correct that line, then run `install`. Until then the server goes on with the settings it has, but its services do not start again after a restart |
| `database: a restore broke off` | The services stay stopped until `restore FILE --yes --discard-present` has succeeded. The message of the broken restore names the file with the last whole state |
| `backup copy: only on this machine` | Section 4 |

---

## 8. What is where, and who can reach it

| | |
|---|---|
| Settings, without passwords | `/etc/agentloom-team/team.toml` |
| The mail password, the database password, an API key if you use one | `/etc/agentloom-team/server.env`, root only |
| Program versions | `/opt/agentloom-team/versions/` |
| Backups | `/var/backups/agentloom-team/`, root only |
| Database | MySQL `agentloom_team`, reachable only from this machine |
| Open to the internet | Caddy on 80 and 443: `/` web page, `/mcp` agents, `/session` work sessions, `/health` |

- Without access a caller can do two things: ask for a code and hand one in. A code works for 15 minutes, five tries, once.
  The answer is the same whether or not the address belongs to a member.
- Each computer has its own access, stored as a hash, limited in time, ended by its owner or by you.
- The services run as a user without rights on the machine.
- No tool, page or command shows an administrator what members have not shared with them. Root on the machine can open the
  database; that is a matter of trust, not of settings.

**Limits.** One team per machine. No single sign-on. When the machine is down, agents keep working on their own computers;
search, messages and sharing wait until it is back, and a checkpoint written meanwhile is kept on the computer
([Module 8](08-working-as-a-team.md#7-when-something-changes)).

**Closing it for good.** Tell the members first: each notes where their work stopped and
[goes on alone](08-working-as-a-team.md#7-when-something-changes), with everything they know, which is in their own repository.
Make a last backup and keep it, because it is all that is left of messages and work sessions. Then delete the machine, its DNS
record, the app password and the copies elsewhere.
