# `agent-lint` 规划与实施任务书

**核心结论**：把当前仓库建设成跨项目复用的 Python CLI 工具 `agent-lint`（由 `uv` 管理），接管所有可自动检查的规范；同时把 [AGENTS.md](file:///D:/Code/lint/AGENTS.md) 缩减为 9 条自动化无法覆盖的核心原则。验收只跑端到端测试并产出可重复验证的工件，严禁编写单元测试。

---

## 一、交付目标与范围

执行端需要按顺序完成以下四项交付：

1. **初始化工程骨架**：初始化 Git 仓库、配置 `.gitignore`、用 `uv` 初始化 `pyproject.toml` 与 `uv.lock`。
2. **实现通用工具 `agent-lint`**：
   - 支持在任意项目根目录执行 `agent-lint check [PATH]`（日常与提交前检查）与 `agent-lint check [PATH] --accept`（阶段验收检查）。
   - 支持 `--json` 输出结构化结果，便于 CI 与端到端测试留存工件。
   - 提供 `agent-lint init [PATH]`，一键生成可复用的 `.pre-commit-config.yaml` 与 `.github/workflows/agent-lint.yml` 模板（已存在时不覆盖，除非传 `--force`）。
3. **更新根目录 [AGENTS.md](file:///D:/Code/lint/AGENTS.md)**：替换为本文第四节定稿的 9 条极简版本。
4. **端到端验证与费曼汇报**：
   - 在 `e2e/` 目录编写端到端测试脚本，构造“合规项目”与“违规项目”，真实调用 `uv run agent-lint` 验证全部规则，并在 `e2e/artifacts/e2e-report.json`（及摘要 `.md`）生成可验证、可重复的工件。
   - 用 `uv run agent-lint check .` 自检当前仓库，确保 0 Error。
   - 在 `doc/report-stage1.md` 写入通俗易懂的费曼汇报。

---

## 二、架构与目录规划（极简优先）

禁止过度设计。全部专属规则只用 Python 标准库（`ast`、`tokenize`、`tomllib`、`json`、`re`、`pathlib`、`subprocess`）实现，Python 通用质量与复杂度检查直接调用 `ruff`（列为运行时依赖）并使用工具内置的共享 `ruff.toml`。

```text
D:\Code\lint\
├── AGENTS.md                       # 精简后的 9 条根指令
├── .gitignore
├── pyproject.toml                  # uv 管理，入口脚本 agent-lint = "agent_lint.cli:main"
├── uv.lock
├── doc/
│   ├── what-is-lint.md             # 已有科普文档
│   ├── plan-agent-lint.md          # 本规划书
│   └── report-stage1.md            # 执行端费曼汇报（执行后产出）
├── src/
│   └── agent_lint/
│       ├── __init__.py
│       ├── cli.py                  # CLI 参数解析、汇总输出、退出码（有 Error 返 1，仅 Warning 返 0）
│       ├── models.py               # Violation 数据结构（rule_id, level, path, line, message, hint）
│       ├── runner.py               # 文件发现（跳过 .git/.venv/__pycache__/node_modules 等）与调度
│       ├── rules_repo.py           # uv 依赖、Git 卫生、禁提交 .env/缓存、密钥与冲突标记、编码与配置语法
│       ├── rules_python.py         # AST 查禁单元测试、禁 hash/认证、禁静默吞异常、禁烂尾、禁本机绝对路径
│       ├── rules_comments.py       # 跨语言词法扫描：严禁源码文件普通注释
│       ├── rules_ruff.py           # 封装调用 ruff（Error 级基础质量/格式 + Warning 级复杂度）
│       ├── rules_docs.py           # Warning 级：doc/ 与 report.md 翻译腔、report.md 核心结论标题
│       ├── rules_accept.py         # --accept 验收检查：e2e 工件、report.md、.puml 闭合标签
│       └── templates/
│           ├── ruff.toml           # 内置共享 ruff 配置
│           ├── pre-commit.yaml     # 可复用 pre-commit 模板
│           └── ci-agent-lint.yml   # 可复用 GitHub Actions 模板
└── e2e/
    ├── run_e2e.py                  # 端到端测试脚本（唯一测试，严禁单元测试）
    └── artifacts/                  # 端到端测试运行后生成的工件目录
```

---

## 三、完整规则规格

每条输出必须包含：`[ERROR|WARN] <RULE_ID> <文件路径>:<行号> <原因> | 建议: <改法>`。

### 1. Error 级规则（返回码 1，强制拦截）

| Rule ID | 规则名称 | 精准判定逻辑 |
| :--- | :--- | :--- |
| `UV001` | Python 必须用 `uv` | 项目含 `.py` 文件时，根目录须存在 `pyproject.toml` 和 `uv.lock`；禁止存在 `requirements.txt`、`Pipfile`、`poetry.lock`、`environment.yml`；禁止在 `.sh`/`.ps1`/`.yml`/`.yaml`/`Makefile` 中出现 `pip install`、`poetry `、`conda `、`python -m venv` |
| `GIT001` | 必须使用 Git 且保持仓库卫生 | 根目录须存在 `.git` 和 `.gitignore`；若已追踪（`git ls-files`）包含 `.venv/`、`__pycache__/`、`.env`、`*.pyc` 则报错（无 Git 时跳过 `ls-files` 仅查 `.git`） |
| `TEST001` | 严禁单元测试 | 禁止在 `e2e/` 目录之外存在 `test_*.py`、`*_test.py`、`*.spec.ts`、`*.test.ts`、`*.spec.js`、`*.test.js` 或 `tests/unit/`；禁止 `e2e/` 外任何 `.py` 文件通过 AST 导入 `unittest` 或 `pytest` |
| `NOHASH001` | 严禁 hash 校验与认证 | AST 拦截导入或调用 `hashlib`、`hmac`、`bcrypt`、`argon2`、`passlib`、`jwt`、`pyjwt`、`authlib`、`itsdangerous`、`cryptography` 及常见哈希/认证函数调用（`md5`/`sha1`/`sha256`/`sha512`/`blake2b`/`verify_password` 等） |
| `NOCMT001` | 严禁源码文件写普通注释 | 覆盖常见源码文件，**仅禁止普通注释，保留 Python 三引号 docstring 与首行 shebang `#!`**。检测逻辑：<br>1. `.py`：用标准库 `tokenize.generate_tokens` 捕获 `COMMENT`（跳过第 1 行 `#!`）<br>2. `.js`/`.jsx`/`.ts`/`.tsx`/`.mjs`/`.cjs`/`.go`/`.rs`/`.c`/`.h`/`.cpp`/`.hpp`/`.cc`/`.java`/`.cs`/`.kt`/`.swift`：手写极简词法状态机，跳过单/双引号/反引号字符串与转义字符，捕获 `//` 行注释与 `/* ... */` 块注释<br>3. `.sh`/`.bash`/`.zsh`/`.ps1`/`.rb`/`.r`：跳过字符串与第 1 行 `#!`，捕获 `#` 行注释<br>4. `.sql`：跳过字符串，捕获 `--` 与 `/* ... */`<br>5. `.html`/`.xml`/`.vue`/`.svelte`：捕获 `<!-- ... -->`<br>注：不扫描 `.md`/`.json`/`.toml`/`.yaml`/`.yml`/`.ini` 等文档与配置文件；天然连带拦截 `# noqa` 与 `# type: ignore` |
| `AI001` | 禁止静默吞异常 | Python AST 拦截裸 `except:`（`handler.type is None`）以及 `except ...:` 函数体仅含 `pass` 或 `...` |
| `AI002` | 禁止烂尾占位 | Python AST 拦截 `raise NotImplementedError`；扫描源码禁止残留 Git 合并冲突标记 `<<<<<<<`、`=======`、`>>>>>>>` |
| `AI003` | 禁止硬编码本机绝对路径 | 扫描源码字符串，拦截类似 `C:\Users\...`、`D:\Code\...`、`/Users/<name>/...`、`/home/<name>/...` 的本机绝对路径（`e2e/` 构造的测试样例文件除外，或用拼接规避） |
| `SEC001` | 禁止明文密钥与调试断点 | 拦截常见密钥前缀（`sk-`、`AIza`、`ghp_`、`AKIA`、`-----BEGIN PRIVATE KEY-----`）及 Python `breakpoint()` / `pdb.set_trace()` |
| `ENC001` | 编码与配置文件语法 | 检查源码与配置均为合法 UTF-8 且无 BOM；校验 `.json`（`json.loads`）、`.toml`（`tomllib.loads`）语法合法；若装有 `pyyaml` 或简单校验器则校验 `.yml`/`.yaml` |
| `RUFF001` | Python 基础质量与格式 | 调用 `ruff check`（规则集 `E`, `F`, `W`, `I`, `B`, `UP`，忽略行长过严误报）与 `ruff format --check` |

### 2. Warning 级规则（仅提示，返回码保持 0）

| Rule ID | 规则名称 | 精准判定逻辑 |
| :--- | :--- | :--- |
| `COMPLEX001` | 代码复杂度过高 | 调用 `ruff` 检查 `C901`（默认圈复杂度上限 10）；AST 检查单函数超过 60 行或嵌套深度超过 4 层 |
| `DOC001` | 文档翻译腔与套话 | 扫描 `doc/` 与 `report*.md` 中的 Markdown 正文（跳过代码块与引用示例），命中高频翻译腔词（如 `进行`、`作为`、`对于`、`值得注意的是`、`总而言之`、`综上所述`）报 Warning |
| `DOC002` | 汇报缺少结论先行结构 | 若存在 `report*.md`，检查前 15 行是否包含“核心结论”或“结论”或“摘要”关键字，否则报 Warning |

### 3. 验收模式规则（仅在传入 `--accept` 时触发，Error 级）

| Rule ID | 规则名称 | 精准判定逻辑 |
| :--- | :--- | :--- |
| `ACC001` | 端到端测试工件齐全 | 存在 `e2e/` 目录且其下存在非空的工件文件（`e2e/artifacts/` 下至少 1 个非空文件） |
| `ACC002` | 阶段费曼汇报存在 | `doc/` 或根目录存在非空的 `report*.md` |
| `ACC003` | PlantUML 进度图合法 | 项目中存在 `.puml` 文件，且每个 `.puml` 均包含闭合的 `@startuml` 与 `@enduml` |

---

## 四、`AGENTS.md` 最终精简定稿

执行端将仓库根目录的 [AGENTS.md](file:///D:/Code/lint/AGENTS.md) 更新为以下内容（已删除 compact 条目与原第 9 条 pane 条目）：

```markdown
# AGENTS.md

自动化规范（`uv`、Git、禁单元测试、禁 hash/认证、禁代码注释、代码质量等）由 `agent-lint` 与 CI 强制检查；提交代码前必须运行 `agent-lint check` 并修复所有 Error。本文件仅保留自动化无法覆盖的原则。

## 表达与写作
1. 使用 ISO 24495-1 简明语言，贯彻金字塔原理（结论先行、以上统下、逻辑递进）。
2. 遵循 Zinsser 极简原则与地道中文，去套话废话，避免翻译腔（如滥用“进行、作为、对于”及动词名词化）。

## 工程与测试
3. 用最简单的代码实现功能，不做过度设计。
4. 端到端测试是唯一测试手段，运行后必须生成可验证、可重复的工件。
5. 为推测性或极低概率的边界/竞态增加复杂度前，先向用户说明风险、概率与成本，获同意后再改。

## 协作与交付
6. 规划与执行分离：规划 Agent 只负责规划与验收，执行 Agent 只负责落地任务。
7. 执行 Agent 默认使用 `agy`（模型 `gemini 4 hydrogen`，thinking level `high`），不得擅自更改。
8. 阶段任务完成后，执行端输出通俗易懂的费曼汇报 `report.md`；验收后，评审端绘制并保存 PlantUML 进度图。
9. 一切都会好起来的，不要过于焦虑。
```

---

## 五、端到端测试与验收标准

严禁编写任何单元测试，严禁引入任何 hash 校验或认证逻辑。`e2e/run_e2e.py` 必须做到：

1. 在临时目录动态生成两个完整夹具项目（自动 `git init`）：
   - **合规项目**：用 `uv`、有 `.gitignore`、无普通注释（但包含 Python docstring 与字符串里的 `"#not-a-comment"` 和 `"https://example.com"` 以验证无误报）、无单元测试、无 hash、有 `e2e/artifacts/result.txt`、`doc/report.md` 与合法 `.puml`。
   - **违规项目**：逐项覆盖 `UV001`、`GIT001`、`TEST001`、`NOHASH001`、`NOCMT001`（覆盖 `.py`/`.js`/`.ts`/`.go`/`.sh`/`.html` 等多语言）、`AI001`、`AI002`、`AI003`、`SEC001`、`ENC001`、`RUFF001`、`COMPLEX001`、`DOC001`、`DOC002`、`ACC001`~`ACC003`。
2. 通过子进程真实运行 `uv run agent-lint check`、`uv run agent-lint check --accept`、`uv run agent-lint init`。
3. 断言：
   - 合规项目返回码为 `0` 且 0 Error；
   - 违规项目返回码为 `1` 且精准命中每一条预期 Rule ID；
   - 仅含 Warning 的夹具返回码为 `0` 且输出 Warning；
   - 对当前项目自身执行 `uv run agent-lint check .` 返回码为 `0`（0 Error）。
4. 将全部运行命令、退出码与规则命中清单落盘到 `e2e/artifacts/e2e-report.json` 与 `e2e/artifacts/e2e-summary.md`，形成可重复、可审查的验收工件。

---

## 六、执行端编码自约束提醒

执行端在编写本项目代码时，自身代码也必须严守本工具的全部 Error 规则：
- 所有源码文件（含 `src/` 与 `e2e/`）**不得写任何普通注释**；
- 不得写任何单元测试或导入 `unittest`/`pytest`；
- 不得导入或使用任何 hash/认证库；
- `uv` 管理依赖，最终 `uv run agent-lint check .` 必须零 Error。
