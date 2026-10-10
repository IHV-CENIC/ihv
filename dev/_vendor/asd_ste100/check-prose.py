#!/usr/bin/env python3
"""Reject new prose debt without forcing repairs to old prose."""

from __future__ import annotations

import argparse
import difflib
import importlib.util
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import subprocess
import sys


PROSE_SUFFIXES = {".md", ".mdx", ".rst", ".txt"}
LINTER_PATH = Path(__file__).with_name("ste-lint.py")


def load_linter():
    """Load the sibling linter despite its hyphenated file name."""
    spec = importlib.util.spec_from_file_location("ste_lint", LINTER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {LINTER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STE_LINT = load_linter()


@dataclass(frozen=True)
class Candidate:
    """One current prose file and its optional base path."""

    path: str
    base_path: str | None
    change: str


@dataclass(frozen=True)
class Result:
    """One prose score comparison."""

    path: str
    change: str
    mode: str
    score: float
    base_score: float | None
    threshold: float
    em_dashes: int
    passed: bool
    reason: str


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run Git in the current repository."""
    return subprocess.run(
        ["git", *args],
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def changed_candidates(base: str, *, infer_renames: bool = True) -> dict[str, Candidate]:
    """Return changed and untracked prose files, with rename origins."""
    candidates: dict[str, Candidate] = {}
    deleted: list[str] = []
    diff = git("diff", "--name-status", "-M", base, "--").stdout
    for line in diff.splitlines():
        fields = line.split("\t")
        status = fields[0]
        kind = status[0]
        if kind == "D":
            if len(fields) == 2:
                deleted.append(fields[1])
            continue
        if kind == "R" and len(fields) == 3:
            old_path, path = fields[1], fields[2]
            candidates[path] = Candidate(path, old_path, "renamed")
        elif len(fields) == 2:
            path = fields[1]
            base_path = None if kind == "A" else path
            change = "added" if kind == "A" else "modified"
            candidates[path] = Candidate(path, base_path, change)

    untracked = git("ls-files", "--others", "--exclude-standard", "-z").stdout
    for path in filter(None, untracked.split("\0")):
        candidates.setdefault(path, Candidate(path, None, "untracked"))

    if infer_renames:
        infer_unstaged_renames(candidates, deleted, base)
    return candidates


def infer_unstaged_renames(
    candidates: dict[str, Candidate], deleted: list[str], base: str
) -> None:
    """Match untracked files to deleted base files without changing the index."""
    comparisons: list[tuple[float, str, str]] = []
    for path, candidate in candidates.items():
        if (
            candidate.change != "untracked"
            or Path(path).suffix.lower() not in PROSE_SUFFIXES
        ):
            continue
        current_text = Path(path).read_text(encoding="utf-8")
        for old_path in deleted:
            if Path(path).suffix.lower() != Path(old_path).suffix.lower():
                continue
            old_text = base_text(base, old_path)
            if old_text is None:
                continue
            ratio = difflib.SequenceMatcher(None, old_text, current_text).ratio()
            if ratio >= 0.5:
                comparisons.append((ratio, path, old_path))

    used_current: set[str] = set()
    used_old: set[str] = set()
    for _ratio, path, old_path in sorted(comparisons, reverse=True):
        if path in used_current or old_path in used_old:
            continue
        candidates[path] = Candidate(path, old_path, "renamed")
        used_current.add(path)
        used_old.add(old_path)


def select_candidates(
    base: str, paths: list[str], renames: list[tuple[str, str]]
) -> list[Candidate]:
    """Select prose candidates from the diff or explicit paths."""
    changed = changed_candidates(base, infer_renames=not renames)
    for old_path, path in renames:
        changed[path] = Candidate(path, old_path, "renamed")
    if paths:
        selected = []
        for raw_path in paths:
            path = Path(raw_path).as_posix()
            selected.append(changed.get(path, Candidate(path, path, "selected")))
    else:
        selected = list(changed.values())
    return sorted(
        (
            candidate
            for candidate in selected
            if Path(candidate.path).suffix.lower() in PROSE_SUFFIXES
            and Path(candidate.path).is_file()
        ),
        key=lambda candidate: candidate.path,
    )


def base_text(base: str, path: str | None) -> str | None:
    """Read one file from the base revision."""
    if path is None:
        return None
    result = git("show", f"{base}:{path}", check=False)
    if result.returncode != 0:
        return None
    return result.stdout


def evaluate(
    candidate: Candidate,
    base: str,
    strict: bool,
    threshold: float,
    forbid_em_dash: bool,
) -> Result:
    """Compare one current score with its threshold and base score."""
    current = STE_LINT.lint(Path(candidate.path).read_text(encoding="utf-8"), strict)
    previous_text = base_text(base, candidate.base_path)
    previous = STE_LINT.lint(previous_text, strict) if previous_text is not None else None
    score = current["total_per100w"]
    previous_score = previous["total_per100w"] if previous is not None else None
    em_dashes = current["em_dash(slop-marker)"]
    score_passed = score <= threshold or (
        previous_score is not None and score <= previous_score
    )
    dash_passed = not forbid_em_dash or em_dashes == 0
    passed = score_passed and dash_passed

    if not dash_passed:
        reason = "em dash found"
    elif score <= threshold:
        reason = "within threshold"
    elif previous_score is not None and score <= previous_score:
        reason = "legacy score did not regress"
    elif previous_score is None:
        reason = "new prose exceeds threshold"
    else:
        reason = "prose score regressed"

    return Result(
        path=candidate.path,
        change=candidate.change,
        mode=current["mode"],
        score=score,
        base_score=previous_score,
        threshold=threshold,
        em_dashes=em_dashes,
        passed=passed,
        reason=reason,
    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Check changed prose against a score or its Git base."
    )
    parser.add_argument("paths", nargs="*", help="Optional prose files to check")
    parser.add_argument("--base", default="HEAD", help="Git revision for comparison")
    parser.add_argument(
        "--rename",
        action="append",
        default=[],
        type=parse_rename,
        metavar="OLD=NEW",
        help="Map a known rename and skip automatic unstaged rename inference",
    )
    parser.add_argument("--strict", action="store_true", help="Use strict prose rules")
    parser.add_argument(
        "--fail-over",
        type=float,
        default=2.5,
        help="Maximum score for new prose",
    )
    parser.add_argument(
        "--forbid-em-dash",
        action="store_true",
        help="Fail a current file that contains an em dash",
    )
    parser.add_argument("--json", action="store_true", help="Write JSON results")
    return parser.parse_args(argv)


def parse_rename(value: str) -> tuple[str, str]:
    """Parse one explicit old-to-new path mapping."""
    old_path, separator, path = value.partition("=")
    if not separator or not old_path or not path:
        raise argparse.ArgumentTypeError("rename must use OLD=NEW")
    return old_path, path


def main(argv: list[str] | None = None) -> int:
    """Run the prose regression check."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    results = [
        evaluate(
            candidate,
            args.base,
            args.strict,
            args.fail_over,
            args.forbid_em_dash,
        )
        for candidate in select_candidates(args.base, args.paths, args.rename)
    ]

    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2))
    elif not results:
        print("No changed prose files.")
    else:
        for result in results:
            base_score = "new" if result.base_score is None else f"{result.base_score:.2f}"
            state = "PASS" if result.passed else "FAIL"
            print(
                f"{state} {result.path}: {result.score:.2f} "
                f"(base {base_score}, {result.reason})"
            )

    return 1 if any(not result.passed for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
