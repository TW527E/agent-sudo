---
name: agent-sudo
description: How to get root on this machine. Use whenever a command needs root, sudo, pkexec or elevated privileges — installing packages (pacman, yay), editing /etc, systemctl on system units, mounting, chown/chmod of root files, or any "permission denied" that needs root. Plain sudo does not work from an agent shell here; use agent-sudo.
---

# Getting root on this machine: agent-sudo

Your shell has no terminal, so plain `sudo` cannot ask for a password and fails. Use `agent-sudo`, which the user set up for agents.

## How it works

- The user approves **once** per agent app (Claude desktop, Codex app). After that, every `agent-sudo` command started under that app runs as root without asking, until the app is closed.
- The approval is tied to the running app process. Closing the app ends it, and a reboot clears it. If the user wants a time limit too, `agent-sudo grant --ttl 2h` (1m–30d) also ends it when the time is up.

## Steps

1. Check: `agent-sudo status`. Exit 0 means granted, exit 1 means not granted.
2. If not granted, tell the user in one line that a dialog is about to ask them to allow root until the app is closed, then run `agent-sudo grant`. They approve with face recognition or their password.
   - Exit 126 means the user declined or cancelled. Do not retry on your own: ask them, or do the task without root.
   - Exit 127 (e.g., running in a remote Hub / headless / non-seat session where desktop polkit cannot prompt) prints an `agent-sudo approve <pid>` hint. Relay that command to the user so they can approve it from their SSH terminal (never try to run `agent-sudo approve` yourself), and wait for them to confirm before checking `agent-sudo status`.
   - "not running under an allowlisted agent app" means this app is not listed in `/etc/agent-sudo.conf`. Tell the user and stop.
3. Run commands: `agent-sudo <command> [args...]`, for example `agent-sudo pacman -S --noconfirm htop`. The exit code is the command's own.
   - If a command is literally named `grant`, `approve`, `status`, `list`, `revoke`, `log`, `doctor` or `version`, use `agent-sudo -- <command>`.
   - "not granted (or expired)" in the middle of work means the grant ended (time limit, revoke, or app restart). Go back to step 2.

## Other commands

- `agent-sudo status --json` / `agent-sudo list [--json]`: machine-readable grant details (app, pid, expiry).
- `agent-sudo log [N]`: the last N audit events (grants, root commands, exit codes).
- `agent-sudo doctor`: checks the install and whether this app is allowlisted. Run it when something fails unexpectedly and show the user the ✗ lines.

## Rules for commands

- Pipes, redirects and `&&` are not covered by `agent-sudo` on its own, because your shell runs them as you. Use one of these:
  - `agent-sudo bash -c 'cmd1 && cmd2 > /etc/file'`
  - `printf '%s\n' "line" | agent-sudo tee /etc/file >/dev/null`
- Command names resolve only from `/usr/local/sbin:/usr/local/bin:/usr/bin`, not your PATH. For anything else, pass an absolute path.
- The working directory is kept. The environment is reset, so pass anything you need explicitly in the command.
- Do not use plain `sudo` or `pkexec` directly, and do not try other ways to get root.

## Boundaries

- Never edit `/etc/agent-sudo.conf`, `/etc/sudoers.d/50-agent-sudo`, `/usr/local/libexec/agent-sudo-helper`, `/usr/local/bin/agent-sudo` or the agent-sudo polkit policy, and never remove or weaken these protections. Changing how much access you get is the user's decision.
- Having root does not change what needs the user's OK. Before anything destructive or hard to undo (deleting data, partitioning or formatting, bootloader, removing packages others depend on, security settings), ask first, as you would without root.
- Every command and its exit code are logged (`agent-sudo log`). When you report back, say which commands you ran as root.
- When the root work is finished and the user wants it closed, `agent-sudo revoke` ends the grant immediately (`--all` ends every grant of this user).
