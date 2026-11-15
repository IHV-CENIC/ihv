#!/usr/bin/env python3
"""Report Kubernetes request-to-limit ratio policy violations.

This package command owns argument parsing and terminal output. Manifest discovery, resource
block interpretation, and quantity normalization belong to
``k8s.dev.k8s_resource_ratio``.

Examples:
    python3 -m k8s.dev.check_k8s_resource_ratio --manifest-dir map/k8s
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from k8s.dev.k8s_resource_ratio import find_ratio_violations as _find_ratio_violations

DEFAULT_MANIFEST_DIRS = (
    "coder",
    "dashboard",
    "k8s",
    "ingestion/sorter/k8s",
    "map/k8s",
    "mcp/k8s",
    "notebooks",
    "scripts",
    "splat/k8s",
    "splat/scripts",
    "storage/k8s",
    "yolo/k8s",
)
DEFAULT_ROOT = Path(__file__).resolve().parents[2]


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for repository and staged-manifest checks."""

    parser = argparse.ArgumentParser(
        description="Check Kubernetes resource request/limit ratio across YAML manifests"
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Repository root used to resolve manifest dirs (default: repo root)",
    )
    parser.add_argument(
        "--ratio-limit",
        type=float,
        default=1.2,
        help="Maximum allowed limit/request ratio (default: 1.2)",
    )
    parser.add_argument(
        "--manifest-dir",
        action="append",
        default=None,
        help="Repository-relative directory to scan (repeatable).",
    )
    parser.add_argument(
        "--manifest-path",
        action="append",
        default=None,
        help="Repository-relative YAML file to scan (repeatable).",
    )
    parser.add_argument(
        "--advisory",
        action="store_true",
        help="Report violations but exit successfully so existing debt can be reviewed.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line ratio checker and print any violations.

    Command-line arguments select an optional repository root, maximum ratio, and one or more
    manifest directories. Results are written to standard output so the script can be used both
    manually and from lightweight repository checks.

    Args:
        argv: Optional arguments without the command name. ``None`` reads process arguments.

    Returns:
        ``0`` when no violations are found, otherwise ``1`` after printing the
        offending manifest locations.
    """

    args = _build_parser().parse_args(argv)

    manifest_dirs = args.manifest_dir or (
        [] if args.manifest_path else list(DEFAULT_MANIFEST_DIRS)
    )
    violations = _find_ratio_violations(
        args.root,
        args.ratio_limit,
        manifest_dirs,
        args.manifest_path,
    )
    if not violations:
        print("OK: no resource ratio violations found")
        return 0

    for violation in violations:
        print(violation)
    print(f"-- total violations: {len(violations)}")
    if args.advisory:
        print("-- advisory only: existing violations require workload-specific sizing review")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
