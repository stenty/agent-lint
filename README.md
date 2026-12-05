# agent-lint

**核心结论**：`agent-lint` 是跨项目复用的静态检查工具，把可自动验证的开发规范从 `AGENTS.md` 迁出并做成硬门槛。本仓库保持 **Private（私有）**，按下面三步即可在任意主机和项目中复用。

---

## 一、每台新主机只需做一次（安装与升级）

**前提**：本机已安装 `uv` 与 `git`，并已登录 GitHub 凭证（推荐运行 `gh auth login`）。

```powershell
uv tool install git+https://github.com/stenty/agent-lint.git
uv tool install pre-commit
```

安装完成后，任意目录都可直接运行 `agent-lint`。以后规则有更新时，只需执行：

```powershell
uv tool upgrade agent-lint
```

> 说明：只装好 `agent-lint` 不会自动拦截代码，必须按第二节在目标项目中挂上 `pre-commit` 或 CI 才会强制拦截。

---

## 二、每个新项目接入流程（人工操作清单）

在目标项目根目录依次执行：

### 1. 复制根指令（让 AI Agent 主动自检）
把本仓库的 `AGENTS.md` 复制到目标项目根目录。AI Agent 写完代码后会按要求先跑 `agent-lint check`，不必等到提交被打回再返工。

### 2. 开启本地提交硬拦截（推荐）
生成钩子配置并激活 Git `pre-commit`：

```powershell
agent-lint init .
pre-commit install
```

- `agent-lint init .` 会生成 `.pre-commit-config.yaml` 与 `.github/workflows/agent-lint.yml`（文件已存在时默认跳过，加 `--force` 才覆盖）。
- 激活后，每次 `git commit` 自动触发 `agent-lint check .`，存在 Error 直接拦截提交。

### 3. （可选）接入跨仓库 GitHub Actions
因为本仓库保持 **Private**，其他项目的 GitHub Actions 默认 `GITHUB_TOKEN` 无权拉取本仓库。若要在其他项目启用云端 CI：

1. 在 GitHub 生成一个 Fine-grained PAT，仅授予 `stenty/agent-lint` 的 **Contents: Read-only** 权限。
2. 将该 Token 存进目标仓库（或账号级）Secrets，命名为 `LINT_REPO_TOKEN`。
3. 将目标项目 `.github/workflows/agent-lint.yml` 中的检查步骤改为：

```yaml
- run: uvx --from "git+https://x-access-token:${{ secrets.LINT_REPO_TOKEN }}@github.com/stenty/agent-lint.git" agent-lint check .
```

---

## 三、常用命令速查

| 命令 | 用途 | 退出码规则 |
| :--- | :--- | :--- |
| `agent-lint check .` | 日常开发与提交前检查 | 有 Error 返回 `1`；仅 Warning 或无问题返回 `0` |
| `agent-lint check . --accept` | 阶段验收检查（追加校验 E2E 工件、费曼汇报与 `.puml`） | 同上 |
| `agent-lint check . --json` | 输出 JSON 报告，便于脚本解析或留存工件 | 同上 |
| `agent-lint init .` | 生成 `pre-commit` 与 GitHub Actions 模板（不覆盖已有文件） | 成功返回 `0` |
| `agent-lint init . --force` | 强制覆盖并重新生成模板 | 成功返回 `0` |

---

## 四、规则速览

### Error 级（强制拦截，退出码 `1`）
- **`UV001`**：含 `.py` 文件时必须有 `pyproject.toml` 与 `uv.lock`，禁用 `requirements.txt`、`poetry.lock` 及 `pip install`/`poetry`/`conda` 命令。
- **`GIT001`**：根目录必须有 `.git` 与 `.gitignore`，禁止追踪 `.venv/`、`__pycache__/`、`.env`、`*.pyc`。
- **`TEST001`**：严禁在 `e2e/` 之外新建单元测试文件或导入 `unittest`/`pytest`。
- **`NOHASH001`**：严禁导入或调用 `hashlib`、`hmac`、`bcrypt`、`jwt` 等 hash 校验与认证库。
- **`NOCMT001`**：严禁各类常见源码文件（Python/JS/TS/Go/Rust/C/C++/Java/Shell/SQL/HTML 等）写普通注释；放行 Python 三引号 docstring 与首行 `#!`。
- **`AI001` / `AI002` / `AI003`**：禁止静默吞异常（裸 `except:` 或 `pass`/`...`）、禁止 `NotImplementedError` 占位与 Git 冲突标记、禁止硬编码本机绝对路径。
- **`SEC001` / `ENC001` / `RUFF001`**：禁止明文密钥与调试断点、强制无 BOM UTF-8 且配置语法合法、通过内置 `ruff` 代码质量与格式检查。

### Warning 级（仅提示，不阻断提交，退出码 `0`）
- **`COMPLEX001`**：函数圈复杂度 > 10、超过 60 行或嵌套超过 4 层。
- **`DOC001` / `DOC002`**：`doc/` 与 `report*.md` 翻译腔提醒、汇报前 15 行缺少结论关键字提醒。

### `--accept` 验收级（仅加 `--accept` 触发，Error 级）
- **`ACC001`**：`e2e/artifacts/` 下存在非空验证工件。
- **`ACC002`**：根目录或 `doc/` 下存在非空 `report*.md` 费曼汇报。
- **`ACC003`**：存在 `.puml` 进度图且 `@startuml` / `@enduml` 成对闭合。

---

## 五、本仓库维护与文档索引

在本仓库修改规则后，运行端到端验证与自检：

```powershell
uv sync
uv run python e2e/run_e2e.py
uv run agent-lint check . --accept
```

相关文档：
- `doc/what-is-lint.md`：Lint 概念与原理科普
- `doc/plan-agent-lint.md`：架构与规则规格书
- `doc/report-stage1.md`：阶段一费曼汇报
- `doc/progress.puml`：阶段一 PlantUML 进度图
