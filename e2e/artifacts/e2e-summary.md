# E2E 端到端验证报告

**结论**：状态 `PASS`，共执行 9 项检查，失败 0 项。

| 用例 | 退出码 | 命中规则 |
| :--- | :--- | :--- |
| `compliant_check` | `0` | 无 |
| `compliant_accept` | `0` | 无 |
| `compliant_init` | `0` | 无 |
| `compliant_init_no_overwrite` | `0` | 无 |
| `compliant_init_force` | `0` | 无 |
| `compliant_after_init` | `0` | 无 |
| `warning_check` | `0` | COMPLEX001, DOC001, DOC002 |
| `violating_accept` | `1` | ACC001, ACC002, ACC003, AI001, AI002, AI003, ENC001, GIT001, NOCMT001, NOHASH001, RUFF001, SEC001, TEST001, UV001 |
| `self_check` | `0` | DOC001 |
