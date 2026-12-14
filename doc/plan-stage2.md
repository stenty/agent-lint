# `agent-lint` 阶段二改造规划书

**核心结论**：本阶段按 [amend00.md](file:///D:/Code/lint/amend00.md) 与跨语言复用需求改造 `agent-lint` 及 [AGENTS.md](file:///D:/Code/lint/AGENTS.md)，完成 6 项规则变更（`UV001`、`NOMOCK001`、`NOCMT001`、`PARAM001`、`DOC003`、`DOC004`），同步清理本仓库现有 docstring，更新端到端测试、文档与阶段二报告。

---

## 一、交付清单

执行端按顺序完成以下 6 项交付：

1. **改造规则模块（`src/agent_lint/`）**：按本文第二节实现全部规则调整。
2. **清理本仓库自身违规**：
   - 删除 `src/agent_lint/*.py` 与 `e2e/run_e2e.py` 中全部 Python docstring。
   - 修复内部函数默认参数（如 `rules_python.py` 中 `_max_nesting_depth` 的 `depth` 默认值，改为调用方显式传入 `0`）。
3. **更新根目录 [AGENTS.md](file:///D:/Code/lint/AGENTS.md)**：替换为本文第三节定稿的 12 条内容。
4. **更新 [README.md](file:///D:/Code/lint/README.md)**：
   - 在新项目接入步骤前补入 `git init`。
   - 说明非 Python 项目复用方式（全局安装后直接运行，目标项目无需配置 `uv`）。
   - 更新规则速览表，与本阶段规则一致。
5. **升级并运行端到端验证（`e2e/run_e2e.py`）**：按本文第四节补充非 Python 项目夹具与新规则断言，重新生成 `e2e/artifacts/e2e-report.json` 与 `e2e/artifacts/e2e-summary.md`，确认 `uv run python e2e/run_e2e.py` 退出码为 `0` 且 `uv run agent-lint check . --accept` 为 0 Error。
6. **输出阶段报告**：在 `doc/report-stage2.md` 写入阶段二报告（平实客观技术文档语体，结论先行，无口语词、比喻、翻译腔、对比句式及否定式限定）。

---

## 二、规则改造规格

### 1. `UV001`（`ERROR`，`src/agent_lint/rules_repo.py`）— 限定 Python 主语言项目

仅在目标仓库属于 Python 主语言项目时启用 `UV001`：

- **判定条件**（满足任一条即判定为 Python 主语言项目）：
  1. 根目录存在 Python 项目或依赖标志文件：`pyproject.toml`、`setup.py`、`setup.cfg`、`requirements.txt`、`Pipfile`、`poetry.lock`、`environment.yml`。
  2. 仓库内 `SOURCE_EXTENSIONS` 源码文件中，`.py` 文件数量 > 0 且占比 >= 50%（`py_count * 2 >= total_src`）。
- **非 Python 项目行为**：不满足上述条件时（例如纯 Go/TS/Rust 项目，或非 Python 项目中仅含少量 `.py` 辅助脚本且无 Python 项目标志文件），跳过 `UV001` 全部检查。
- **Python 主语言项目行为**：保持原有检查（要求 `pyproject.toml` 与 `uv.lock`，禁止非 `uv` 依赖文件及脚本中的 `pip install`/`poetry `/`conda `/`python -m venv`）。

### 2. `TEST001` 替换为 `NOMOCK001`（`ERROR`，`src/agent_lint/rules_python.py`）

- 移除原有 `TEST001`（放开 `e2e/` 之外的测试文件命名及 `unittest`/`pytest` 导入限制）。
- 新增 `NOMOCK001`（`ERROR`），严禁测试与业务代码中引入 Mock：
  - **Python AST 检查**：
    - 禁止导入模块：`unittest.mock`、`mock`、`pytest_mock`、`responses`、`respx`、`freezegun`、`httpretty`、`vcr`、`flexmock`、`mox`；同时拦截 `from unittest import mock`。
    - 禁止函数参数使用 pytest Mock 夹具名：`mocker`、`monkeypatch`。
    - 禁止调用 Mock 构造与打补丁接口：`Mock`、`MagicMock`、`AsyncMock`、`NonCallableMock`、`NonCallableMagicMock`、`PropertyMock`、`create_autospec`、`patch`（直接调用或属性调用），以及 `monkeypatch` 上的方法调用。
  - **跨语言源码检查**（`.js`/`.jsx`/`.ts`/`.tsx`/`.mjs`/`.cjs`/`.go`/`.rs`/`.java`/`.cs`）：
    - 正则拦截常见 Mock 调用与导入：`jest.mock(`、`jest.spyOn(`、`vi.mock(`、`vi.spyOn(`、`sinon.`、`gomock`、`mockall`、`Mockito.`。

### 3. `NOCMT001`（`ERROR`，`src/agent_lint/rules_comments.py` + `src/agent_lint/rules_python.py`）

- **禁止 Python docstring**：
  - Python AST 检查 `ast.Module`、`ast.ClassDef`、`ast.FunctionDef`、`ast.AsyncFunctionDef` 的首条语句；若为 `ast.Expr` 且 `value` 为 `str` 类型 `ast.Constant`，报 `NOCMT001`（`ERROR`）。
- **普通注释仅放行 `WHY:` 动因注释与首行 `#!`**（全语言统一规则）：
  - 放行判定函数：提取注释正文（去掉注释起止标记 `#`、`//`、`/*`、`*/`、`--`、`<!--`、`-->` 及首尾空白），仅当正文以 `WHY:` 开头且 `WHY:` 后存在非空说明文本时放行。
  - `.py`、`sh`/`bash`/`zsh`/`ps1`/`rb`/`r`：仍放行第 1 行 `#!` shebang。
  - 其余全部普通注释（含 `# noqa`、`# type: ignore`、空壳 `# WHY:`）一律报 `NOCMT001`（`ERROR`）。

### 4. `PARAM001`（`ERROR`，`src/agent_lint/rules_python.py`）

- Python AST 检查 `ast.FunctionDef` 与 `ast.AsyncFunctionDef`：
  - 判定内部函数：`node.name.startswith("_")` 且排除魔术方法（不同时满足 `startswith("__")` 与 `endswith("__")`）。
  - 若 `node.args.defaults` 非空或 `node.args.kw_defaults` 含非 `None` 项，报 `PARAM001`（`ERROR`，“内部函数禁止设置参数默认值”，建议：“移除默认值并由调用方显式传参”）。

### 5. `COMPLEX001`（`WARN`）

- 维持现状：圈复杂度上限 10、单函数行数上限 60、嵌套深度上限 4 层。

### 6. `DOC003`、`DOC004`（`WARN`，`src/agent_lint/rules_docs.py`）与 `ACC002` 文案

- **`DOC003`（`WARN`）**：扫描 `doc/` 与 `report*.md` 正文（跳过围栏代码块、引用块、行内代码），正则匹配对比句式：`不是[^，。；！？\n]{1,25}[，,]?而是` 与 `是[^，。；！？\n]{1,25}[，,]不是`。
- **`DOC004`（`WARN`）**：扫描 `doc/` 与 `report*.md` 正文（跳过围栏代码块、引用块、行内代码），匹配否定式限定与防御性表达词表：`不能证明`、`不能认定`、`不代表`、`不等于`、`不足以判断`、`不能保证`、`仅供参考`、`无法保证`。
- **`ACC002`（`ERROR`，`src/agent_lint/rules_accept.py`）**：报错提示文案更新为“根目录或 doc/ 下缺少非空的阶段报告 (report*.md)”。

---

## 三、`AGENTS.md` 最终定稿

```markdown
# AGENTS.md

自动化规范（`uv`、Git、禁 Mock、禁 hash/认证、禁文档与解释性注释、内部参数默认值、代码质量与文档禁用句式等）由 `agent-lint` 与 CI 检查；提交代码前必须运行 `agent-lint check` 并修复所有 Error。本文件仅保留自动化检查无法覆盖的原则。

## 工程与测试
1. 遵循高内聚、低耦合与最简实现原则，不做过度设计；优先采用线性控制流，显式暴露内部状态与参数。
2. 代码保持自解释，仅在阐明设计动因时添加少量 `WHY:` 注释。
3. 测试采用集成测试模式（允许启动辅助服务），并执行完整的文档驱动端到端（E2E）测试，产出可验证、可重复的工件。
4. 为推测性或极低概率的边界/竞态增加复杂度前，先向用户说明具体问题、发生概率与成本，获同意后再改。

## 沟通与写作
5. 全程使用中文回复，贯彻 ISO 24495-1 简明语言、金字塔原理（结论先行、以上统下、逻辑递进）与 Zinsser 极简原则。
6. 采用平实客观的技术文档语体与通用技术术语；禁用生造概念、翻译腔（滥用“进行、作为、对于”及动词名词化）、口语词、拟人、比喻、夸张修辞、标题化包装与空洞概括。
7. 指代对象须直接言明；表头与分类名统一使用中性名词；禁用“是 X，不是 Y”对比句式。
8. 禁止防御性表达及否定式限定；必要的未知项、前提条件与风险须直接阐明且仅说明一次，不在各判断或建议后重复附加限定声明。

## 协作与交付
9. 规划与执行分离：规划 Agent 负责规划与验收，执行 Agent 负责落地任务。
10. 执行 Agent 默认使用 `agy`（模型 `gemini 4 hydrogen`，thinking level `high`），不得擅自更改；启用执行 Agent 时必须显式开启新 pane 再下发命令，项目全过程中非必要不再开启新 pane 或新 subagent，后续任务继续复用同一执行 pane 中的 Agent。
11. 阶段任务完成后，执行端输出阶段报告 `report.md`；验收后，评审端绘制并保存 PlantUML 进度图。
12. 一切都会好起来的，不要过于焦虑。
```

---

## 四、端到端验证要求（`e2e/run_e2e.py`）

1. **合规 Python 夹具**：包含无 Mock 集成测试（`tests/test_integration.py`）、`# WHY:` 与 `// WHY:` 动因注释、无 docstring、公有函数默认值、内部函数无默认值，返回码 `0` 且 0 违规。
2. **合规非 Python 夹具**：包含 Go + TypeScript 源码与 1 个辅助 Python 脚本（`.py` 占比 < 50%），无 `pyproject.toml` 与 `uv.lock`，返回码 `0` 且不触发 `UV001`。
3. **非 Python 违规夹具**：无 Python 文件但含 `// comment`、`jest.mock(...)`、硬编码路径，返回码 `1` 且精准命中 `NOCMT001`、`NOMOCK001`、`AI003` 且不触发 `UV001`。
4. **告警夹具**：精准命中 `COMPLEX001`、`DOC001`、`DOC002`、`DOC003`、`DOC004`，返回码 `0`。
5. **全量违规夹具**：精准命中 `UV001`、`GIT001`、`NOMOCK001`、`NOHASH001`、`NOCMT001`（覆盖 Python docstring + 多语言无 `WHY:` 注释）、`PARAM001`、`AI001`、`AI002`、`AI003`、`SEC001`、`ENC001`、`RUFF001`、`ACC001`、`ACC002`、`ACC003`，返回码 `1`。
6. **本仓库自检**：`uv run agent-lint check . --accept` 返回码 `0` 且 0 Error。
7. 全部运行记录与结果写入 `e2e/artifacts/e2e-report.json` 与 `e2e/artifacts/e2e-summary.md`。
