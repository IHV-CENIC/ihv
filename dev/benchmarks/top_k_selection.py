"""Compare full sorting and bounded heap selection over reproducible audit records."""

import argparse
import heapq
import random
import timeit


def main(argv: list[str] | None = None) -> int:
    """Check equal results and report the best timing for each selection method."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=100000)
    parser.add_argument("--sample", type=int, default=20)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    if min(args.records, args.sample, args.repeat) < 1 or args.sample > args.records:
        parser.error("Counts must be positive and sample must not exceed records")
    randomizer = random.Random(args.seed)
    records = [
        {"age_seconds": randomizer.randrange(10000), "relative_path": f"path-{index:06}"}
        for index in range(args.records)
    ]

    def key(item):
        """Order oldest records first, breaking ties by relative path."""
        return -float(item["age_seconds"]), item["relative_path"]

    def full_sort():
        """Sort the entire inventory before taking its first records."""
        return sorted(records, key=key)[: args.sample]

    def bounded_heap():
        """Select only the requested records with a bounded heap."""
        return heapq.nsmallest(args.sample, records, key=key)

    assert full_sort() == bounded_heap()
    for function in (full_sort, bounded_heap):
        seconds = min(timeit.repeat(function, number=1, repeat=args.repeat))
        print(
            f"{function.__name__}: {seconds:.4f}s "
            f"({args.records} records, sample {args.sample})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
