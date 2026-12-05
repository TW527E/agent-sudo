# Security Policy / 安全政策

## Reporting / 回報

Please report vulnerabilities privately through
[GitHub Security Advisories](https://github.com/TW527E/agent-sudo/security/advisories/new),
not in a public issue.

請透過 [GitHub Security Advisories](https://github.com/TW527E/agent-sudo/security/advisories/new)
私下回報安全問題，不要開公開的 issue。

## In scope / 範圍內

- A process that is **not** under a granted, allowlisted app getting root through agent-sudo
- A grant outliving its scope: after the app exits, after `revoke`, after its TTL, or after the app execs another binary
- Forging or hiding entries in `agent-sudo log`
- `install.sh` leaving sudo broken or installing something other than what it validated

- 不在已授權、允許清單內程式底下的程序，透過 agent-sudo 取得 root
- 授權超出範圍：程式關閉後、`revoke` 後、TTL 到期後、或程式改執行別的執行檔後仍有效
- 偽造或隱藏 `agent-sudo log` 的紀錄
- `install.sh` 讓 sudo 無法使用，或安裝了和驗證過的內容不同的東西

## Out of scope / 範圍外

By design, anything running under a granted app is root, and processes of the
same uid are not isolated from each other (see the trust model in the README).

依設計，已授權程式底下的任何東西都等於 root，同一個使用者的程序彼此也沒有隔離（見 README 的信任模型）。
