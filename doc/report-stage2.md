# 阶段二交付报告：`agent-lint` 规则升级与跨语言复用改造

**核心结论**：`agent-lint` 阶段二 6 项交付已全部完成。规则模块完成 `UV001`、`NOMOCK001`、`NOCMT001`、`PARAM001`、`DOC003`、`DOC004` 与 `ACC002` 改造，本仓库 Python docstring 与内部默认参数已清理，`AGENTS.md` 定稿为 12 条，`README.md` 已补充非 Python 项目复用说明。端到端脚本 `e2e/run_e2e.py` 运行 11 项检查全部通过（退出码 `0`，失败 `0` 项），仓库自检 `uv run agent-lint check . --accept` 返回退出码 `0`（0 Error）。

---

## 一、规则变更明细

| 规则编号 | 级别 | 变更内容 | 实现位置 |
| :--- | :--- | :--- | :--- |
| `UV001` | `ERROR` | 仅对 Python 主语言项目启用（根目录含 Python 标志文件或 `.py` 占比 >= 50%），非 Python 项目跳过全部 `UV001` 检查 | [rules_repo.py](file:///D:/Code/lint/src/agent_lint/rules_repo.py) |
| `NOMOCK001` | `ERROR` | 替代原 `TEST001`，放开普通测试命名与 `unittest`/`pytest` 导入；拦截 Python Mock 导入、`mocker`/`monkeypatch` 夹具、Mock/patch 调用，以及 JS/TS/Go/Rust/Java/C# 中的常见 Mock 接口 | [rules_python.py](file:///D:/Code/lint/src/agent_lint/rules_python.py) |
| `NOCMT001` | `ERROR` | 禁止 Python docstring 与跨语言普通注释（含 `# noqa`、`# type: ignore`、空 `WHY:`）；仅放行含非空说明的 `WHY:` 动因注释与首行 `#!` shebang | [rules_comments.py](file:///D:/Code/lint/src/agent_lint/rules_comments.py)、[rules_python.py](file:///D:/Code/lint/src/agent_lint/rules_python.py) |
| `PARAM001` | `ERROR` | 检查以 `_` 开头且非双下划线魔术方法的 Python 内部函数，禁止设置位置参数或关键字参数默认值 | [rules_python.py](file:///D:/Code/lint/src/agent_lint/rules_python.py) |
| `COMPLEX001` | `WARN` | 维持圈复杂度上限 10、单函数行数上限 60 与嵌套深度上限 4 | [rules_python.py](file:///D:/Code/lint/src/agent_lint/rules_python.py)、[rules_ruff.py](file:///D:/Code/lint/src/agent_lint/rules_ruff.py) |
| `DOC003` | `WARN` | 扫描 `doc/` 与 `report*.md` 正文（跳过代码块、引用块与行内代码），提醒禁用对比句式 | [rules_docs.py](file:///D:/Code/lint/src/agent_lint/rules_docs.py) |
| `DOC004` | `WARN` | 扫描 `doc/` 与 `report*.md` 正文（跳过代码块、引用块与行内代码），提醒防御性表达与否定式限定词表 | [rules_docs.py](file:///D:/Code/lint/src/agent_lint/rules_docs.py) |
| `ACC002` | `ERROR` | 将缺失报告的提示文案更新为“根目录或 doc/ 下缺少非空的阶段报告 (report*.md)” | [rules_accept.py](file:///D:/Code/lint/src/agent_lint/rules_accept.py) |

---

## 二、仓库清理与文档更新

1. **内部违规清理**：删除 `src/agent_lint/*.py` 与 [run_e2e.py](file:///D:/Code/lint/e2e/run_e2e.py) 中的全部 Python docstring；移除 `_max_nesting_depth` 的 `depth` 默认值，由 `_check_function_complexity` 显式传入 `0`；拆分 `_scan_ast_node` 与 `_check_string_literal`，消除 `_scan_python_ast` 的 `COMPLEX001` 复杂度告警。
2. **根指令更新**：将 [AGENTS.md](file:///D:/Code/lint/AGENTS.md) 更新为 12 条定稿版本，保留 [amend00.md](file:///D:/Code/lint/amend00.md) 原样未改动。
3. **使用说明更新**：在 [README.md](file:///D:/Code/lint/README.md) 接入流程中补充 `git init` 步骤、非 Python 项目免 `uv` 复用说明及阶段二规则速览表。

---

## 三、端到端验证与自检结果

1. **验证夹具覆盖**：[run_e2e.py](file:///D:/Code/lint/e2e/run_e2e.py) 覆盖合规 Python 夹具（含无 Mock `unittest` 集成测试、`WHY:` 注释、公有函数默认值、魔术方法默认值、无默认值的内部函数）、合规非 Python 夹具（Go/TS 与 1 个占比低于 50% 的辅助 `.py` 脚本，未触发 `UV001`）、非 Python 违规夹具（命中 `NOCMT001`、`NOMOCK001`、`AI003`，未触发 `UV001`）、告警夹具（命中 `COMPLEX001` 与 `DOC001`-`DOC004`）、全量违规夹具（命中全部 15 条 Error/Accept 规则）及本仓库验收自检。
2. **验证命令与工件**：
   - `uv run python e2e/run_e2e.py` 退出码 `0`，11 项检查全部通过，结果已写入 [e2e-report.json](file:///D:/Code/lint/e2e/artifacts/e2e-report.json) 与 [e2e-summary.md](file:///D:/Code/lint/e2e/artifacts/e2e-summary.md)。
   - `uv run agent-lint check . --accept` 退出码 `0`，0 个 Error（仅存量文档 [what-is-lint.md](file:///D:/Code/lint/doc/what-is-lint.md) 第 83 行存在 1 条 `DOC001` 告警，本报告无告警）。
