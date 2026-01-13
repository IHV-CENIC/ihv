from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class CodeSymbol:
    """Represents a code symbol (function, class, method) extracted from source."""

    source_path: str
    language: str
    module: str  # Dotted module path, e.g., "ihv.indexer"
    symbol_name: str
    symbol_type: str  # "function", "class", "method"
    line_start: int  # 1-based
    line_end: int  # 1-based
    text: str  # The full source code of the symbol


@dataclass(frozen=True)
class CodeDocumentMeta:
    """Metadata about a code file."""

    source_path: str
    language: str
    module: str
    repo_path: str  # Relative path from repo root


def extract_python_symbols(
    file_path: str | Path, *, repo_root: str | Path
) -> list[CodeSymbol]:
    """Extract functions and classes from a Python file."""
    path = Path(file_path)
    repo_path = Path(repo_root)

    try:
        with path.open("r", encoding="utf-8") as f:
            source_code = f.read()
    except Exception:
        return []

    # Compute module path
    relative_path = path.relative_to(repo_path)
    module_parts = list(relative_path.parts[:-1])  # Remove filename
    if relative_path.stem != "__init__":
        module_parts.append(relative_path.stem)
    module = ".".join(module_parts) if module_parts else ""

    try:
        tree = ast.parse(source_code, filename=str(path))
    except SyntaxError:
        return []

    symbols: list[CodeSymbol] = []
    source_lines = source_code.splitlines()

    def _get_source_segment(node: ast.AST) -> str:
        """Extract source text for a node."""
        lineno = getattr(node, "lineno", None)
        end_lineno = getattr(node, "end_lineno", None)
        if lineno is None or end_lineno is None:
            return ""
        start = lineno - 1
        end = end_lineno
        if start >= len(source_lines):
            return ""
        return "\n".join(source_lines[start:end])

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            # Determine if it's a method (inside a class) or standalone function
            symbol_type = "function"
            for parent in ast.walk(tree):
                if isinstance(parent, ast.ClassDef):
                    if node in parent.body:
                        symbol_type = "method"
                        break

            symbols.append(
                CodeSymbol(
                    source_path=str(path.as_posix()),
                    language="python",
                    module=module,
                    symbol_name=node.name,
                    symbol_type=symbol_type,
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    text=_get_source_segment(node),
                )
            )
        elif isinstance(node, ast.ClassDef):
            symbols.append(
                CodeSymbol(
                    source_path=str(path.as_posix()),
                    language="python",
                    module=module,
                    symbol_name=node.name,
                    symbol_type="class",
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    text=_get_source_segment(node),
                )
            )

    return symbols


def extract_code_metadata(file_path: str | Path, *, repo_root: str | Path) -> CodeDocumentMeta:
    """Extract metadata from a code file."""
    path = Path(file_path)
    repo_path = Path(repo_root)

    # Determine language from extension
    ext = path.suffix.lower()
    language = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".java": "java",
        ".go": "go",
        ".rs": "rust",
        ".cpp": "cpp",
        ".c": "c",
        ".h": "c",
        ".hpp": "cpp",
    }.get(ext, "unknown")

    # Compute module path
    relative_path = path.relative_to(repo_path)
    module_parts = list(relative_path.parts[:-1])
    if relative_path.stem != "__init__":
        module_parts.append(relative_path.stem)
    module = ".".join(module_parts) if module_parts else ""

    return CodeDocumentMeta(
        source_path=str(path.as_posix()),
        language=language,
        module=module,
        repo_path=str(relative_path.as_posix()),
    )


def iter_code_files(
    root: str | Path, *, extensions: list[str] | None = None
) -> Iterable[Path]:
    """
    Iterate over code files in a directory.

    Args:
        root: Root directory to search
        extensions: File extensions to include (e.g., [".py", ".js"]).
                    Defaults to common code extensions.
    """
    if extensions is None:
        extensions = [".py", ".js", ".ts", ".java", ".go", ".rs", ".cpp", ".c", ".h"]

    root_path = Path(root)
    for ext in extensions:
        for path in root_path.rglob(f"*{ext}"):
            # Skip common ignore patterns
            if any(
                part.startswith(".")
                or part
                in {
                    "__pycache__",
                    "node_modules",
                    "build",
                    "dist",
                    "target",
                    "venv",
                    ".venv",
                    "__MACOSX",
                }
                for part in path.parts
            ):
                continue
            if path.name.startswith("._"):
                continue
            yield path
