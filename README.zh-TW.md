# agent-sudo

[English](README.md) · **繁體中文**

讓 AI Agent 程式（Claude 桌面版、ChatGPT/Codex…）在 Linux 上只要**同意一次**就能執行 root 指令。你在一般的 polkit 視窗同意一次（密碼或指紋、臉部辨識），之後在這個程式底下執行的 `agent-sudo` 指令都以 root 執行，不再詢問，直到程式關閉，或到了你設定的時限。

Agent 的 shell 沒有終端機，一般的 `sudo` 沒辦法問密碼。`agent-sudo` 給 Agent 一條受控、有紀錄的路，而不是直接給 `NOPASSWD: ALL`。

```console
$ agent-sudo grant --ttl 2h        # 跳出 polkit 視窗，只問這一次
agent-sudo: 已授權 claude-desktop (pid 4242)，2h 內或關閉前不再詢問。
$ agent-sudo pacman -S --noconfirm htop
$ agent-sudo log 5
```

## 需求

- 有 `/proc` 的 Linux、polkit（`pkexec`）、sudo、Python 3（已測試 3.11 以上）、bash
  （sudo 1.9.8 以上才會記錄結束碼；較舊的 sudo 或 sudo-rs，安裝程式會略過這項）
- `agent-sudo log` 需要 systemd-journald

## 安裝

```bash
git clone https://github.com/TW527E/agent-sudo.git
cd agent-sudo
sudo ./install.sh          # 為 $SUDO_USER 安裝（可用 AGENT_SUDO_USER=名稱 指定）
agent-sudo doctor          # 檢查
```

接著在 `/etc/agent-sudo.conf` 列出你信任的 Agent 程式（執行檔路徑，可用萬用字元，一行一個）。預設是 Claude 桌面版和 ChatGPT：

```
/usr/lib/claude-desktop/claude-desktop
/usr/lib/chatgpt/ChatGPT
```

移除：`sudo ./install.sh remove`（保留設定檔），或 `purge`（連設定檔一起刪）。

### Agent 技能檔

[`skill/agent-sudo/SKILL.md`](skill/agent-sudo/SKILL.md) 告訴 Agent 怎麼用這個工具，以及哪些事仍要先問你。Claude Code 請複製到 `~/.claude/skills/agent-sudo/`，Codex 請複製到 `~/.codex/skills/agent-sudo/`。

## 指令

| 指令 | |
|---|---|
| `agent-sudo grant [--ttl 2h]` | 跳出一次 polkit 視窗；授權到程式關閉，或到時限（1 分鐘～30 天） |
| `agent-sudo approve [PID] [--ttl 2h]` | 從 SSH 或終端機以互動式 `sudo -k` 授權執行中的允許清單 Agent（不需本機桌面視窗） |
| `agent-sudo 指令...` | 以 root 執行，結束碼就是該指令的結束碼 |
| `agent-sudo -- 指令...` | 同上；指令名稱和子命令撞名時使用 |
| `agent-sudo status [--json]` | 這個程式的授權狀態（0＝已授權，1＝未授權） |
| `agent-sudo list [--json]` | 你所有有效的授權 |
| `agent-sudo revoke [--all]` | 立刻撤銷這個程式的授權，或你全部的授權 |
| `agent-sudo log [N]` | 最近 N 筆紀錄：授權、指令、結束碼 |
| `agent-sudo doctor` | 檢查安裝與目前環境 |
| `agent-sudo version` | |

管線和重新導向是在你自己的 shell 裡執行的，要包起來：
`agent-sudo bash -c 'cmd > /etc/file'` 或 `… | agent-sudo tee /etc/file`。

## 運作方式

```
Agent 程式（在允許清單內，例如 claude-desktop）   ← 授權綁在這個程序上
 └─ shell ─ … ─ agent-sudo 指令
                 └─ sudo -n agent-sudo-helper run -- 指令   （NOPASSWD 只開放 helper）
                      └─ 以 root exec 指令                  （上層程序有有效授權才放行）
```

- **授權**（`pkexec`，`auth_admin`）：helper 以 root 身分重新從程序樹找出 Agent 程式，和視窗顯示的名稱、pid 不同就拒絕。它把程式的 `pid-啟動時間`、執行檔的 device/inode、你的 uid 和選用的期限記在 `/run/agent-sudo`（只有 root 能讀，重開機清空）。
- **SSH 遠端授權**（`agent-sudo approve [PID] [--ttl DUR]`）：當 Agent 跑在沒有本機桌面 seat 的遠端或 headless session 時，你在自己的 SSH 終端機執行 `agent-sudo approve`（不帶 PID 會列出執行中的允許清單 Agent 讓你挑）。`approve` 刻意**不加入** `NOPASSWD` sudoers，透過 `sudo -k` 強制要求新鮮的互動驗證，並以 root 重新驗證目標 PID 屬於 `SUDO_UID` 且符合 `/etc/agent-sudo.conf`，稽核日誌會標記 `via=sudo`。
- **執行**（只對 helper 開放 `sudo NOPASSWD`）：呼叫者的上層程序必須有同一個 uid 的授權，而且該程序的啟動時間沒變、執行檔沒變、還沒過期。
- 往上找父程序時，每一層讀完都會回頭和子程序確認，被回收再利用的 pid 無法冒充進來。
- 時限用 `CLOCK_BOOTTIME` 計算，改系統時鐘無法延長。
- 所有授權讀寫都有加鎖。
- 指令只從固定的 `PATH` 找，環境變數由 sudo 重設。helper 直接 `exec` 指令，所以 sudo 的訊號轉送和工作控制都照常運作。
- 每次授權和指令都記到 journal（`authpriv`，標籤 `agent-sudo-helper`），sudo 的 `log_exit_status` 記下每個結束碼。`agent-sudo log` 只採信 journald 自己填入的 `_UID`/`_EXE` 欄位，其他程序無法偽造紀錄。

## 信任模型（請先看）

這是一個刻意取捨的便利工具。**在已授權程式底下執行的任何東西都等於 root**，而且同一個使用者的程序彼此沒有隔離：能控制這個程式的東西（例如 `ptrace`）也能用這個授權。用 `--ttl` 和 `revoke` 把授權時間縮短。如果這樣不能接受，請讓 Agent 用另一個使用者帳號執行。

已知限制：

- 程式在兩次檢查之間換成別的執行檔又換回來，偵測不到。
- 程式執行中被套件升級後，`/proc/PID/exe` 會變成 `…（deleted）`，不再符合允許清單。重開程式後才能再授權（已有的授權仍有效）。

回報安全問題請見 [SECURITY.md](SECURITY.md)。

## 開發

```bash
make test     # 不需 root 的單元測試
make lint     # bash -n、shellcheck（若有安裝）、visudo -cf、xmllint
```

## 授權條款

[MIT](LICENSE)
