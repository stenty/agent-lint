"""Acceptance-mode checks triggered by --accept (ACC001, ACC002, ACC003)."""

from pathlib import Path

from agent_lint.models import ScanContext, Violation


def _check_e2e_artifacts(ctx: ScanContext) -> list[Violation]:
    """Require e2e/ and at least one non-empty file under e2e/artifacts/."""
    e2e_dir = ctx.root / "e2e"
    artifacts_dir = e2e_dir / "artifacts"
    if not e2e_dir.is_dir() or not artifacts_dir.is_dir():
        return [
            Violation(
                "ACC001",
                "ERROR",
                "e2e/artifacts",
                1,
                "缺少 e2e/ 或 e2e/artifacts/ 目录",
                "运行端到端测试并在 e2e/artifacts/ 生成可验证工件",
            )
        ]
    has_non_empty = any(p.is_file() and p.stat().st_size > 0 for p in artifacts_dir.rglob("*"))
    if not has_non_empty:
        return [
            Violation(
                "ACC001",
                "ERROR",
                "e2e/artifacts",
                1,
                "e2e/artifacts/ 下不存在非空工件文件",
                "运行端到端测试并保存非空结果工件",
            )
        ]
    return []


def _check_report_exists(ctx: ScanContext) -> list[Violation]:
    """Require at least one non-empty report*.md in root or doc/."""
    for file_path in ctx.all_files:
        rel = ctx.rel_paths[file_path]
        parts = Path(rel).parts
        is_root_report = len(parts) == 1 and parts[0].lower().startswith("report") and parts[0].lower().endswith(".md")
        is_doc_report = (
            len(parts) == 2
            and parts[0] == "doc"
            and parts[1].lower().startswith("report")
            and parts[1].lower().endswith(".md")
        )
        if (is_root_report or is_doc_report) and file_path.stat().st_size > 0:
            return []
    return [
        Violation(
            "ACC002",
            "ERROR",
            "doc/report.md",
            1,
            "根目录或 doc/ 下缺少非空的阶段费曼汇报 (report*.md)",
            "编写通俗易懂的阶段费曼汇报",
        )
    ]


def _is_valid_puml(text: str) -> bool:
    """Verify balanced @startuml and @enduml tags."""
    depth = 0
    count = 0
    for raw_line in text.splitlines():
        token = raw_line.strip().lower()
        if token.startswith("@startuml"):
            depth += 1
            count += 1
        elif token.startswith("@enduml"):
            depth -= 1
            if depth < 0:
                return False
    return count > 0 and depth == 0


def _check_puml_files(ctx: ScanContext) -> list[Violation]:
    """Require at least one .puml file and validate closed @startuml/@enduml tags."""
    puml_files = [p for p in ctx.all_files if p.suffix.lower() == ".puml"]
    if not puml_files:
        return [
            Violation(
                "ACC003",
                "ERROR",
                "doc/progress.puml",
                1,
                "验收模式要求项目中存在 .puml 进度图文件",
                "绘制并保存包含 @startuml/@enduml 的 PlantUML 进度图",
            )
        ]
    violations: list[Violation] = []
    for puml in puml_files:
        rel = ctx.rel_paths[puml]
        text = ctx.text_cache.get(puml)
        if text is None or not _is_valid_puml(text):
            violations.append(
                Violation(
                    "ACC003",
                    "ERROR",
                    rel,
                    1,
                    "PlantUML 文件缺少闭合的 @startuml 与 @enduml 标签",
                    "确保 @startuml 与 @enduml 成对闭合",
                )
            )
    return violations


def run_accept_rules(ctx: ScanContext) -> list[Violation]:
    """Run all --accept acceptance gate rules."""
    violations: list[Violation] = []
    violations.extend(_check_e2e_artifacts(ctx))
    violations.extend(_check_report_exists(ctx))
    violations.extend(_check_puml_files(ctx))
    return violations
