"""CLI entry point for agent-lint check and init commands."""

import argparse
import json
import sys
from pathlib import Path

from agent_lint.models import Violation
from agent_lint.rules_accept import run_accept_rules
from agent_lint.rules_comments import run_comment_rules
from agent_lint.rules_docs import run_doc_rules
from agent_lint.rules_python import run_python_rules
from agent_lint.rules_repo import run_repo_rules
from agent_lint.rules_ruff import run_ruff_rules
from agent_lint.runner import build_scan_context


def _configure_stdio() -> None:
    """Use UTF-8 for stdout and stderr on Windows consoles when supported."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _sort_key(violation: Violation) -> tuple[int, str, int, str]:
    """Sort errors before warnings, then by path, line, and rule ID."""
    level_rank = 0 if violation.level == "ERROR" else 1
    return (level_rank, violation.path, violation.line, violation.rule_id)


def _cmd_check(target: Path, accept: bool, as_json: bool) -> int:
    """Execute lint checks against target repository and emit report."""
    root = target.resolve()
    if not root.is_dir():
        print(f"[ERROR] CLI001 {target}:1 目标路径不存在或不是目录 | 建议: 传入有效的项目根目录", file=sys.stderr)
        return 1
    ctx = build_scan_context(root)
    violations: list[Violation] = []
    violations.extend(run_repo_rules(ctx))
    violations.extend(run_python_rules(ctx))
    violations.extend(run_comment_rules(ctx))
    violations.extend(run_ruff_rules(ctx))
    violations.extend(run_doc_rules(ctx))
    if accept:
        violations.extend(run_accept_rules(ctx))
    violations.sort(key=_sort_key)

    errors = sum(1 for item in violations if item.level == "ERROR")
    warnings = sum(1 for item in violations if item.level == "WARN")
    exit_code = 1 if errors > 0 else 0

    if as_json:
        payload = {
            "root": root.as_posix(),
            "accept": accept,
            "files_scanned": len(ctx.all_files),
            "error_count": errors,
            "warning_count": warnings,
            "exit_code": exit_code,
            "violations": [item.to_dict() for item in violations],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in violations:
            print(item.format_line())
        print(f"Checked {len(ctx.all_files)} files: {errors} errors, {warnings} warnings")
    return exit_code


def _cmd_init(target: Path, force: bool) -> int:
    """Generate reusable pre-commit and GitHub Actions workflow templates."""
    root = target.resolve()
    if not root.is_dir():
        print(f"Target directory does not exist: {target}", file=sys.stderr)
        return 1
    templates_dir = Path(__file__).resolve().parent / "templates"
    targets = [
        (templates_dir / "pre-commit.yaml", root / ".pre-commit-config.yaml"),
        (templates_dir / "ci-agent-lint.yml", root / ".github" / "workflows" / "agent-lint.yml"),
    ]
    for src, dst in targets:
        if dst.exists() and not force:
            print(f"Skipped existing {dst.relative_to(root).as_posix()} (use --force to overwrite)")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Created {dst.relative_to(root).as_posix()}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(prog="agent-lint", description="Reusable repository linter for AI agents.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Run lint checks on a repository")
    check_parser.add_argument("path", nargs="?", default=".", help="Repository root path (default: .)")
    check_parser.add_argument("--accept", action="store_true", help="Enable stage acceptance checks (ACC001-ACC003)")
    check_parser.add_argument("--json", action="store_true", help="Output structured JSON report")

    init_parser = subparsers.add_parser("init", help="Generate pre-commit and GitHub Actions config templates")
    init_parser.add_argument("path", nargs="?", default=".", help="Repository root path (default: .)")
    init_parser.add_argument("--force", action="store_true", help="Overwrite existing config files")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI main entry point."""
    _configure_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        return _cmd_check(Path(args.path), accept=args.accept, as_json=args.json)
    if args.command == "init":
        return _cmd_init(Path(args.path), force=args.force)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
