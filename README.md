# agent-sudo

**English** · [繁體中文](README.zh-TW.md)

Let an AI agent app (Claude desktop, ChatGPT/Codex, …) run root commands on
Linux after **one** approval. You approve once in the normal polkit dialog
(password or fingerprint/face); from then on every `agent-sudo` command started
under that app runs as root without asking, until the app exits — or an optional
time limit passes.

Agent shells have no terminal, so plain `sudo` cannot ask for a password.
`agent-sudo` gives the agent a supervised, logged path instead of a blanket
`NOPASSWD: ALL`.

```console
$ agent-sudo grant --ttl 2h        # polkit dialog, once
agent-sudo: 已授權 claude-desktop (pid 4242)，for 2h or until it exits…
$ agent-sudo pacman -S --noconfirm htop
$ agent-sudo log 5
```

## Requirements

- Linux with `/proc`, polkit (`pkexec`), sudo, Python 3 (tested on 3.11+), bash
  (sudo ≥ 1.9.8 also logs exit codes; on older sudo or sudo-rs the installer leaves that out)
- systemd-journald for `agent-sudo log`

## Install

```bash
git clone https://github.com/TW527E/agent-sudo.git
cd agent-sudo
sudo ./install.sh          # installs for $SUDO_USER (AGENT_SUDO_USER=name to override)
agent-sudo doctor          # verify
```

Then list the agent apps you trust in `/etc/agent-sudo.conf` (executable path
globs, one per line). The defaults are Claude desktop and ChatGPT:

```
/usr/lib/claude-desktop/claude-desktop
/usr/lib/chatgpt/ChatGPT
```

Uninstall with `sudo ./install.sh remove` (keeps the config) or `purge`.

### Agent skill

[`skill/agent-sudo/SKILL.md`](skill/agent-sudo/SKILL.md) teaches an agent how
to use the tool and what it must still ask you first. For Claude Code, copy it
to `~/.claude/skills/agent-sudo/`; for Codex, to `~/.codex/skills/agent-sudo/`.

## Commands

| Command | |
|---|---|
| `agent-sudo grant [--ttl 2h]` | One polkit dialog. The grant lasts until the app exits, or the TTL (1m–30d) |
| `agent-sudo approve [PID] [--ttl 2h]` | Approve a running allowlisted agent app from SSH or a terminal via interactive `sudo -k` (no desktop polkit dialog needed) |
| `agent-sudo CMD...` | Run CMD as root. The exit code is CMD's |
| `agent-sudo -- CMD...` | Same, for a CMD named like a subcommand |
| `agent-sudo status [--json]` | This app's grant (exit 0 granted, 1 not) |
| `agent-sudo list [--json]` | All your live grants |
| `agent-sudo revoke [--all]` | End this app's grant now, or all of yours |
| `agent-sudo log [N]` | Last N audit events: grants, commands, exit codes |
| `agent-sudo doctor` | Check the install and the current environment |
| `agent-sudo version` | |

Pipes and redirects run in your own shell, so wrap them:
`agent-sudo bash -c 'cmd > /etc/file'` or `… | agent-sudo tee /etc/file`.

## How it works

```
agent app (allowlisted, e.g. claude-desktop)      ← grant is tied to this process
 └─ shell ─ … ─ agent-sudo CMD
                 └─ sudo -n agent-sudo-helper run -- CMD   (NOPASSWD for the helper only)
                      └─ exec CMD as root                  (only if an ancestor holds a live grant)
```

- **Grant** (`pkexec`, `auth_admin`): the helper re-derives the agent app from
  the process tree as root and refuses if it differs from the name/pid shown in
  the dialog. It records the app's `pid-starttime`, the executable's device and
  inode, your uid and an optional deadline in `/run/agent-sudo` (root-only,
  cleared at reboot).
- **Remote / SSH approve** (`agent-sudo approve [PID] [--ttl DUR]`): for remote
  or headless agent sessions where desktop polkit cannot prompt, you run
  `agent-sudo approve` from your own SSH terminal. `approve` is intentionally
  **not** in `NOPASSWD` sudoers — it invokes `sudo -k` to require fresh
  interactive authentication, verifies the target PID belongs to `SUDO_UID` and
  matches `/etc/agent-sudo.conf`, and records the grant with `via=sudo` in the
  audit log.
- **Run** (`sudo NOPASSWD` on the helper only): allowed only if an ancestor of
  the caller has a grant for the same uid, still has the same start time, still
  runs the same executable, and has not passed its deadline.
- The parent chain is walked race-safely: each parent is re-confirmed against
  its child after reading it, so a recycled pid cannot splice in a foreign
  process.
- TTLs use `CLOCK_BOOTTIME`, so changing the wall clock cannot extend them.
- All grant reads and writes are serialized with a lock.
- Commands resolve from a fixed `PATH` and sudo resets the environment. The
  helper `exec`s the command, so sudo's signal relay and job control apply.
- Every grant and command goes to the journal (`authpriv`, tag
  `agent-sudo-helper`), and sudo's `log_exit_status` records each exit code.
  `agent-sudo log` filters on journald's trusted `_UID`/`_EXE` fields, so other
  processes cannot forge entries into it.

## Trust model — read this

This is a convenience tool with a deliberate trade-off. **Anything running under
a granted app is root**, and processes of your own uid are not isolated from
each other: something that can control the app (e.g. `ptrace`) can use the
grant too. Keep the window short with `--ttl` and `revoke`. If that is not
acceptable, run the agent under its own user account.

Known limits:

- An app that execs another binary and then back between two checks is not
  detected.
- After the app's package is upgraded while it runs, its `/proc/PID/exe` reads
  `… (deleted)` and no longer matches the allowlist. Restart the app to grant
  again (an existing grant keeps working).

See [SECURITY.md](SECURITY.md) to report a vulnerability.

## Development

```bash
make test     # unprivileged unit tests
make lint     # bash -n, shellcheck (if installed), visudo -cf, xmllint
```

## License

[MIT](LICENSE)
