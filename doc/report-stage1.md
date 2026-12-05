# 阶段一交付汇报：`agent-lint` 通用检查工具落地

**核心结论**：阶段一任务已全部收口。仓库完成 Git 与 `uv` 初始化、`agent-lint` 工具研发、`AGENTS.md` 精简至 9 条、外部 `pre-commit` 钩子入口修正，以及端到端验证。复验运行 `uv run python e2e/run_e2e.py` 全部通过（9 项检查 0 失败，`status: PASS`），`uv run agent-lint check .` 自检返回退出码 `0`（25 个文件，0 个 Error）。

---

## 一、这东西解决什么问题（大白话版）

以前团队把几十条代码规矩（比如“必须用 `uv`”“不准写单元测试”“不准留密钥和注释”）全塞在 `AGENTS.md` 里，靠人和 AI 自己记。人会疏忽，AI 对话一长也会忘。

现在我们把这些硬规矩做成了一道**自动安检门**，叫 `agent-lint`：

- **指令瘦身**：`AGENTS.md` 精简为 9 条，只留机器判不了的写作和协作原则。
- **机器兜底**：所有能用程序判定对错的规矩，全放进 `agent-lint`。在任何仓库门口跑一条 `agent-lint check .`，几秒内就能抓出违规行并给出改法。
- **跨仓库即插即用**：通过 `uv tool install` 全局安装后，外部项目无需修改自己的 `pyproject.toml`，`.pre-commit-config.yaml` 会直接调用 `agent-lint check .` 拦住问题代码。

---

## 二、安检门怎么检查代码

`agent-lint` 读一遍仓库文件后，按五道流水线依次排查：

1. **仓库卫生（`rules_repo.py`）**：查门牌和配置。核对是否用 `uv`（有无 `pyproject.toml`、`uv.lock`，是否偷用 `pip install`）、Git 与 `.gitignore` 是否就绪、JSON/TOML/YAML 语法是否合法，以及是否混入 Git 合并冲突标记（`AI002`）或明文密钥（`SEC001`）。
2. **Python 语法树（`rules_python.py`）**：用 `ast.parse()` 解析 Python 代码，精准拦截单元测试导入（`TEST001`）、hash/认证库（`NOHASH001`）、静默吞异常（`AI001`）、`NotImplementedError` 占位（`AI002`）、硬编码本机路径（`AI003`）、调试断点（`SEC001`），以及超长或嵌套过深的函数（`COMPLEX001`）。
3. **跨语言注释（`rules_comments.py`）**：扫描 Python、JS/TS、Go、Rust、C/C++、Java、Shell、SQL、HTML 等源码中的普通注释（`NOCMT001`），同时放行 Python 文档字符串（docstring）、脚本首行 `#!` 和字符串内的 `#` 号，避免误报。
4. **通用质量（`rules_ruff.py`）**：调用 `ruff` 与内置 `ruff.toml`，检查代码风格、潜在缺陷与圈复杂度（上限 10）。
5. **文档与验收（`rules_docs.py`、`rules_accept.py`）**：提醒 `doc/` 与汇报里的套话（`DOC001`）和缺少开头结论的问题（`DOC002`）；加上 `--accept` 参数时，强校验 `e2e/artifacts/` 工件、`report*.md` 和闭合 PlantUML 图是否齐全（`ACC001`-`ACC003`）。

---

## 三、阶段一交付清单

| 交付项 | 落地文件 | 状态 |
| :--- | :--- | :--- |
| 1. Git 与 `uv` 骨架 | `.git/`、`.gitignore`、`pyproject.toml`、`uv.lock` | 已初始化，`uv sync` 锁定 `ruff` |
| 2. 通用 CLI 工具 | `src/agent_lint/`（含 `cli.py`、规则模块与 `templates/`） | 支持 `check`、`check --accept`、`--json`、`init` |
| 3. 外部钩子模板 | `src/agent_lint/templates/pre-commit.yaml` | `entry` 已改为 `agent-lint check .`，适配全局安装 |
| 4. 根指令精简 | `AGENTS.md` | 已定稿为 9 条原则 |
| 5. 端到端验证与报告 | `e2e/run_e2e.py`、`e2e/artifacts/`、`doc/report-stage1.md` | 9 项用例全过，覆盖全部 14 条 Error 与 3 条 Warning |

---

## 四、评审问题修复与复验结果

针对评审意见，本轮修复了两处测试盲区与一处模板配置，并重新跑通全量验证：

1. **修复 Python 夹具语法错误**：`e2e/run_e2e.py` 生成违规样例 `bad_py.py` 时，`LOCAL_PATH` 改用原始字符串字面量 `r"..."`，消除了反斜杠转义触发的 `SyntaxError`，确保 `ast.parse()` 正常解析并真实命中 `AI001`、`AI002`、`AI003` 与 `NOHASH001`。
2. **修复冲突标记与勾子覆盖**：合并冲突标记放入已纳入扫描的 `src/conflict.js`（非未扫描的 `.txt`），端到端脚本显式断言 `src/conflict.js` 命中 `AI002`；`pre-commit.yaml` 去掉 `uv run` 前缀，直接执行 `agent-lint check .`。
3. **复验实测**：
   - `uv run python e2e/run_e2e.py` 退出码 `0`，`e2e/artifacts/e2e-report.json` 与 `e2e/artifacts/e2e-summary.md` 状态均为 `PASS`（9 项检查 0 失败，涵盖全合规、仅告警、全违规与仓库自检）。
   - `uv run agent-lint check .` 退出码 `0`，扫描 25 个文件，0 个 Error（仅 `doc/what-is-lint.md:83` 存在 1 条 `DOC001` 提示，本报告无任何告警）。
