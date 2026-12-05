"""Repository file discovery and shared UTF-8 loading."""

import os
from pathlib import Path

from agent_lint.models import ScanContext, Violation

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".ruff_cache",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    ".eggs",
}

SOURCE_EXTENSIONS = {
    ".py",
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
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".rb",
    ".r",
    ".sql",
    ".html",
    ".xml",
    ".vue",
    ".svelte",
}

CONFIG_DOC_EXTENSIONS = {
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".ini",
    ".cfg",
    ".md",
    ".puml",
}

SPECIAL_TEXT_NAMES = {"makefile", ".gitignore", ".env", ".python-version"}


def _should_skip_dir(name: str) -> bool:
    """Return True if directory should be skipped during traversal."""
    return name in SKIP_DIRS or name.endswith(".egg-info")


def _is_text_target(path: Path) -> bool:
    """Return True if path is a source, config, or doc file checked for encoding."""
    suffix = path.suffix.lower()
    if suffix in SOURCE_EXTENSIONS or suffix in CONFIG_DOC_EXTENSIONS:
        return True
    return path.name.lower() in SPECIAL_TEXT_NAMES


def _load_text_file(path: Path, rel_path: str) -> tuple[str | None, Violation | None]:
    """Read file bytes, validate UTF-8 without BOM, and return text plus any ENC001 error."""
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    payload = raw[3:] if has_bom else raw
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        return None, Violation(
            rule_id="ENC001",
            level="ERROR",
            path=rel_path,
            line=1,
            message=f"文件不是有效的 UTF-8 编码 ({exc.reason})",
            hint="将文件转换为无 BOM 的 UTF-8 编码",
        )
    if has_bom:
        return text, Violation(
            rule_id="ENC001",
            level="ERROR",
            path=rel_path,
            line=1,
            message="文件包含 UTF-8 BOM 头",
            hint="以无 BOM 的 UTF-8 格式重新保存文件",
        )
    return text, None


def build_scan_context(root: Path) -> ScanContext:
    """Walk repository root and build shared ScanContext."""
    all_files: list[Path] = []
    rel_paths: dict[Path, str] = {}
    py_files: list[Path] = []
    text_cache: dict[Path, str] = {}
    encoding_errors: list[Violation] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not _should_skip_dir(d))
        for filename in sorted(filenames):
            file_path = Path(dirpath) / filename
            rel = file_path.relative_to(root).as_posix()
            all_files.append(file_path)
            rel_paths[file_path] = rel
            if file_path.suffix.lower() == ".py":
                py_files.append(file_path)
            if _is_text_target(file_path):
                text, err = _load_text_file(file_path, rel)
                if text is not None:
                    text_cache[file_path] = text
                if err is not None:
                    encoding_errors.append(err)

    return ScanContext(
        root=root,
        all_files=all_files,
        rel_paths=rel_paths,
        py_files=py_files,
        text_cache=text_cache,
        encoding_errors=encoding_errors,
    )
