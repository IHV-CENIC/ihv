"""Read the settings of the analysis commands from ``dev/analysis/analysis.toml``.

``load_config`` returns one ``AnalysisConfig``. The path and name patterns of the settings
match with ``matches``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
import tomllib
from typing import Any

from dev.tools.python_maintainability import CrossNameThresholds

DEFAULT_CONFIG = Path(__file__).with_name("analysis.toml")
# The languages that the index can read.
LANGUAGES = ("python", "typescript", "shell")


@dataclass(frozen=True)
class DuplicateSettings:
    """The settings of the duplicate report.

    Attributes:
        include_tests: Compare the functions of the test files too.
        similarity: The lowest ratio of a pair of functions with one name.
        length_ratio: The lowest length ratio of a pair of functions with one name.
        cross_name: The limits of a pair of functions with other names.
    """

    include_tests: bool
    similarity: float
    length_ratio: float
    cross_name: CrossNameThresholds


@dataclass(frozen=True)
class AnalysisConfig:
    """The settings of the analysis commands of ``dev/analysis/``.

    Path patterns match repository-relative paths, as ``matches`` describes.

    Attributes:
        output_dir: Folder for the generated files, relative to the repository root.
        test_dirs: A file is a test file when a folder of its path has one of these names,
            or when one of its folders is one of these repository-relative paths.
        test_files: A file is a test file when its name matches one of these patterns.
            A test runner collects these files, so they are the entrypoints of the test suite.
        languages: The languages that the index reads, from ``LANGUAGES``. The default is
            Python only.
        typescript_projects: Folders with a ``tsconfig.json`` whose TypeScript files the
            index reads.
        typescript_entrypoints: TypeScript files that a host loads by itself, such as the
            module that ``index.html`` loads.
        text_files: Tracked files other than Python whose names refer to code.
        text_exclude: Text files to leave out, such as documents and records.
        mention_exclude: Files that the name mention counts leave out.
        max_text_bytes: Larger text files are left out.
        registration_decorators: Decorators that register a function with a framework,
            which then calls it by itself.
        test_functions: Names of the test functions and test methods that pytest collects.
        test_classes: Names of the test classes that pytest collects.
        test_case_bases: Bases that make a class a test class, such as ``TestCase``,
            matched on the last part of the base name.
        hook_functions: Names of module functions that a framework calls by name, such as
            the ``pytest_*`` hooks of a plugin.
        hook_methods: Names of methods that a framework calls by name, such as
            ``setup_method``.
        inert_bases: Base classes that call none of the methods of a subclass, matched on
            the last part of the base name.
        entry_modules: Modules that run for reasons that the scan cannot see.
        entry_symbols: Symbol IDs that run for reasons that the scan cannot see.
        dependents: Other repositories that import our code, relative to the repository
            root. The imports of their tracked Python files start code.
        decisions_path: The tracked decisions log, relative to the repository root.
        batch_size: The most orphans in one review batch.
        source_lines: The most source lines that a review batch shows for one orphan.
        duplicates: The settings of the duplicate report.
    """

    output_dir: Path
    test_dirs: tuple[str, ...]
    test_files: tuple[str, ...]
    languages: tuple[str, ...]
    typescript_projects: tuple[str, ...]
    typescript_entrypoints: tuple[str, ...]
    text_files: tuple[str, ...]
    text_exclude: tuple[str, ...]
    mention_exclude: tuple[str, ...]
    max_text_bytes: int
    registration_decorators: tuple[str, ...]
    test_functions: tuple[str, ...]
    test_classes: tuple[str, ...]
    test_case_bases: tuple[str, ...]
    hook_functions: tuple[str, ...]
    hook_methods: tuple[str, ...]
    inert_bases: tuple[str, ...]
    entry_modules: tuple[str, ...]
    entry_symbols: tuple[str, ...]
    dependents: tuple[str, ...]
    decisions_path: Path
    batch_size: int
    source_lines: int
    duplicates: DuplicateSettings

    def is_test(self, path: str) -> bool:
        """Return whether a repository-relative path belongs to the test suite."""

        folders = PurePosixPath(path).parents
        return any(
            folder.name in self.test_dirs or str(folder) in self.test_dirs
            for folder in folders
        ) or self.is_test_entry(path)

    def is_test_entry(self, path: str) -> bool:
        """Return whether a test runner collects a repository-relative path."""

        return matches(PurePosixPath(path).name, self.test_files)


def matches(value: str, patterns: Iterable[str]) -> bool:
    """Return whether a path or a name matches one of the settings patterns.

    The patterns use ``fnmatch`` syntax with case, on every platform. ``*`` also
    matches ``/``, so ``*.yaml`` matches a YAML file in any folder.
    """

    return any(fnmatchcase(value, pattern) for pattern in patterns)


def load_config(path: Path = DEFAULT_CONFIG) -> AnalysisConfig:
    """Read the analysis settings from a TOML file.

    Args:
        path: The settings file. The default is ``dev/analysis/analysis.toml``.

    Returns:
        The settings.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid TOML, a table or a setting is missing, or
            ``languages`` names a language outside ``LANGUAGES``. The message names the
            missing table or setting, or the unknown language.
    """

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    try:
        return _settings(data)
    except KeyError as error:
        raise ValueError(f"{path} has no table or setting {error.args[0]!r}") from error


def _settings(data: dict[str, Any]) -> AnalysisConfig:
    """Return the settings of the parsed TOML tables of ``analysis.toml``."""

    files = data["files"]
    languages = tuple(files.get("languages", ["python"]))
    unknown = sorted(set(languages) - set(LANGUAGES))
    if unknown:
        raise ValueError(f"unknown languages: {', '.join(unknown)}")
    typescript: dict[str, list[str]] = {"projects": [], "entrypoints": []}
    if "typescript" in languages:
        typescript = data["typescript"]
    entrypoints = data["entrypoints"]
    review = data["review"]
    duplicates = data["duplicates"]
    same_name = duplicates["same_name"]
    cross_name = duplicates["cross_name"]
    return AnalysisConfig(
        output_dir=Path(data["output"]["dir"]),
        test_dirs=tuple(files["test_dirs"]),
        test_files=tuple(files["test_files"]),
        languages=languages,
        typescript_projects=tuple(typescript["projects"]),
        typescript_entrypoints=tuple(typescript["entrypoints"]),
        text_files=tuple(files["text_files"]),
        text_exclude=tuple(files["text_exclude"]),
        mention_exclude=tuple(files["mention_exclude"]),
        max_text_bytes=int(files["max_text_bytes"]),
        registration_decorators=tuple(entrypoints["registration_decorators"]),
        test_functions=tuple(entrypoints["test_functions"]),
        test_classes=tuple(entrypoints["test_classes"]),
        test_case_bases=tuple(entrypoints["test_case_bases"]),
        hook_functions=tuple(entrypoints["hook_functions"]),
        hook_methods=tuple(entrypoints["hook_methods"]),
        inert_bases=tuple(entrypoints["inert_bases"]),
        entry_modules=tuple(entrypoints["modules"]),
        entry_symbols=tuple(entrypoints["symbols"]),
        dependents=tuple(entrypoints["dependents"]),
        decisions_path=Path(review["decisions"]),
        batch_size=int(review["batch_size"]),
        source_lines=int(review["source_lines"]),
        duplicates=DuplicateSettings(
            include_tests=bool(duplicates["include_tests"]),
            similarity=float(same_name["similarity"]),
            length_ratio=float(same_name["length_ratio"]),
            cross_name=CrossNameThresholds(
                min_tokens=int(cross_name["min_tokens"]),
                length_ratio=float(cross_name["length_ratio"]),
                shingle_jaccard=float(cross_name["shingle_jaccard"]),
                similarity=float(cross_name["similarity"]),
            ),
        ),
    )
