import io
import tokenize

from agent_lint.models import ScanContext, Violation

C_STYLE_SUFFIXES = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".java",
    ".cs",
    ".kt",
    ".swift",
}
HASH_STYLE_SUFFIXES = {".sh", ".bash", ".zsh", ".ps1", ".rb", ".r"}
SQL_SUFFIXES = {".sql"}
MARKUP_SUFFIXES = {".html", ".xml", ".vue", ".svelte"}


def _is_why_comment(body: str) -> bool:
    cleaned = body.strip()
    if not cleaned.startswith("WHY:"):
        return False
    return bool(cleaned[4:].strip())


def _comment_violation(rel: str, line: int) -> Violation:
    return Violation(
        "NOCMT001",
        "ERROR",
        rel,
        line,
        "禁止在源码文件中编写普通注释",
        "删除普通注释；仅在阐明设计动因时保留 WHY: 注释",
    )


def _scan_python_comments(text: str, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok in tokens:
            if tok.type != tokenize.COMMENT:
                continue
            if tok.start[0] == 1 and tok.string.startswith("#!"):
                continue
            if _is_why_comment(tok.string.lstrip("#")):
                continue
            violations.append(_comment_violation(rel, tok.start[0]))
    except (tokenize.TokenError, IndentationError):
        return violations
    return violations


def _advance_quoted(text: str, start: int, quote: str, line: int, escape_char: str | None) -> tuple[int, int]:
    idx = start + 1
    length = len(text)
    while idx < length:
        ch = text[idx]
        if ch == "\n":
            line += 1
        if escape_char and ch == escape_char:
            if idx + 1 < length and text[idx + 1] == "\n":
                line += 1
            idx += 2
            continue
        if ch == quote:
            return idx + 1, line
        idx += 1
    return length, line


def _advance_line_comment(text: str, start: int) -> int:
    newline = text.find("\n", start)
    return len(text) if newline == -1 else newline


def _advance_block_comment(text: str, start: int, line: int, end_token: str) -> tuple[int, int]:
    end_idx = text.find(end_token, start)
    if end_idx == -1:
        return len(text), line + text[start:].count("\n")
    finish = end_idx + len(end_token)
    return finish, line + text[start:finish].count("\n")


def _scan_c_style(text: str, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    idx = 0
    line = 1
    length = len(text)
    while idx < length:
        ch = text[idx]
        if ch == "\n":
            line += 1
            idx += 1
        elif ch in {"'", '"', "`"}:
            idx, line = _advance_quoted(text, idx, ch, line, "\\")
        elif text.startswith("//", idx):
            end = _advance_line_comment(text, idx + 2)
            if not _is_why_comment(text[idx + 2 : end]):
                violations.append(_comment_violation(rel, line))
            idx = end
        elif text.startswith("/*", idx):
            finish, next_line = _advance_block_comment(text, idx + 2, line, "*/")
            raw_body = text[idx + 2 : finish]
            if raw_body.endswith("*/"):
                raw_body = raw_body[:-2]
            if not _is_why_comment(raw_body):
                violations.append(_comment_violation(rel, line))
            idx, line = finish, next_line
        else:
            idx += 1
    return violations


def _scan_hash_style(text: str, rel: str, suffix: str) -> list[Violation]:
    violations: list[Violation] = []
    idx = 0
    line = 1
    length = len(text)
    escape = "`" if suffix == ".ps1" else "\\"
    while idx < length:
        ch = text[idx]
        if ch == "\n":
            line += 1
            idx += 1
        elif ch in {"'", '"'}:
            q_escape = None if (ch == "'" and suffix in {".sh", ".bash", ".zsh", ".ps1"}) else escape
            idx, line = _advance_quoted(text, idx, ch, line, q_escape)
        elif ch == "#":
            is_shebang = line == 1 and idx == 0 and text.startswith("#!", idx)
            is_shell_len = suffix in {".sh", ".bash", ".zsh"} and idx > 0 and text[idx - 1] in {"$", "{"}
            if is_shell_len:
                idx += 1
                continue
            end = _advance_line_comment(text, idx + 1)
            if not is_shebang and not _is_why_comment(text[idx + 1 : end]):
                violations.append(_comment_violation(rel, line))
            idx = end
        else:
            idx += 1
    return violations


def _scan_sql(text: str, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    idx = 0
    line = 1
    length = len(text)
    while idx < length:
        ch = text[idx]
        if ch == "\n":
            line += 1
            idx += 1
        elif ch in {"'", '"'}:
            idx, line = _advance_quoted(text, idx, ch, line, None)
        elif text.startswith("--", idx):
            end = _advance_line_comment(text, idx + 2)
            if not _is_why_comment(text[idx + 2 : end]):
                violations.append(_comment_violation(rel, line))
            idx = end
        elif text.startswith("/*", idx):
            finish, next_line = _advance_block_comment(text, idx + 2, line, "*/")
            raw_body = text[idx + 2 : finish]
            if raw_body.endswith("*/"):
                raw_body = raw_body[:-2]
            if not _is_why_comment(raw_body):
                violations.append(_comment_violation(rel, line))
            idx, line = finish, next_line
        else:
            idx += 1
    return violations


def _scan_markup(text: str, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    idx = 0
    line = 1
    while True:
        found = text.find("<!--", idx)
        if found == -1:
            break
        line += text[idx:found].count("\n")
        finish, next_line = _advance_block_comment(text, found + 4, line, "-->")
        raw_body = text[found + 4 : finish]
        if raw_body.endswith("-->"):
            raw_body = raw_body[:-3]
        if not _is_why_comment(raw_body):
            violations.append(_comment_violation(rel, line))
        idx, line = finish, next_line
    return violations


def run_comment_rules(ctx: ScanContext) -> list[Violation]:
    violations: list[Violation] = []
    for file_path, text in ctx.text_cache.items():
        rel = ctx.rel_paths[file_path]
        suffix = file_path.suffix.lower()
        if suffix == ".py":
            violations.extend(_scan_python_comments(text, rel))
        elif suffix in C_STYLE_SUFFIXES:
            violations.extend(_scan_c_style(text, rel))
        elif suffix in HASH_STYLE_SUFFIXES:
            violations.extend(_scan_hash_style(text, rel, suffix))
        elif suffix in SQL_SUFFIXES:
            violations.extend(_scan_sql(text, rel))
        elif suffix in MARKUP_SUFFIXES:
            violations.extend(_scan_markup(text, rel))
    return violations
