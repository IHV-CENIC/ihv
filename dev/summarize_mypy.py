"""Group the wider baseline by subsystem and error category."""

import argparse
from collections import Counter
from pathlib import Path
import re


def main(argv: list[str] | None = None) -> int:
    """Summarize a selected Mypy log by path prefix and diagnostic code."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--depth", type=int, default=2)
    args = parser.parse_args(argv)
    if args.depth < 1:
        parser.error("--depth must be positive")
    lines = args.log.read_text().splitlines()
    errors = [line for line in lines if ": error:" in line]
    print(
        "Subsystems:",
        Counter("/".join(line.split(":")[0].split("/")[: args.depth]) for line in errors),
    )
    print(
        "Categories:",
        Counter(
            match.group(1) if (match := re.search(r"\[([^]]+)\]$", line)) else "uncategorized"
            for line in errors
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
