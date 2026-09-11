"""Rank cross-name Python function similarity from the IHV maintainability parser."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import difflib
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dev.python_maintainability import FunctionRecord, _parse_module  # noqa: E402


SKIPPED_PARTS = {"_vendor", "metadata", "reference", "tests", "tmp"}
MIN_TOKENS = 35
LENGTH_RATIO = 0.72
SHINGLE_JACCARD = 0.56
SIMILARITY = 0.72


def tracked_python_paths(root: Path) -> list[Path]:
    """Return tracked production Python sources."""

    output = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout
    return [
        root / relative
        for raw in output.split(b"\0")
        if raw
        for relative in [Path(raw.decode())]
        if not any(part in SKIPPED_PARTS for part in relative.parts)
    ]


def shingles(tokens: tuple[str, ...]) -> frozenset[tuple[str, str, str]]:
    """Return semantic three-token shingles for a function body."""

    return frozenset(zip(tokens, tokens[1:], tokens[2:], strict=False))


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse candidate thresholds for one exploratory scan."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-tokens", type=int, default=MIN_TOKENS)
    parser.add_argument("--length-ratio", type=float, default=LENGTH_RATIO)
    parser.add_argument("--shingle-jaccard", type=float, default=SHINGLE_JACCARD)
    parser.add_argument("--similarity", type=float, default=SIMILARITY)
    parser.add_argument("--limit", type=int, default=120)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Print the strongest cross-name candidates in deterministic order."""

    args = _parse_args(argv)
    root = ROOT
    functions = [
        function
        for path in tracked_python_paths(root)
        for function in _parse_module(root, path).functions
        if function.statement_count >= 2 and len(function.body_tokens) >= args.min_tokens
    ]
    functions.sort(key=lambda item: (len(item.body_tokens), str(item.path), item.line))
    shingle_sets = {id(function): shingles(function.body_tokens) for function in functions}
    pairs: list[tuple[float, FunctionRecord, FunctionRecord]] = []
    for index, left in enumerate(functions):
        left_length = len(left.body_tokens)
        left_shingles = shingle_sets[id(left)]
        for right in functions[index + 1 :]:
            right_length = len(right.body_tokens)
            if left_length / right_length < args.length_ratio:
                break
            if left.name == right.name or left.body_key == right.body_key:
                continue
            right_shingles = shingle_sets[id(right)]
            union = left_shingles | right_shingles
            if not union:
                continue
            jaccard = len(left_shingles & right_shingles) / len(union)
            if jaccard < args.shingle_jaccard:
                continue
            matcher = difflib.SequenceMatcher(None, left.body_tokens, right.body_tokens)
            if matcher.quick_ratio() < args.similarity:
                continue
            score = matcher.ratio()
            if score >= args.similarity:
                pairs.append((score, left, right))
    pairs.sort(
        key=lambda item: (
            -item[0],
            str(item[1].path),
            item[1].line,
            str(item[2].path),
            item[2].line,
        )
    )
    print(f"cross_name_similarity_candidates={len(pairs)}")
    for score, left, right in pairs[: args.limit]:
        print(f"SIMILAR {score:.3f}")
        print(f"  {left.path}:{left.line}:{left.name}")
        print(f"  {right.path}:{right.line}:{right.name}")


if __name__ == "__main__":
    main()
