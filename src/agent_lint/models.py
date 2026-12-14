from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Violation:
    rule_id: str
    level: str
    path: str
    line: int
    message: str
    hint: str

    def format_line(self) -> str:
        return f"[{self.level}] {self.rule_id} {self.path}:{self.line} {self.message} | 建议: {self.hint}"

    def to_dict(self) -> dict[str, str | int]:
        return asdict(self)


@dataclass(frozen=True)
class ScanContext:
    root: Path
    all_files: list[Path]
    rel_paths: dict[Path, str]
    py_files: list[Path]
    text_cache: dict[Path, str]
    encoding_errors: list[Violation]
