# agent-lint

**核心结论**：`agent-lint` 是跨项目复用的静态检查工具，把可自动验证的开发规范从 `AGENTS.md` 迁出并做成硬门槛。本仓库已设为 **Public（公开）**，无需 GitHub PAT 或私有仓库凭证，按下面步骤即可在任意主机和项目中复用。

---

## 一、每台新主机只需做一次（安装与升级）

**前提**：本机已安装 `uv` 与 `git`（本仓库公开，安装与拉取无需私有仓库凭证）。

```powershell
uv tool install git+https://github.com/stenty/agent-lint.git
uv tool install pre-commit
```

安装完成后，任意目录都可直接运行 `agent-lint`。以后规则有更新时，只需执行：

```powershell
uv tool upgrade agent-lint
```

本机开发调试 `agent-lint` 时，可在仓库根目录使用可编辑安装，规则修改后全局即时生效：

```powershell
uv tool install --editable . --force
```

> 说明：只装好 `agent-lint` 不会自动拦截代码，必须按第二节在目标项目中挂上 `pre-commit` 或 CI 才会强制拦截。

---

## 二、每个新项目接入流程（人工操作清单）

在目标项目根目录依次执行：

### 1. 初始化 Git（若仓库尚未初始化）
```powershell
git init
```

### 2. 全局根指令（集中托管）
全局 `AGENTS.md` 集中托管于本地 `agents` 仓库，并通过软链分发至各 Agent CLI，目标项目无需重复复制 `AGENTS.md`。

### 3. 开启本地提交硬拦截（推荐）
生成钩子配置并激活 Git `pre-commit`：

```powershell
agent-lint init .
pre-commit install
```

- `agent-lint init .` 会生成 `.pre-commit-config.yaml` 与 `.github/workflows/agent-lint.yml`（文件已存在时默认跳过，加 `--force` 才覆盖）。
- `.pre-commit-config.yaml` 配合 `pre-commit install` 在本地执行 `git commit` 时直接触发 `agent-lint check .`，存在 Error 直接拦截提交，**纯本地 Git 仓库与云端仓库均有效**。
- `.github/workflows/agent-lint.yml` 仅在推送至 GitHub 时生效，纯本地 Git 仓库无需保留 `.github/` 目录。

### 4. 非 Python 项目复用说明
- 目标项目为 Go、TypeScript、Rust、Java 等非 Python 项目时，通过全局安装的 `agent-lint` 直接运行 `agent-lint check .` 与 `pre-commit` 即可。
- 目标项目无需配置 `uv`、无需生成 `pyproject.toml` 或 `uv.lock`。
- `UV001` 仅在目标仓库属于 Python 主语言项目（根目录含 `pyproject.toml`、`setup.py`、`setup.cfg`、`requirements.txt`、`Pipfile`、`poetry.lock`、`environment.yml` 之一，或 `.py` 文件占源码文件数 >= 50%）时启用；含少量 `.py` 辅助脚本的非 Python 项目不会触发 `UV001`。

### 5. （可选）接入跨仓库 GitHub Actions
因为本仓库为 **Public**，其他项目的 GitHub Actions 无需配置额外 Token 或私有仓库凭证即可直接拉取运行。执行 `agent-lint init .` 生成的 `.github/workflows/agent-lint.yml` 已默认包含以下检查步骤，Python 与非 Python 项目均可开箱即用：

```yaml
- run: uvx --from git+https://github.com/stenty/agent-lint.git agent-lint check .
```

已有项目如需更新工作流文件，在目标项目根目录运行 `agent-lint init . --force` 即可覆盖刷新。

---

## 三、常用命令速查

| 命令 | 用途 | 退出码规则 |
| :--- | :--- | :--- |
| `agent-lint check .` | 日常开发与提交前检查 | 有 Error 返回 `1`；仅 Warning 或无问题返回 `0` |
| `agent-lint check . --accept` | 阶段验收检查（追加校验 E2E 工件、阶段报告与 `.puml`） | 同上 |
| `agent-lint check . --json` | 输出 JSON 报告，便于脚本解析或留存工件 | 同上 |
| `agent-lint init .` | 生成 `pre-commit` 与 GitHub Actions 模板（不覆盖已有文件） | 成功返回 `0` |
| `agent-lint init . --force` | 强制覆盖并重新生成模板 | 成功返回 `0` |

---

## 四、规则速览

### Error 级（强制拦截，退出码 `1`）
- **`UV001`**：仅针对 Python 主语言项目启用，要求存在 `pyproject.toml` 与 `uv.lock`，禁用 `requirements.txt`、`Pipfile`、`poetry.lock`、`environment.yml` 及脚本中的 `pip install`/`poetry`/`conda`/`python -m venv`。
- **`GIT001`**：根目录必须有 `.git` 与 `.gitignore`，禁止追踪 `.venv/`、`__pycache__/`、`.env`、`*.pyc`。
- **`NOMOCK001`**：严禁在测试与业务代码中使用 Mock（拦截 Python `unittest.mock`/`mock`/`pytest_mock`/`responses`/`respx`/`freezegun`/`httpretty`/`vcr`/`flexmock`/`mox` 导入、`mocker`/`monkeypatch` 夹具、Mock/patch 调用，以及 JS/TS/Go/Rust/Java/C# 中的 `jest.mock`/`vi.mock`/`sinon`/`gomock`/`mockall`/`Mockito`）。
- **`NOHASH001`**：严禁导入或调用 `hashlib`、`hmac`、`bcrypt`、`jwt` 等 hash 校验与认证库。
- **`NOCMT001`**：严禁编写 Python docstring 及跨语言普通注释（含 `# noqa`、`# type: ignore` 与空 `WHY:`）；仅放行含非空说明文本的 `WHY:` 动因注释与脚本首行 `#!`。
- **`PARAM001`**：Python 内部函数（以 `_` 开头且非双下划线魔术方法）禁止设置参数默认值，须由调用方显式传参。
- **`AI001` / `AI002` / `AI003`**：禁止静默吞异常（裸 `except:` 或 `pass`/`...`）、禁止 `NotImplementedError` 占位与 Git 冲突标记、禁止硬编码本机绝对路径。
- **`SEC001` / `ENC001` / `RUFF001`**：禁止明文密钥与调试断点、强制无 BOM UTF-8 且配置语法合法、通过内置 `ruff` 代码质量与格式检查。

### Warning 级（仅提示，不阻断提交，退出码 `0`）
- **`COMPLEX001`**：函数圈复杂度 > 10、超过 60 行或嵌套超过 4 层。
- **`DOC001` / `DOC002` / `DOC003` / `DOC004`**：`doc/` 与 `report*.md` 翻译腔提醒、汇报前 15 行缺少结论关键字提醒、禁用对比句式提醒、禁用防御性表达与否定式限定提醒。

### `--accept` 验收级（仅加 `--accept` 触发，Error 级）
- **`ACC001`**：`e2e/artifacts/` 下存在非空验证工件。
- **`ACC002`**：根目录或 `doc/` 下存在非空阶段报告 `report*.md`。
- **`ACC003`**：存在 `.puml` 进度图且 `@startuml` / `@enduml` 成对闭合。

---

## 五、本仓库维护与自检

在本仓库修改规则后，运行端到端验证与自检：

```powershell
uv sync
uv run python e2e/run_e2e.py
uv run agent-lint check . --accept
```
