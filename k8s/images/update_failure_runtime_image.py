"""Update the shared failure runtime image without rewriting workload YAML."""

from __future__ import annotations

import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
IMAGE_REPOSITORY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime"
DIRECTORIES = (
    "k8s/monitoring",
    "map/k8s",
    "ingestion/deploy/dagster/k8s",
    "notebooks/k8s",
    "storage/k8s",
    "ingestion/deploy/sorter",
    "ingestion/deploy/sorter/k8s",
    "sensors/purpleair/k8s",
    "sensors/thingsboard/k8s",
    "splat/k8s/jobs",
    "vision/k8s",
)
IMAGE_REFERENCE_COUNT = 41
IMAGE_PATTERN = re.compile(
    rf"(?m)^(\s*image: ){re.escape(IMAGE_REPOSITORY)}@sha256:[0-9a-f]{{64}}(?=\s*$)"
)


def update_image(image: str, *, root: Path = ROOT, check: bool = False) -> int:
    """Validate all references before writing; return the number of changed files."""
    if not re.fullmatch(rf"{re.escape(IMAGE_REPOSITORY)}@sha256:[0-9a-f]{{64}}", image):
        raise ValueError("Use the failure runtime repository with a full sha256 digest.")
    updates: list[tuple[Path, str]] = []
    count = 0
    for directory in DIRECTORIES:
        for path in sorted((root / directory).glob("*.yaml")):
            source = path.read_text()
            if IMAGE_REPOSITORY not in source:
                continue
            updated, matches = IMAGE_PATTERN.subn(lambda match: match[1] + image, source)
            if matches != source.count(IMAGE_REPOSITORY):
                raise ValueError(f"Unexpected failure runtime image reference: {path}")
            count += matches
            if updated != source:
                updates.append((path, updated))
    if count != IMAGE_REFERENCE_COUNT:
        raise ValueError(
            f"Expected {IMAGE_REFERENCE_COUNT} failure runtime image references, "
            f"found {count}."
        )
    if not check:
        for path, updated in updates:
            path.write_text(updated)
    return len(updates)


def main() -> int:
    """Update workload files or check whether they already use a release digest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Published failure runtime image with sha256 digest")
    parser.add_argument("--check", action="store_true", help="Check without writing files")
    args = parser.parse_args()
    try:
        changed = update_image(args.image, check=args.check)
    except ValueError as exc:
        parser.error(str(exc))
    action = "need updates" if args.check else "updated"
    print(f"Validated {IMAGE_REFERENCE_COUNT} references; {changed} files {action}.")
    return int(args.check and changed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
