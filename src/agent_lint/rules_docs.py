import re
from pathlib import Path

from agent_lint.models import ScanContext, Violation

TRANSLATIONESE_WORDS = ("进行", "作为", "对于", "值得注意的是", "总而言之", "综上所述")
CONTRAST_RE = re.compile(r"(?:不是[^，。；！？\n]{1,25}[，,]?而是|是[^，。；！？\n]{1,25}[，,]不是)")
DEFENSIVE_WORDS = ("不能证明", "不能认定", "不代表", "不等于", "不足以判断", "不能保证", "仅供参考", "无法保证")
INLINE_CODE_RE = re.compile(r"`[^`]+`")
CONCLUSION_KEYWORDS = ("核心结论", "结论", "摘要")


def _is_doc_target(rel: str, name: str) -> bool:
    if not name.lower().endswith(".md"):
        return False
    parts = Path(rel).parts
    return (bool(parts) and parts[0] == "doc") or name.lower().startswith("report")


def _check_doc_style(text: str, rel: str) -> list[Violation]:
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
        contrast_hits = CONTRAST_RE.findall(cleaned)
        if contrast_hits:
            joined = "、".join(contrast_hits)
            violations.append(
                Violation(
                    "DOC003",
                    "WARN",
                    rel,
                    idx,
                    f"文档存在禁用对比句式: {joined}",
                    "直接陈述事实与边界，禁用此类对比句式",
                )
            )
        defensive_hits = [word for word in DEFENSIVE_WORDS if word in cleaned]
        if defensive_hits:
            joined = "、".join(defensive_hits)
            violations.append(
                Violation(
                    "DOC004",
                    "WARN",
                    rel,
                    idx,
                    f"文档存在禁用防御性表达或否定式限定: {joined}",
                    "直接阐明已知事实、前提条件与风险",
                )
            )
    return violations


def _check_report_conclusion(text: str, rel: str) -> list[Violation]:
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
    violations: list[Violation] = []
    for file_path, text in ctx.text_cache.items():
        rel = ctx.rel_paths[file_path]
        name = file_path.name
        if _is_doc_target(rel, name):
            violations.extend(_check_doc_style(text, rel))
        if name.lower().startswith("report") and name.lower().endswith(".md"):
            violations.extend(_check_report_conclusion(text, rel))
    return violations
