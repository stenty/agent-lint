# E2E 端到端验证报告

**结论**：状态 `PASS`，共执行 11 项检查，失败 0 项。

| 用例 | 退出码 | 命中规则 |
| :--- | :--- | :--- |
| `compliant_check` | `0` | 无 |
| `compliant_accept` | `0` | 无 |
| `compliant_init` | `0` | 无 |
| `compliant_init_no_overwrite` | `0` | 无 |
| `compliant_init_force` | `0` | 无 |
| `compliant_after_init` | `0` | 无 |
| `compliant_non_python_check` | `0` | 无 |
| `violating_non_python_check` | `1` | AI003, NOCMT001, NOMOCK001 |
| `warning_check` | `0` | COMPLEX001, DOC001, DOC002, DOC003, DOC004 |
| `violating_accept` | `1` | ACC001, ACC002, ACC003, AI001, AI002, AI003, ENC001, GIT001, NOCMT001, NOHASH001, NOMOCK001, PARAM001, RUFF001, SEC001, UV001 |
| `self_check_accept` | `0` | DOC001, DOC003, DOC004 |
