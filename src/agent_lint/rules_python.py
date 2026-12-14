import ast
import re

from agent_lint.models import ScanContext, Violation
from agent_lint.runner import SOURCE_EXTENSIONS

FORBIDDEN_MOCK_MODULES = {
    "mock",
    "pytest_mock",
    "responses",
    "respx",
    "freezegun",
    "httpretty",
    "vcr",
    "flexmock",
    "mox",
}
FORBIDDEN_MOCK_PARAMS = {"mocker", "monkeypatch"}
FORBIDDEN_MOCK_CALLS = {
    "Mock",
    "MagicMock",
    "AsyncMock",
    "NonCallableMock",
    "NonCallableMagicMock",
    "PropertyMock",
    "create_autospec",
    "patch",
}
NON_PY_MOCK_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".cs"}
NON_PY_MOCK_RE = re.compile(
    r"(?:jest\.(?:mock|spyOn)\s*\(|vi\.(?:mock|spyOn)\s*\(|sinon\.|\bgomock\b|\bmockall\b|Mockito\.)"
)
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


def _root_module_name(name: str | None) -> str:
    if not name:
        return ""
    return name.split(".", 1)[0]


def _mock_import_violation(rel: str, line: int, mod: str) -> Violation:
    return Violation(
        "NOMOCK001",
        "ERROR",
        rel,
        line,
        f"禁止导入 Mock 库 {mod}",
        "移除 Mock 依赖并改用真实依赖集成测试",
    )


def _hash_import_violation(rel: str, line: int, mod: str) -> Violation:
    return Violation(
        "NOHASH001",
        "ERROR",
        rel,
        line,
        f"禁止导入 hash/认证库 {mod}",
        "移除所有 hash 校验与认证依赖",
    )


def _check_imports(node: ast.Import | ast.ImportFrom, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name == "unittest.mock" or alias.name.startswith("unittest.mock."):
                violations.append(_mock_import_violation(rel, node.lineno, alias.name))
                continue
            mod = _root_module_name(alias.name)
            if mod in FORBIDDEN_MOCK_MODULES:
                violations.append(_mock_import_violation(rel, node.lineno, mod))
            if mod in FORBIDDEN_HASH_MODULES:
                violations.append(_hash_import_violation(rel, node.lineno, mod))
        return violations

    mod_path = node.module or ""
    if mod_path == "unittest.mock" or mod_path.startswith("unittest.mock."):
        violations.append(_mock_import_violation(rel, node.lineno, mod_path))
        return violations
    if mod_path == "unittest" and any(alias.name == "mock" for alias in node.names):
        violations.append(_mock_import_violation(rel, node.lineno, "unittest.mock"))
    mod = _root_module_name(mod_path)
    if mod in FORBIDDEN_MOCK_MODULES:
        violations.append(_mock_import_violation(rel, node.lineno, mod))
    if mod in FORBIDDEN_HASH_MODULES:
        violations.append(_hash_import_violation(rel, node.lineno, mod))
    return violations


def _call_target_name(node: ast.Call) -> tuple[str, str]:
    if isinstance(node.func, ast.Name):
        return "", node.func.id
    if isinstance(node.func, ast.Attribute):
        owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
        return owner, node.func.attr
    return "", ""


def _check_call(node: ast.Call, rel: str) -> list[Violation]:
    owner, fn_name = _call_target_name(node)
    violations: list[Violation] = []
    is_patch_attr = owner == "patch" or (
        isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "patch"
    )
    if fn_name in FORBIDDEN_MOCK_CALLS or is_patch_attr or owner == "monkeypatch":
        target_label = f"{owner}.{fn_name}" if owner else fn_name
        violations.append(
            Violation(
                "NOMOCK001",
                "ERROR",
                rel,
                node.lineno,
                f"禁止调用 Mock/打补丁接口 {target_label}",
                "移除 Mock 构造与打补丁调用，改用真实依赖集成测试",
            )
        )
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


def _max_nesting_depth(stmts: list[ast.stmt], depth: int) -> int:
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
    depth = _max_nesting_depth(node.body, 0)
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


def _is_internal_function(name: str) -> bool:
    if not name.startswith("_"):
        return False
    return not (name.startswith("__") and name.endswith("__"))


def _check_function_params(node: ast.FunctionDef | ast.AsyncFunctionDef, rel: str) -> list[Violation]:
    violations: list[Violation] = []
    all_args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    if node.args.vararg is not None:
        all_args.append(node.args.vararg)
    if node.args.kwarg is not None:
        all_args.append(node.args.kwarg)
    for arg in all_args:
        if arg.arg in FORBIDDEN_MOCK_PARAMS:
            violations.append(
                Violation(
                    "NOMOCK001",
                    "ERROR",
                    rel,
                    arg.lineno,
                    f"禁止使用 pytest Mock 夹具参数 {arg.arg}",
                    "移除 Mock 夹具参数并改用真实依赖集成测试",
                )
            )
    if _is_internal_function(node.name) and (
        node.args.defaults or any(default is not None for default in node.args.kw_defaults)
    ):
        violations.append(
            Violation(
                "PARAM001",
                "ERROR",
                rel,
                node.lineno,
                "内部函数禁止设置参数默认值",
                "移除默认值并由调用方显式传参",
            )
        )
    return violations


def _check_docstring(
    node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, rel: str
) -> list[Violation]:
    if not node.body:
        return []
    first = node.body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        return [
            Violation(
                "NOCMT001",
                "ERROR",
                rel,
                first.lineno,
                "禁止在 Python 代码中编写 docstring",
                "删除 docstring，仅在阐明设计动因时使用 # WHY: 注释",
            )
        ]
    return []


def _check_string_literal(node: ast.Constant, rel: str) -> list[Violation]:
    if isinstance(node.value, str) and LOCAL_ABS_PATH_RE.search(node.value):
        return [
            Violation(
                "AI003",
                "ERROR",
                rel,
                node.lineno,
                "禁止硬编码本机绝对路径",
                "改用相对路径或 Path(__file__) 动态定位",
            )
        ]
    return []


def _scan_ast_node(node: ast.AST, rel: str) -> list[Violation]:
    if isinstance(node, ast.Module | ast.ClassDef):
        return _check_docstring(node, rel)
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        violations = _check_docstring(node, rel)
        violations.extend(_check_function_params(node, rel))
        violations.extend(_check_function_complexity(node, rel))
        return violations
    if isinstance(node, ast.Import | ast.ImportFrom):
        return _check_imports(node, rel)
    if isinstance(node, ast.Call):
        return _check_call(node, rel)
    if isinstance(node, ast.ExceptHandler):
        return _check_except(node, rel)
    if isinstance(node, ast.Raise):
        return _check_raise(node, rel)
    if isinstance(node, ast.Constant):
        return _check_string_literal(node, rel)
    return []


def _scan_python_ast(text: str, rel: str) -> list[Violation]:
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError:
        return []
    violations: list[Violation] = []
    for node in ast.walk(tree):
        violations.extend(_scan_ast_node(node, rel))
    return violations


def _scan_non_python_sources(text: str, rel: str, suffix: str) -> list[Violation]:
    violations: list[Violation] = []
    check_mock = suffix in NON_PY_MOCK_SUFFIXES
    for idx, line in enumerate(text.splitlines(), start=1):
        if LOCAL_ABS_PATH_RE.search(line):
            violations.append(Violation("AI003", "ERROR", rel, idx, "禁止硬编码本机绝对路径", "改用相对路径或环境变量"))
        if check_mock:
            match = NON_PY_MOCK_RE.search(line)
            if match:
                violations.append(
                    Violation(
                        "NOMOCK001",
                        "ERROR",
                        rel,
                        idx,
                        f"禁止调用 Mock 接口 {match.group(0)}",
                        "移除 Mock 调用并改用真实依赖集成测试",
                    )
                )
    return violations


def run_python_rules(ctx: ScanContext) -> list[Violation]:
    violations: list[Violation] = []
    for file_path in ctx.all_files:
        rel = ctx.rel_paths[file_path]
        suffix = file_path.suffix.lower()
        text = ctx.text_cache.get(file_path)
        if text is None:
            continue
        if suffix == ".py":
            violations.extend(_scan_python_ast(text, rel))
        elif suffix in SOURCE_EXTENSIONS:
            violations.extend(_scan_non_python_sources(text, rel, suffix))
    return violations
