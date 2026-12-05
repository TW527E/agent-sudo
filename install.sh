#!/bin/bash
# sudo ./install.sh [install|remove|purge|check]
#   AGENT_SUDO_USER=name  install for this user instead of $SUDO_USER
set -euo pipefail
cd -- "$(dirname -- "$0")"
SUDOERS=/etc/sudoers.d/50-agent-sudo
POLICY=/usr/share/polkit-1/actions/io.github.tw527e.agent-sudo.policy
HELPER=/usr/local/libexec/agent-sudo-helper

if [[ ${1:-} == check ]]; then
  exec ./agent-sudo-helper doctor
fi
[[ $EUID -eq 0 ]] || { echo "請用 sudo 執行 / run with sudo" >&2; exit 1; }

case ${1:-install} in
  install)
    user=${AGENT_SUDO_USER:-${SUDO_USER:-}}
    [[ -n $user && $user != root ]] || { echo "找不到要授權的使用者 / no target user: run with sudo, or set AGENT_SUDO_USER" >&2; exit 1; }
    if ! [[ $user =~ ^[a-z_][a-z0-9_-]*\$?$ ]] || ! id -u -- "$user" >/dev/null 2>&1; then
      echo "使用者名稱不合法 / invalid user name: $user" >&2; exit 1
    fi
    python3 -I -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' agent-sudo-helper \
      || { echo "agent-sudo-helper 語法錯誤 / syntax error" >&2; exit 1; }
    bash -n agent-sudo
    # Global config must already be valid, or we could not tell our error from it.
    visudo -c >/dev/null || { echo "現有的 sudoers 設定有錯，先修好再安裝 / existing sudoers config is invalid; fix it first" >&2; exit 1; }
    # Stage inside root-owned /etc/sudoers.d (sudo ignores names with a dot),
    # validate that exact file, then rename it into place.
    stage=/etc/sudoers.d/.agent-sudo.new
    backup=/etc/sudoers.d/.agent-sudo.bak
    rm -f "$stage"
    trap 'rm -f "$stage"' EXIT
    (umask 077; sed "s/@USER@/$user/" agent-sudo.sudoers >"$stage")
    chown root:root "$stage"; chmod 0440 "$stage"
    if ! visudo -cf "$stage" >/dev/null 2>&1; then
      # sudo < 1.9.8 and sudo-rs have no log_exit_status: drop it and say so.
      sed -i 's/, log_exit_status$//' "$stage"
      visudo -cf "$stage" >/dev/null || { echo "sudoers 範本驗證失敗 / sudoers template failed validation" >&2; exit 1; }
      echo "注意：這個 sudo 不支援 log_exit_status，agent-sudo log 不會顯示結束碼 / note: this sudo lacks log_exit_status; agent-sudo log will not show exit codes" >&2
    fi
    install -d -o root -g root -m 0755 /usr/local/libexec
    install -o root -g root -m 0755 agent-sudo-helper "$HELPER"
    install -o root -g root -m 0755 agent-sudo /usr/local/bin/agent-sudo
    [[ -e /etc/agent-sudo.conf ]] || install -o root -g root -m 0644 agent-sudo.conf /etc/agent-sudo.conf
    install -o root -g root -m 0644 io.github.tw527e.agent-sudo.policy "$POLICY"
    rm -f "$backup"
    [[ -e $SUDOERS ]] && cp -p "$SUDOERS" "$backup"
    mv -f "$stage" "$SUDOERS"
    if ! visudo -c >/dev/null; then
      if [[ -e $backup ]]; then mv -f "$backup" "$SUDOERS"; else rm -f "$SUDOERS"; fi
      echo "sudoers 驗證失敗，已還原先前的規則 / sudoers validation failed; previous rule restored" >&2; exit 1
    fi
    rm -f "$backup"
    echo -e "已為 $user 安裝。在 Agent 裡執行 agent-sudo grant 開始；agent-sudo doctor 可檢查狀態。\nInstalled for $user. Run agent-sudo grant inside the agent app; agent-sudo doctor checks the setup."
    ;;
  remove|purge)
    rm -f "$SUDOERS" /etc/sudoers.d/.agent-sudo.new /etc/sudoers.d/.agent-sudo.bak "$POLICY" /usr/local/bin/agent-sudo "$HELPER"
    rm -rf /run/agent-sudo
    rmdir --ignore-fail-on-non-empty /usr/local/libexec 2>/dev/null || true
    if [[ $1 == purge ]]; then
      rm -f /etc/agent-sudo.conf
      echo "已移除（含 /etc/agent-sudo.conf）。/ Removed, including /etc/agent-sudo.conf."
    else
      echo "已移除。保留 /etc/agent-sudo.conf；用 purge 一併刪除。/ Removed. Kept /etc/agent-sudo.conf; use purge to delete it too."
    fi
    ;;
  *) echo "usage: sudo $0 [install|remove|purge|check]" >&2; exit 64 ;;
esac
