"""Cross-language comment prohibition checks (NOCMT001)."""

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


def _comment_violation(rel: str, line: int) -> Violation:
    """Create a standard NOCMT001 violation."""
    return Violation(
        "NOCMT001",
        "ERROR",
        rel,
        line,
        "禁止在源码文件中编写普通注释",
        "删除注释；Python 接口说明请改用 docstring",
    )


def _scan_python_comments(text: str, rel: str) -> list[Violation]:
    """Scan Python source using stdlib tokenize, preserving docstrings and line-1 shebang."""
    violations: list[Violation] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok in tokens:
            if tok.type != tokenize.COMMENT:
                continue
            if tok.start[0] == 1 and tok.string.startswith("#!"):
                continue
            violations.append(_comment_violation(rel, tok.start[0]))
    except (tokenize.TokenError, IndentationError):
        return violations
    return violations


def _advance_quoted(text: str, start: int, quote: str, line: int, escape_char: str | None) -> tuple[int, int]:
    """Advance index past a quoted literal, tracking line count."""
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
    """Advance index to the end of a single-line comment."""
    newline = text.find("\n", start)
    return len(text) if newline == -1 else newline


def _advance_block_comment(text: str, start: int, line: int, end_token: str) -> tuple[int, int]:
    """Advance index past a block comment, tracking newlines."""
    end_idx = text.find(end_token, start)
    if end_idx == -1:
        return len(text), line + text[start:].count("\n")
    finish = end_idx + len(end_token)
    return finish, line + text[start:finish].count("\n")


def _scan_c_style(text: str, rel: str) -> list[Violation]:
    """Scan C/JS/TS/Go/Rust/Java-family source for // and /* */ comments."""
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
            violations.append(_comment_violation(rel, line))
            idx = _advance_line_comment(text, idx + 2)
        elif text.startswith("/*", idx):
            violations.append(_comment_violation(rel, line))
            idx, line = _advance_block_comment(text, idx + 2, line, "*/")
        else:
            idx += 1
    return violations


def _scan_hash_style(text: str, rel: str, suffix: str) -> list[Violation]:
    """Scan shell/PowerShell/Ruby/R source for # comments, preserving line-1 shebang."""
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
            if not is_shebang:
                violations.append(_comment_violation(rel, line))
            idx = _advance_line_comment(text, idx + 1)
        else:
            idx += 1
    return violations


def _scan_sql(text: str, rel: str) -> list[Violation]:
    """Scan SQL source for -- and /* */ comments outside string literals."""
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
            violations.append(_comment_violation(rel, line))
            idx = _advance_line_comment(text, idx + 2)
        elif text.startswith("/*", idx):
            violations.append(_comment_violation(rel, line))
            idx, line = _advance_block_comment(text, idx + 2, line, "*/")
        else:
            idx += 1
    return violations


def _scan_markup(text: str, rel: str) -> list[Violation]:
    """Scan HTML/XML/Vue/Svelte source for <!-- --> comments."""
    violations: list[Violation] = []
    idx = 0
    line = 1
    while True:
        found = text.find("<!--", idx)
        if found == -1:
            break
        line += text[idx:found].count("\n")
        violations.append(_comment_violation(rel, line))
        idx, line = _advance_block_comment(text, found + 4, line, "-->")
    return violations


def run_comment_rules(ctx: ScanContext) -> list[Violation]:
    """Run NOCMT001 across all supported source file extensions."""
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
