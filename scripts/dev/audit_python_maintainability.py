"""Report Python duplication, forwarding wrappers, and large-module import fan-in."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
import subprocess

from scripts.dev.python_maintainability import analyze_python_files, render_report


_REPO_ROOT = Path(__file__).resolve().parents[2]
_SKIPPED_PARTS = {"_vendor", "metadata", "reference", "tmp"}


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse repository and candidate-threshold options."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=_REPO_ROOT)
    parser.add_argument("--include-tests", action="store_true")
    parser.add_argument("--large-module-lines", type=int, default=180)
    parser.add_argument("--similarity-threshold", type=float, default=0.68)
    parser.add_argument("--similarity-limit", type=int, default=60)
    return parser.parse_args(argv)


def _tracked_python_paths(root: Path, *, include_tests: bool) -> list[Path]:
    """Return tracked first-party Python paths eligible for maintainability review."""

    output = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout
    paths: list[Path] = []
    for raw_path in output.split(b"\0"):
        if not raw_path:
            continue
        relative = Path(raw_path.decode())
        if any(part in _SKIPPED_PARTS for part in relative.parts):
            continue
        if not include_tests and relative.parts[0] == "tests":
            continue
        path = root / relative
        if path.is_file():
            paths.append(path)
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    """Analyze tracked Python and return nonzero only for unreadable or invalid source."""

    args = _parse_args(argv)
    if args.large_module_lines < 1:
        raise ValueError("--large-module-lines must be positive")
    if not 0 <= args.similarity_threshold <= 1:
        raise ValueError("--similarity-threshold must be between 0 and 1")
    if args.similarity_limit < 0:
        raise ValueError("--similarity-limit must be nonnegative")

    root = args.root.resolve()
    report = analyze_python_files(
        root,
        _tracked_python_paths(root, include_tests=args.include_tests),
        large_module_lines=args.large_module_lines,
        similarity_threshold=args.similarity_threshold,
    )
    print(render_report(report, similarity_limit=args.similarity_limit), end="")
    return 1 if report.parse_failures else 0


__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main())
