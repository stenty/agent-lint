"""Repository-level checks: uv, git hygiene, secrets, conflict markers, and config syntax."""

import json
import re
import subprocess
import tomllib
from pathlib import Path

from agent_lint.models import ScanContext, Violation

FORBIDDEN_UV_FILES = {"requirements.txt", "Pipfile", "poetry.lock", "environment.yml"}
SCRIPT_CONFIG_SUFFIXES = {".sh", ".ps1", ".yml", ".yaml"}
UV_FORBIDDEN_CMD_RE = re.compile(r"(?i)\b(?:pip\s+install|poetry\s+|conda\s+|python(?:3)?\s+-m\s+venv)\b")

CONFLICT_MARKER_RE = re.compile(r"^(?:" + "<" * 7 + r"(?:\s|$)|" + "=" * 7 + r"(?:\s|$)|" + ">" * 7 + r"(?:\s|$))")

SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    + "sk"
    + r"-[A-Za-z0-9_-]{6,}|"
    + "AI"
    + r"za[A-Za-z0-9_-]{8,}|"
    + "ghp"
    + r"_[A-Za-z0-9]{8,}|"
    + "AK"
    + r"IA[0-9A-Z]{8,})|-----BEGIN "
    + r"PRIVATE KEY-----"
)


def _check_uv_script(text: str, rel: str) -> list[Violation]:
    """Scan a script or CI file for forbidden non-uv Python commands."""
    violations: list[Violation] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        match = UV_FORBIDDEN_CMD_RE.search(line)
        if match:
            violations.append(
                Violation(
                    "UV001",
                    "ERROR",
                    rel,
                    idx,
                    f"禁止使用非 uv 命令 '{match.group(0)}'",
                    "替换为 uv sync 或 uv run",
                )
            )
    return violations


def _check_uv(ctx: ScanContext) -> list[Violation]:
    """Enforce uv usage when Python files exist in the repository."""
    if not ctx.py_files:
        return []
    violations: list[Violation] = []
    if not (ctx.root / "pyproject.toml").is_file():
        violations.append(
            Violation(
                "UV001",
                "ERROR",
                "pyproject.toml",
                1,
                "存在 Python 代码但缺少 pyproject.toml",
                "使用 uv init 初始化项目",
            )
        )
    if not (ctx.root / "uv.lock").is_file():
        violations.append(
            Violation(
                "UV001",
                "ERROR",
                "uv.lock",
                1,
                "存在 Python 代码但缺少 uv.lock",
                "运行 uv lock 或 uv sync 生成锁文件",
            )
        )
    for file_path in ctx.all_files:
        rel = ctx.rel_paths[file_path]
        if file_path.name in FORBIDDEN_UV_FILES:
            violations.append(
                Violation(
                    "UV001",
                    "ERROR",
                    rel,
                    1,
                    f"禁止存在非 uv 依赖文件 {file_path.name}",
                    "移除该文件并改用 pyproject.toml 与 uv.lock",
                )
            )
        if file_path.suffix.lower() in SCRIPT_CONFIG_SUFFIXES or file_path.name.lower() == "makefile":
            text = ctx.text_cache.get(file_path)
            if text is not None:
                violations.extend(_check_uv_script(text, rel))
    return violations


def _is_forbidden_tracked_path(tracked: str) -> bool:
    """Return True if a git-tracked path belongs to venv, cache, .env, or .pyc."""
    parts = Path(tracked).parts
    if ".venv" in parts or "__pycache__" in parts:
        return True
    if Path(tracked).name == ".env" or tracked.endswith(".pyc"):
        return True
    return False


def _check_git(ctx: ScanContext) -> list[Violation]:
    """Verify .git, .gitignore, and absence of tracked artifacts/secrets."""
    violations: list[Violation] = []
    has_git = (ctx.root / ".git").exists()
    if not has_git:
        violations.append(
            Violation("GIT001", "ERROR", ".git", 1, "项目根目录缺少 .git", "运行 git init 初始化 Git 仓库")
        )
    if not (ctx.root / ".gitignore").is_file():
        violations.append(
            Violation(
                "GIT001",
                "ERROR",
                ".gitignore",
                1,
                "项目根目录缺少 .gitignore",
                "创建 .gitignore 并忽略 .venv/、__pycache__/、.env",
            )
        )
    if not has_git:
        return violations
    try:
        proc = subprocess.run(
            ["git", "ls-files"],
            cwd=ctx.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except OSError:
        return violations
    if proc.returncode != 0:
        return violations
    for tracked in proc.stdout.splitlines():
        cleaned = tracked.strip()
        if cleaned and _is_forbidden_tracked_path(cleaned):
            violations.append(
                Violation(
                    "GIT001",
                    "ERROR",
                    cleaned,
                    1,
                    "Git 已追踪缓存或环境敏感文件",
                    "将其加入 .gitignore 并执行 git rm --cached",
                )
            )
    return violations


def _check_conflicts_and_secrets(ctx: ScanContext) -> list[Violation]:
    """Scan decoded text files for Git merge conflict markers and secret prefixes."""
    violations: list[Violation] = []
    for file_path, text in ctx.text_cache.items():
        rel = ctx.rel_paths[file_path]
        is_markdown = file_path.suffix.lower() == ".md"
        for idx, line in enumerate(text.splitlines(), start=1):
            if CONFLICT_MARKER_RE.match(line):
                violations.append(
                    Violation("AI002", "ERROR", rel, idx, "残留 Git 合并冲突标记", "解决冲突并删除冲突分隔符")
                )
            if not is_markdown and SECRET_RE.search(line):
                violations.append(
                    Violation("SEC001", "ERROR", rel, idx, "疑似明文密钥或私钥", "移除明文密钥并改用环境变量注入")
                )
    return violations


def _scan_yaml_line(stripped: str, square: int, curly: int) -> tuple[int, int, str | None]:
    """Scan a single YAML line for quote closure and bracket balance."""
    in_single = False
    in_double = False
    escaped = False
    for ch in stripped:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif not in_single and not in_double:
            if ch == "#":
                break
            square += (ch == "[") - (ch == "]")
            curly += (ch == "{") - (ch == "}")
            if square < 0 or curly < 0:
                return square, curly, "YAML 存在多余的闭合括号"
    if in_single or in_double:
        return square, curly, "YAML 行内引号未闭合"
    return square, curly, None


def _scan_yaml_brackets_and_quotes(text: str) -> tuple[int, str | None]:
    """Validate basic YAML indentation, quotes, and bracket pairing."""
    square = 0
    curly = 0
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip(" ")
        if line.startswith("\t") or ("\t" in line[: len(line) - len(stripped)]):
            return idx, "YAML 禁止使用 Tab 缩进"
        if stripped.startswith(":") and not stripped.startswith("::"):
            return idx, "YAML 键名不能为空"
        square, curly, err = _scan_yaml_line(stripped, square, curly)
        if err is not None:
            return idx, err
    if square != 0 or curly != 0:
        return 1, "YAML 括号未闭合"
    return 1, None


def _validate_yaml(text: str) -> tuple[int, str | None]:
    """Validate YAML with PyYAML if installed, otherwise use simple structural validator."""
    try:
        import yaml
    except ImportError:
        return _scan_yaml_brackets_and_quotes(text)
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = int(mark.line) + 1 if mark is not None else 1
        return line, f"YAML 语法错误: {exc}"
    return 1, None


def _check_configs(ctx: ScanContext) -> list[Violation]:
    """Validate JSON, TOML, and YAML configuration syntax."""
    violations = list(ctx.encoding_errors)
    for file_path, text in ctx.text_cache.items():
        rel = ctx.rel_paths[file_path]
        suffix = file_path.suffix.lower()
        if suffix == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                violations.append(
                    Violation("ENC001", "ERROR", rel, exc.lineno, f"JSON 语法错误: {exc.msg}", "修复 JSON 格式")
                )
        elif suffix == ".toml":
            try:
                tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                violations.append(Violation("ENC001", "ERROR", rel, 1, f"TOML 语法错误: {exc}", "修复 TOML 格式"))
        elif suffix in {".yml", ".yaml"}:
            err_line, err_msg = _validate_yaml(text)
            if err_msg is not None:
                violations.append(Violation("ENC001", "ERROR", rel, err_line, err_msg, "修复 YAML 语法格式"))
    return violations


def run_repo_rules(ctx: ScanContext) -> list[Violation]:
    """Run all repository-level lint checks."""
    violations: list[Violation] = []
    violations.extend(_check_uv(ctx))
    violations.extend(_check_git(ctx))
    violations.extend(_check_conflicts_and_secrets(ctx))
    violations.extend(_check_configs(ctx))
    return violations
