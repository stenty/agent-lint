"""Python AST and source checks for tests, hash/auth, error swallowing, paths, breakpoints, and complexity."""

import ast
import re
from pathlib import Path

from agent_lint.models import ScanContext, Violation
from agent_lint.runner import SOURCE_EXTENSIONS

FORBIDDEN_TEST_MODULES = {"unittest", "pytest"}
FORBIDDEN_HASH_MODULES = {
    "hashlib",
    "hmac",
    "bcrypt",
    "argon2",
    "passlib",
    "jwt",
    "pyjwt",
    "authlib",
    "itsdangerous",
    "cryptography",
}
FORBIDDEN_HASH_CALLS = {
    "md5",
    "sha1",
    "sha224",
    "sha256",
    "sha384",
    "sha512",
    "blake2b",
    "blake2s",
    "pbkdf2_hmac",
    "scrypt",
    "verify_password",
    "hash_password",
    "check_password_hash",
    "generate_password_hash",
}
LOCAL_ABS_PATH_RE = re.compile(
    r"(?i)(?:[a-z]:[/\\]{1,2}(?:users|code|documents|desktop|projects|downloads)[/\\]|/(?:users|home)/[a-z0-9._-]+/)"
)
JS_TS_TEST_SUFFIXES = (".spec.ts", ".test.ts", ".spec.js", ".test.js")
MAX_FUNC_LINES = 60
MAX_NESTING_DEPTH = 4
CONTROL_FLOW_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.TryStar,
    ast.Match,
)


def _is_in_e2e(rel_path: str) -> bool:
    """Return True if relative path is inside the e2e directory."""
    parts = Path(rel_path).parts
    return bool(parts) and parts[0] == "e2e"


def _is_forbidden_test_file(rel_path: str, name: str) -> bool:
    """Return True if filename or directory represents a unit test."""
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.endswith("_test.py") or name.endswith(JS_TS_TEST_SUFFIXES):
        return True
    parts = Path(rel_path).parts
    for idx in range(len(parts) - 1):
        if parts[idx] in {"test", "tests"} and parts[idx + 1] == "unit":
            return True
    return False


def _root_module_name(name: str | None) -> str:
    """Return top-level package name from a dotted module path."""
    if not name:
        return ""
    return name.split(".", 1)[0]


def _check_imports(node: ast.Import | ast.ImportFrom, rel: str, in_e2e: bool) -> list[Violation]:
    """Check Python import nodes for unit test frameworks and hash/auth libraries."""
    violations: list[Violation] = []
    if isinstance(node, ast.Import):
        names = [_root_module_name(alias.name) for alias in node.names]
    else:
        names = [_root_module_name(node.module)]
    for mod in names:
        if not in_e2e and mod in FORBIDDEN_TEST_MODULES:
            violations.append(
                Violation(
                    "TEST001",
                    "ERROR",
                    rel,
                    node.lineno,
                    f"禁止导入单元测试库 {mod}",
                    "删除单元测试并改用 e2e/ 端到端测试",
                )
            )
        if mod in FORBIDDEN_HASH_MODULES:
            violations.append(
                Violation(
                    "NOHASH001",
                    "ERROR",
                    rel,
                    node.lineno,
                    f"禁止导入 hash/认证库 {mod}",
                    "移除所有 hash 校验与认证依赖",
                )
            )
    return violations


def _call_target_name(node: ast.Call) -> tuple[str, str]:
    """Return (owner, function_name) for an AST Call node."""
    if isinstance(node.func, ast.Name):
        return "", node.func.id
    if isinstance(node.func, ast.Attribute):
        owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
        return owner, node.func.attr
    return "", ""


def _check_call(node: ast.Call, rel: str) -> list[Violation]:
    """Check Python Call nodes for hash/auth functions and debugger breakpoints."""
    owner, fn_name = _call_target_name(node)
    violations: list[Violation] = []
    if fn_name in FORBIDDEN_HASH_CALLS or owner in FORBIDDEN_HASH_MODULES:
        violations.append(
            Violation(
                "NOHASH001", "ERROR", rel, node.lineno, f"禁止调用 hash/认证函数 {fn_name}", "移除 hash 计算或认证调用"
            )
        )
    if fn_name == "breakpoint" and owner == "":
        violations.append(
            Violation("SEC001", "ERROR", rel, node.lineno, "禁止残留调试断点 breakpoint()", "删除 breakpoint() 调用")
        )
    if fn_name == "set_trace" and owner in {"pdb", "ipdb"}:
        violations.append(
            Violation("SEC001", "ERROR", rel, node.lineno, f"禁止残留调试断点 {owner}.set_trace()", "删除调试断点调用")
        )
    return violations


def _check_except(node: ast.ExceptHandler, rel: str) -> list[Violation]:
    """Flag bare except clauses and silent pass/ellipsis exception handlers."""
    if node.type is None:
        return [
            Violation(
                "AI001", "ERROR", rel, node.lineno, "禁止使用裸 except: 捕获全部异常", "指定具体异常类型并处理或上抛"
            )
        ]
    if len(node.body) != 1:
        return []
    stmt = node.body[0]
    is_pass = isinstance(stmt, ast.Pass)
    is_ellipsis = isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is ...
    if is_pass or is_ellipsis:
        return [
            Violation(
                "AI001",
                "ERROR",
                rel,
                node.lineno,
                "禁止静默吞掉异常 (except 中仅含 pass 或 ...)",
                "记录错误、处理回退逻辑或重新抛出异常",
            )
        ]
    return []


def _check_raise(node: ast.Raise, rel: str) -> list[Violation]:
    """Flag NotImplementedError placeholders."""
    exc = node.exc
    target = exc.func if isinstance(exc, ast.Call) else exc
    if isinstance(target, ast.Name) and target.id == "NotImplementedError":
        return [
            Violation(
                "AI002",
                "ERROR",
                rel,
                node.lineno,
                "禁止残留 NotImplementedError 未实现占位",
                "补全真实实现或移除占位代码",
            )
        ]
    return []


def _iter_child_blocks(node: ast.AST) -> list[list[ast.stmt]]:
    """Return nested statement lists belonging to a control-flow node."""
    blocks: list[list[ast.stmt]] = []
    for attr in ("body", "orelse", "finalbody"):
        child = getattr(node, attr, None)
        if isinstance(child, list):
            blocks.append(child)
    if isinstance(node, ast.Try | ast.TryStar):
        blocks.extend(handler.body for handler in node.handlers)
    if isinstance(node, ast.Match):
        blocks.extend(case.body for case in node.cases)
    return blocks


def _max_nesting_depth(stmts: list[ast.stmt], depth: int = 0) -> int:
    """Compute maximum control-flow nesting depth within a statement list."""
    best = depth
    for stmt in stmts:
        if not isinstance(stmt, CONTROL_FLOW_NODES):
            continue
        next_depth = depth + 1
        best = max(best, next_depth)
        if isinstance(stmt, ast.If) and len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
            best = max(best, _max_nesting_depth(stmt.body, next_depth))
            best = max(best, _max_nesting_depth(stmt.orelse, depth))
            continue
        for block in _iter_child_blocks(stmt):
            best = max(best, _max_nesting_depth(block, next_depth))
    return best


def _check_function_complexity(node: ast.FunctionDef | ast.AsyncFunctionDef, rel: str) -> list[Violation]:
    """Warn when a single function exceeds 60 lines or nesting depth 4."""
    violations: list[Violation] = []
    end_line = node.end_lineno or node.lineno
    length = end_line - node.lineno + 1
    if length > MAX_FUNC_LINES:
        violations.append(
            Violation(
                "COMPLEX001",
                "WARN",
                rel,
                node.lineno,
                f"函数 {node.name} 共 {length} 行，超过 {MAX_FUNC_LINES} 行上限",
                "拆分为职责单一的小函数",
            )
        )
    depth = _max_nesting_depth(node.body)
    if depth > MAX_NESTING_DEPTH:
        violations.append(
            Violation(
                "COMPLEX001",
                "WARN",
                rel,
                node.lineno,
                f"函数 {node.name} 控制流嵌套 {depth} 层，超过 {MAX_NESTING_DEPTH} 层上限",
                "使用早返回或提取辅助函数降低嵌套",
            )
        )
    return violations


def _scan_python_ast(text: str, rel: str) -> list[Violation]:
    """Parse Python source into AST and run all Python AST rules."""
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError:
        return []
    in_e2e = _is_in_e2e(rel)
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            violations.extend(_check_imports(node, rel, in_e2e))
        elif isinstance(node, ast.Call):
            violations.extend(_check_call(node, rel))
        elif isinstance(node, ast.ExceptHandler):
            violations.extend(_check_except(node, rel))
        elif isinstance(node, ast.Raise):
            violations.extend(_check_raise(node, rel))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if LOCAL_ABS_PATH_RE.search(node.value):
                violations.append(
                    Violation(
                        "AI003",
                        "ERROR",
                        rel,
                        node.lineno,
                        "禁止硬编码本机绝对路径",
                        "改用相对路径或 Path(__file__) 动态定位",
                    )
                )
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            violations.extend(_check_function_complexity(node, rel))
    return violations


def _scan_non_python_paths(text: str, rel: str) -> list[Violation]:
    """Scan non-Python source files for hardcoded local absolute paths."""
    violations: list[Violation] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        if LOCAL_ABS_PATH_RE.search(line):
            violations.append(Violation("AI003", "ERROR", rel, idx, "禁止硬编码本机绝对路径", "改用相对路径或环境变量"))
    return violations


def run_python_rules(ctx: ScanContext) -> list[Violation]:
    """Run unit-test prohibition, Python AST rules, and source path checks."""
    violations: list[Violation] = []
    for file_path in ctx.all_files:
        rel = ctx.rel_paths[file_path]
        if not _is_in_e2e(rel) and _is_forbidden_test_file(rel, file_path.name):
            violations.append(
                Violation(
                    "TEST001", "ERROR", rel, 1, "禁止在 e2e/ 之外存在单元测试文件", "删除单元测试并改用 e2e/ 端到端测试"
                )
            )
        suffix = file_path.suffix.lower()
        text = ctx.text_cache.get(file_path)
        if text is None:
            continue
        if suffix == ".py":
            violations.extend(_scan_python_ast(text, rel))
        elif suffix in SOURCE_EXTENSIONS:
            violations.extend(_scan_non_python_paths(text, rel))
    return violations
