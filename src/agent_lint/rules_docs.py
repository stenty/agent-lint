"""Documentation style checks (DOC001 and DOC002, Warning level)."""

import re
from pathlib import Path

from agent_lint.models import ScanContext, Violation

TRANSLATIONESE_WORDS = ("进行", "作为", "对于", "值得注意的是", "总而言之", "综上所述")
INLINE_CODE_RE = re.compile(r"`[^`]+`")
CONCLUSION_KEYWORDS = ("核心结论", "结论", "摘要")


def _is_doc_target(rel: str, name: str) -> bool:
    """Return True if markdown file resides in doc/ or is a report*.md file."""
    if not name.lower().endswith(".md"):
        return False
    parts = Path(rel).parts
    return (bool(parts) and parts[0] == "doc") or name.lower().startswith("report")


def _check_doc_style(text: str, rel: str) -> list[Violation]:
    """Warn on translationese phrasing outside fenced code blocks, blockquotes, and inline code."""
    violations: list[Violation] = []
    in_fence = False
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        cleaned = INLINE_CODE_RE.sub("", line)
        hits = [word for word in TRANSLATIONESE_WORDS if word in cleaned]
        if hits:
            joined = "、".join(hits)
            violations.append(
                Violation(
                    "DOC001", "WARN", rel, idx, f"文档存在高频翻译腔或套话: {joined}", "改用直接动词与简明中文表达"
                )
            )
    return violations


def _check_report_conclusion(text: str, rel: str) -> list[Violation]:
    """Warn if report*.md lacks a conclusion keyword within the first 15 lines."""
    head = "\n".join(text.splitlines()[:15])
    if any(keyword in head for keyword in CONCLUSION_KEYWORDS):
        return []
    return [
        Violation(
            "DOC002",
            "WARN",
            rel,
            1,
            "汇报前 15 行缺少“核心结论 / 结论 / 摘要”关键字",
            "遵循金字塔原理，在开头先写核心结论",
        )
    ]


def run_doc_rules(ctx: ScanContext) -> list[Violation]:
    """Run DOC001 and DOC002 across doc/ and report*.md files."""
    violations: list[Violation] = []
    for file_path, text in ctx.text_cache.items():
        rel = ctx.rel_paths[file_path]
        name = file_path.name
        if _is_doc_target(rel, name):
            violations.extend(_check_doc_style(text, rel))
        if name.lower().startswith("report") and name.lower().endswith(".md"):
            violations.extend(_check_report_conclusion(text, rel))
    return violations
