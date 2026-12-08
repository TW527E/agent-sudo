# Changelog

## 2.2.0 — 2026-12-08

### Added / 新增
- `agent-sudo approve [PID] [--ttl DURATION]`: authorize a running allowlisted agent app from an SSH or terminal session via fresh interactive `sudo -k` (intentionally excluded from `NOPASSWD` sudoers; polkit policy remains strictly active-seat only) / 新增 `approve` 子命令，可從 SSH 或終端機以互動式 `sudo -k` 授權執行中的允許清單 Agent
- Interactive app picker when `agent-sudo approve` is called without a PID (collapses Electron/child processes to their topmost allowlisted app root, shows cgroup scope, uptime, and grant status) / 不帶 PID 時互動列出執行中的允許清單 Agent
- Helpful SSH `agent-sudo approve <PID>` hint when `agent-sudo grant` fails with exit 127 (non-seat/headless session) / `grant` 無法開啟桌面驗證時提示 SSH 授權指令
- Audit log (`via=pkexec` / `via=sudo`) and `status`/`list --json` `"via"` field / 日誌與 JSON 狀態標記授權來源

## 2.1.0 — 2026-12-05

### Added / 新增
- `grant --ttl DURATION` (1m–30d), enforced with `CLOCK_BOOTTIME` / 授權時限，用開機計時判斷
- `status --json`, `list [--json]`, `revoke --all`, `log [N]`, `doctor`, `version`, `--` separator
- Exit codes audited through sudo `log_exit_status` / 用 sudo 記錄每個指令的結束碼
- Templated sudoers (`@USER@`), `install.sh check|purge`, staged sudoers install with rollback
- Unit tests, CI, bilingual docs / 單元測試、CI、中英文文件

### Fixed / 修正
- Commands inherited an ignored `SIGPIPE` from Python, so `agent-sudo cat big | head` hit EPIPE / 指令繼承了被忽略的 SIGPIPE
- Race-safe parent walk: a recycled pid can no longer splice a foreign process into the chain / 父程序鏈不會被回收的 pid 冒充
- Grant records the exact executable that passed the allowlist (device/inode), and stops working if the app execs another binary / 授權記錄通過檢查的執行檔本身
- Concurrent helpers could crash on pruning or read a half-written grant; all access is now locked and writes are atomic / 併發時的崩潰與半寫入
- `agent-sudo log` only trusts journald-set fields / 日誌不可偽造

## 1.0.0

- Initial version: one pkexec approval per agent app, valid until the app exits / 初版
