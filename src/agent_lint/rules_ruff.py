import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from agent_lint.models import ScanContext, Violation


def _find_ruff_bin() -> str | None:
    exe_name = "ruff.exe" if os.name == "nt" else "ruff"
    # WHY: POSIX 虚拟环境的 sys.executable 常为指向底层 python 的软链，先查未 resolve 的同目录避免跳出 venv/bin。
    venv_sibling = Path(sys.executable).with_name(exe_name)
    if venv_sibling.is_file():
        return str(venv_sibling)
    resolved_sibling = Path(sys.executable).resolve().with_name(exe_name)
    if resolved_sibling.is_file():
        return str(resolved_sibling)
    return shutil.which("ruff")


def _to_rel_posix(raw_path: str, root: Path) -> str:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = (root / candidate).resolve()
    else:
        candidate = candidate.resolve()
    try:
        return candidate.relative_to(root.resolve()).as_posix()
    except ValueError:
        return raw_path


def _run_ruff_check(ruff_bin: str, config_path: Path, root: Path) -> list[Violation]:
    proc = subprocess.run(
        [ruff_bin, "check", "--config", str(config_path), "--output-format", "json", "--no-cache", "."],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if not proc.stdout.strip():
        return []
    try:
        items = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return [Violation("RUFF001", "ERROR", ".", 1, "无法解析 ruff check 输出", "手动运行 uv run ruff check . 排查")]
    violations: list[Violation] = []
    for item in items:
        code = str(item.get("code") or "RUFF")
        rel = _to_rel_posix(str(item.get("filename") or "."), root)
        line = int((item.get("location") or {}).get("row") or 1)
        message = str(item.get("message") or "代码不符合 ruff 规范")
        if code == "C901":
            violations.append(
                Violation("COMPLEX001", "WARN", rel, line, f"[C901] {message}", "拆分为更小的函数以降低圈复杂度")
            )
        else:
            violations.append(
                Violation(
                    "RUFF001",
                    "ERROR",
                    rel,
                    line,
                    f"[{code}] {message}",
                    f"按 ruff 规则 {code} 修复或运行 ruff check --fix",
                )
            )
    return violations


def _extract_unformatted_files(output: str, root: Path) -> list[str]:
    files: list[str] = []
    seen: set[str] = set()
    for line in output.splitlines():
        stripped = line.strip()
        raw_path = ""
        if stripped.startswith("Would reformat: "):
            raw_path = stripped[len("Would reformat: ") :].strip()
        elif stripped.startswith("--> "):
            location = stripped[len("--> ") :].strip()
            raw_path = location.rsplit(":", 2)[0]
        if not raw_path:
            continue
        rel = _to_rel_posix(raw_path, root)
        if rel not in seen:
            seen.add(rel)
            files.append(rel)
    return files


def _run_ruff_format_check(ruff_bin: str, config_path: Path, root: Path) -> list[Violation]:
    proc = subprocess.run(
        [ruff_bin, "format", "--check", "--config", str(config_path), "--no-cache", "."],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if proc.returncode == 0:
        return []
    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    violations = [
        Violation(
            "RUFF001",
            "ERROR",
            rel,
            1,
            "Python 代码格式未通过 ruff format 检查",
            f"运行 uv run ruff format {rel}",
        )
        for rel in _extract_unformatted_files(combined, root)
    ]
    if not violations and proc.returncode != 0:
        violations.append(
            Violation(
                "RUFF001",
                "ERROR",
                ".",
                1,
                "ruff format --check 执行失败",
                "运行 uv run ruff format --check . 查看详情",
            )
        )
    return violations


def run_ruff_rules(ctx: ScanContext) -> list[Violation]:
    if not ctx.py_files:
        return []
    ruff_bin = _find_ruff_bin()
    if ruff_bin is None:
        return [
            Violation("RUFF001", "ERROR", ".", 1, "未找到 ruff 可执行文件", "确保项目通过 uv sync 安装了 ruff 依赖")
        ]
    config_path = Path(__file__).resolve().parent / "templates" / "ruff.toml"
    violations = _run_ruff_check(ruff_bin, config_path, ctx.root)
    violations.extend(_run_ruff_format_check(ruff_bin, config_path, ctx.root))
    return violations
