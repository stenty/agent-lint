"""End-to-end test suite for agent-lint covering all rules, CLI modes, and self-check."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = REPO_ROOT / "e2e" / "artifacts"

EXPECTED_ERROR_RULES = {
    "UV001",
    "GIT001",
    "TEST001",
    "NOHASH001",
    "NOCMT001",
    "AI001",
    "AI002",
    "AI003",
    "SEC001",
    "ENC001",
    "RUFF001",
    "ACC001",
    "ACC002",
    "ACC003",
}
EXPECTED_WARN_RULES = {"COMPLEX001", "DOC001", "DOC002"}


def _write(path: Path, content: str | bytes) -> None:
    """Write text or binary content to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def _git_init(repo: Path) -> None:
    """Initialize a Git repository in the fixture directory."""
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init"],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )


def _run_cli(args: list[str], cwd: Path) -> dict[str, object]:
    """Execute agent-lint via uv run and capture command, exit code, stdout, and parsed JSON."""
    cmd = ["uv", "run", "--project", str(REPO_ROOT), "agent-lint", *args]
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    parsed: dict[str, object] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return {
        "command": " ".join(cmd),
        "cwd": cwd.name,
        "exit_code": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "json": parsed,
    }


def _create_compliant_repo(root: Path) -> None:
    """Build a fully compliant repository fixture."""
    _git_init(root)
    _write(root / ".gitignore", ".venv/\n__pycache__/\n.env\n*.pyc\n.ruff_cache/\n")
    _write(
        root / "pyproject.toml",
        '[project]\nname = "demo-ok"\nversion = "0.1.0"\nrequires-python = ">=3.11"\ndependencies = []\n',
    )
    _write(root / "uv.lock", "version = 1\nrevision = 2\n")
    _write(
        root / "src" / "app.py",
        "#!/usr/bin/env python3\n"
        '"""Sample compliant Python module."""\n'
        "\n"
        "\n"
        "def greet(name: str) -> str:\n"
        '    """Return greeting without triggering comment false positives."""\n'
        '    marker = "#not-a-comment"\n'
        '    url = "https://example.com"\n'
        '    return f"Hello {name} ({marker}, {url})"\n',
    )
    _write(root / "web" / "app.js", 'const endpoint = "https://example.com";\nconsole.log(endpoint);\n')
    _write(root / "scripts" / "run.sh", "#!/usr/bin/env bash\nuv run python src/app.py\n")
    _write(root / "e2e" / "artifacts" / "result.txt", "e2e ok\n")
    _write(root / "doc" / "report.md", "# 阶段报告\n\n**核心结论**：功能全部跑通。\n")
    _write(root / "doc" / "progress.puml", "@startuml\nAlice -> Bob: Done\n@enduml\n")


def _create_warning_repo(root: Path) -> None:
    """Build a fixture that has zero errors and triggers all Warning rules."""
    _git_init(root)
    _write(root / ".gitignore", ".venv/\n__pycache__/\n.env\n*.pyc\n.ruff_cache/\n")
    _write(
        root / "pyproject.toml",
        '[project]\nname = "demo-warn"\nversion = "0.1.0"\nrequires-python = ">=3.11"\ndependencies = []\n',
    )
    _write(root / "uv.lock", "version = 1\nrevision = 2\n")
    body_lines = "\n".join(f"    total += {i}" for i in range(62))
    _write(
        root / "src" / "complex_mod.py",
        '"""Module with overly complex function."""\n'
        "\n"
        "\n"
        "def deep_and_long(flag: bool) -> int:\n"
        '    """Trigger complexity warnings without lint errors."""\n'
        "    total = 0\n"
        "    if flag:\n"
        "        for i in range(3):\n"
        "            if i > 0:\n"
        "                while total < 1:\n"
        "                    if flag:\n"
        "                        total += 1\n"
        f"{body_lines}\n"
        "    return total\n",
    )
    _write(root / "doc" / "notes.md", "# 设计说明\n\n我们需要进行一次全面改造，作为后续基础。\n")
    filler = "\n".join(f"第 {i} 行说明文字。" for i in range(1, 20))
    _write(root / "doc" / "report_draft.md", f"# 阶段汇报\n\n{filler}\n")


def _write_violating_code_files(root: Path) -> None:
    """Populate violating source files across Python and other languages."""
    secret_val = "sk" + "-testsecret123456"
    win_path = "C:\\" + "Users\\alice\\secret.txt"
    posix_path = "/home/" + "alice/app"
    c1 = "<" * 7 + " HEAD"
    c2 = "=" * 7
    c3 = ">" * 7 + " branch"
    _write(
        root / "src" / "bad_py.py",
        "import os\n"
        "import hashlib\n"
        "\n"
        f'SECRET = "{secret_val}"\n'
        f'LOCAL_PATH = r"{win_path}"\n'
        "\n"
        "def bad_func():\n"
        "    x=1+2\n"
        "    digest = hashlib.sha256(b'abc')\n"
        "    try:\n"
        "        return digest\n"
        "    except:\n"
        "        pass\n"
        "    try:\n"
        "        breakpoint()\n"
        "    except ValueError:\n"
        "        ...\n"
        "    raise NotImplementedError\n",
    )
    _write(root / "src" / "commented.py", "x = 1  # ordinary comment\ny = 2  # type: ignore\n")
    _write(root / "src" / "conflict.js", f"{c1}\nconst a = 1;\n{c2}\nconst a = 2;\n{c3}\n")
    _write(root / "web" / "app.js", f'// js comment\nconst p = "{posix_path}";\n')
    _write(root / "web" / "app.ts", "/* ts comment */\nexport const v = 1;\n")
    _write(root / "cmd" / "main.go", "// go comment\npackage main\n")
    _write(root / "scripts" / "setup.sh", "#!/usr/bin/env bash\n# shell comment\npip install requests\n")
    _write(root / "db" / "query.sql", "-- sql comment\nSELECT 1;\n")
    _write(root / "web" / "index.html", "<!-- html comment -->\n<div>hi</div>\n")
    _write(root / "tests" / "unit" / "test_sample.py", "import unittest\n")
    _write(root / "web" / "app.spec.ts", "export const x = 1;\n")


def _create_violating_repo(root: Path) -> None:
    """Build a fixture violating every Error-level and Accept-level rule."""
    _git_init(root)
    _write(root / "requirements.txt", "requests==2.32.0\n")
    _write(root / ".env", "TOKEN=dummy\n")
    subprocess.run(
        ["git", "add", "-f", ".env"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    _write_violating_code_files(root)
    _write(root / "bad_bom.json", b"\xef\xbb\xbf{invalid json")
    _write(root / "bad.toml", "broken = [\n")
    _write(root / "bad.yaml", "\tkey: value\n")
    _write(root / "doc" / "bad.puml", "@startuml\nAlice -> Bob: missing end\n")


def _extract_rule_ids(result: dict[str, object]) -> set[str]:
    """Extract set of rule_ids from a JSON CLI run."""
    payload = result["json"]
    if not isinstance(payload, dict):
        return set()
    violations = payload.get("violations", [])
    if not isinstance(violations, list):
        return set()
    return {str(item["rule_id"]) for item in violations if isinstance(item, dict)}


def _extract_nocmt_suffixes(result: dict[str, object]) -> set[str]:
    """Extract file suffixes flagged by NOCMT001."""
    payload = result["json"]
    if not isinstance(payload, dict):
        return set()
    violations = payload.get("violations", [])
    if not isinstance(violations, list):
        return set()
    return {
        Path(str(item["path"])).suffix.lower()
        for item in violations
        if isinstance(item, dict) and item.get("rule_id") == "NOCMT001"
    }


def _extract_path_rules(result: dict[str, object]) -> set[tuple[str, str]]:
    """Extract (path, rule_id) pairs from a JSON CLI run."""
    payload = result["json"]
    if not isinstance(payload, dict):
        return set()
    violations = payload.get("violations", [])
    if not isinstance(violations, list):
        return set()
    return {(str(item["path"]), str(item["rule_id"])) for item in violations if isinstance(item, dict)}


def _verify_compliant_and_init(compliant_dir: Path, runs: list[dict[str, object]]) -> list[str]:
    """Run checks and init assertions on the compliant fixture."""
    failures: list[str] = []
    res_check = _run_cli(["check", ".", "--json"], compliant_dir)
    runs.append({"case": "compliant_check", **res_check})
    if res_check["exit_code"] != 0 or _extract_rule_ids(res_check):
        failures.append(f"compliant_check failed: exit={res_check['exit_code']} rules={_extract_rule_ids(res_check)}")

    res_accept = _run_cli(["check", ".", "--accept", "--json"], compliant_dir)
    runs.append({"case": "compliant_accept", **res_accept})
    if res_accept["exit_code"] != 0 or _extract_rule_ids(res_accept):
        failures.append(f"compliant_accept failed: exit={res_accept['exit_code']}")

    res_init = _run_cli(["init", "."], compliant_dir)
    runs.append({"case": "compliant_init", **res_init})
    pre_commit = compliant_dir / ".pre-commit-config.yaml"
    ci_yml = compliant_dir / ".github" / "workflows" / "agent-lint.yml"
    if res_init["exit_code"] != 0 or not pre_commit.is_file() or not ci_yml.is_file():
        failures.append("compliant_init failed to create template files")

    pre_commit.write_text("custom: true\n", encoding="utf-8")
    res_init_keep = _run_cli(["init", "."], compliant_dir)
    runs.append({"case": "compliant_init_no_overwrite", **res_init_keep})
    if pre_commit.read_text(encoding="utf-8") != "custom: true\n":
        failures.append("init overwrote existing file without --force")

    res_init_force = _run_cli(["init", ".", "--force"], compliant_dir)
    runs.append({"case": "compliant_init_force", **res_init_force})
    if pre_commit.read_text(encoding="utf-8") == "custom: true\n":
        failures.append("init --force did not overwrite existing file")

    res_after_init = _run_cli(["check", ".", "--accept", "--json"], compliant_dir)
    runs.append({"case": "compliant_after_init", **res_after_init})
    if res_after_init["exit_code"] != 0:
        failures.append("compliant repo failed check after init")
    return failures


def _verify_warning_and_violating(
    warn_dir: Path,
    bad_dir: Path,
    runs: list[dict[str, object]],
) -> list[str]:
    """Run assertions on warning-only and violating fixtures plus self-check."""
    failures: list[str] = []
    res_warn = _run_cli(["check", ".", "--json"], warn_dir)
    runs.append({"case": "warning_check", **res_warn})
    warn_rules = _extract_rule_ids(res_warn)
    if res_warn["exit_code"] != 0 or not EXPECTED_WARN_RULES.issubset(warn_rules):
        failures.append(f"warning_check mismatch: exit={res_warn['exit_code']} rules={sorted(warn_rules)}")

    res_bad = _run_cli(["check", ".", "--accept", "--json"], bad_dir)
    runs.append({"case": "violating_accept", **res_bad})
    bad_rules = _extract_rule_ids(res_bad)
    missing = EXPECTED_ERROR_RULES - bad_rules
    if res_bad["exit_code"] != 1 or missing:
        failures.append(f"violating_accept mismatch: exit={res_bad['exit_code']} missing={sorted(missing)}")

    expected_suffixes = {".py", ".js", ".ts", ".go", ".sh", ".sql", ".html"}
    got_suffixes = _extract_nocmt_suffixes(res_bad)
    if not expected_suffixes.issubset(got_suffixes):
        failures.append(f"NOCMT001 missing languages: {sorted(expected_suffixes - got_suffixes)}")

    expected_pairs = {
        ("src/bad_py.py", "AI001"),
        ("src/bad_py.py", "AI002"),
        ("src/bad_py.py", "AI003"),
        ("src/bad_py.py", "NOHASH001"),
        ("src/conflict.js", "AI002"),
    }
    missing_pairs = expected_pairs - _extract_path_rules(res_bad)
    if missing_pairs:
        failures.append(f"violating_accept missing path rules: {sorted(missing_pairs)}")

    res_self = _run_cli(["check", ".", "--json"], REPO_ROOT)
    runs.append({"case": "self_check", **res_self})
    self_payload = res_self["json"]
    self_errors = self_payload.get("error_count") if isinstance(self_payload, dict) else -1
    if res_self["exit_code"] != 0 or self_errors != 0:
        failures.append(f"self_check failed: exit={res_self['exit_code']} errors={self_errors}")
    return failures


def _write_artifacts(runs: list[dict[str, object]], failures: list[str]) -> None:
    """Persist verifiable JSON and Markdown artifacts under e2e/artifacts/."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "runs": [
            {
                "case": r["case"],
                "command": r["command"],
                "exit_code": r["exit_code"],
                "rule_ids": sorted(_extract_rule_ids(r)) if r.get("json") else [],
            }
            for r in runs
        ],
    }
    _write(ARTIFACTS_DIR / "e2e-report.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    lines = [
        "# E2E 端到端验证报告",
        "",
        f"**结论**：状态 `{report['status']}`，共执行 {len(runs)} 项检查，失败 {len(failures)} 项。",
        "",
        "| 用例 | 退出码 | 命中规则 |",
        "| :--- | :--- | :--- |",
    ]
    for item in report["runs"]:
        rules_text = ", ".join(item["rule_ids"]) if item["rule_ids"] else "无"
        lines.append(f"| `{item['case']}` | `{item['exit_code']}` | {rules_text} |")
    if failures:
        lines.extend(["", "## 失败详情", *[f"- {msg}" for msg in failures]])
    _write(ARTIFACTS_DIR / "e2e-summary.md", "\n".join(lines) + "\n")


def main() -> int:
    """Run all end-to-end tests and emit verifiable artifacts."""
    runs: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="agent_lint_e2e_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        compliant_dir = tmp_root / "compliant_repo"
        warn_dir = tmp_root / "warning_repo"
        bad_dir = tmp_root / "violating_repo"
        _create_compliant_repo(compliant_dir)
        _create_warning_repo(warn_dir)
        _create_violating_repo(bad_dir)

        failures = _verify_compliant_and_init(compliant_dir, runs)
        failures.extend(_verify_warning_and_violating(warn_dir, bad_dir, runs))

    _write_artifacts(runs, failures)
    if failures:
        for msg in failures:
            print(f"E2E FAIL: {msg}", file=sys.stderr)
        return 1
    print(f"E2E PASS: {len(runs)} cases verified. Artifacts saved in e2e/artifacts/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
