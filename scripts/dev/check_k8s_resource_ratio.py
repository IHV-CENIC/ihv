#!/usr/bin/env python3
"""Check Kubernetes request-to-limit ratios across repository manifests.

The helper scans configured manifest directories, skips generated and dependency-heavy
folders, and reports any CPU or memory limit-to-request ratio that exceeds a configurable
threshold. It intentionally uses lightweight resource-block matching so operators can run it
against raw YAML manifests without requiring Kubernetes client libraries.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from pathlib import Path

RESOURCE_RE = re.compile(r"\bresources:\s*$")
CPU_RE = r'cpu:\s*"?([0-9.]+m?)"?'
MEM_RE = r'memory:\s*"?([0-9.]+(?:Mi|Gi))"?'
EXCLUDED_DIRS = {".git", "qdrant_storage", "node_modules", ".venv", "venv", "__pycache__"}
DEFAULT_MANIFEST_DIRS = (
    "dashboard",
    "k8s",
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


def parse_cpu_to_millicores(value: str) -> float:
    """Convert a Kubernetes CPU quantity into millicores.

    Args:
        value: CPU quantity string such as ``500m`` or ``2``. The manifest scanner passes
            values matched by ``CPU_RE``.

    Returns:
        The normalized quantity in millicores.

    Raises:
        ValueError: If the numeric quantity cannot be parsed as a float.
    """

    return float(value[:-1]) if value.endswith("m") else float(value) * 1000


def parse_mem_to_mib(value: str) -> float:
    """Convert a Kubernetes memory quantity into mebibytes.

    Args:
        value: Memory quantity string such as ``512Mi`` or ``2Gi``. The manifest scanner passes
            values matched by ``MEM_RE``.

    Returns:
        The normalized quantity in MiB.

    Raises:
        ValueError: If the numeric quantity cannot be parsed as a float.
    """

    return float(value[:-2]) if value.endswith("Mi") else float(value[:-2]) * 1024


def _quantity_from_section(block: str, section_name: str, metric_re: str) -> str | None:
    """Return a metric quantity from one Kubernetes resource subsection.

    Args:
        block: Text window starting at a Kubernetes ``resources:`` line.
        section_name: Resource subsection to inspect, such as ``requests`` or ``limits``.
        metric_re: Regular expression fragment with the quantity in capture group one.

    Returns:
        The first matching metric quantity from the subsection, or ``None`` when the metric is
        absent.
    """

    metric_pattern = re.compile(metric_re)
    in_section = False
    for line in block.splitlines():
        stripped = line.strip()
        if stripped == f"{section_name}:":
            in_section = True
            continue
        if stripped in {"requests:", "limits:"}:
            in_section = False
            continue
        if not in_section:
            continue
        match = metric_pattern.search(stripped)
        if match:
            return match.group(1)
    return None


def _metric_ratio_issue(
    block: str,
    *,
    metric_name: str,
    metric_re: str,
    normalizer: Callable[[str], float],
    ratio_limit: float,
) -> str | None:
    """Return one formatted request/limit issue for a metric in a resource block.

    Missing request or limit values, non-positive requests, and ratios within the configured
    threshold are not violations and return ``None``. The returned issue text is intentionally
    path-agnostic so the caller can attach the manifest path and resource-block line number.

    Args:
        block: Text window starting at a Kubernetes ``resources:`` line.
        metric_name: Human-readable metric label for the violation message.
        metric_re: Regular expression fragment with the quantity in capture group one.
        normalizer: Callable that converts the captured request and limit values into common
            units before ratio comparison.
        ratio_limit: Maximum allowed limit-to-request ratio.

    Returns:
        A formatted issue such as ``cpu 500m->1 ratio=2.00``, or ``None`` when the metric is
        absent or within the allowed ratio.

    Raises:
        ValueError: If ``normalizer`` cannot parse a matched request or limit quantity.
    """

    request_value = _quantity_from_section(block, "requests", metric_re)
    limit_value = _quantity_from_section(block, "limits", metric_re)
    if request_value is None or limit_value is None:
        return None

    request_quantity = normalizer(request_value)
    limit_quantity = normalizer(limit_value)
    if request_quantity <= 0:
        return None

    ratio = limit_quantity / request_quantity
    if ratio <= ratio_limit:
        return None

    return f"{metric_name} {request_value}->{limit_value} ratio={ratio:.2f}"


def find_ratio_violations(
    root: Path,
    ratio_limit: float,
    manifest_dirs: list[str],
    manifest_paths: list[str] | None = None,
) -> list[str]:
    """Collect CPU and memory ratio violations from YAML manifests.

    Each configured manifest directory is searched recursively for ``.yaml`` and ``.yml`` files
    outside generated or dependency-heavy directories. The checker reports the line containing
    the matching ``resources:`` block, which keeps output stable even when both CPU and memory
    exceed the threshold in the same block.

    Args:
        root: Repository root used to resolve manifest directories.
        ratio_limit: Maximum allowed limit-to-request ratio.
        manifest_dirs: Relative directories to scan for YAML manifests.
        manifest_paths: Optional repository-relative YAML files to scan in addition to the
            directories. This keeps commit-time checks focused on staged manifests.

    Returns:
        A sorted list of violation strings containing file paths, line numbers,
        and the offending CPU and/or memory ratios.
    """

    # Manifest paths are resolved below.  Normalize the caller-supplied root as
    # well so a macOS temporary checkout under /var (which resolves through
    # /private/var) remains a common ancestor of those manifest paths.
    root = root.resolve()
    violations: list[str] = []
    yaml_files: list[Path] = []
    for relative_dir in manifest_dirs:
        manifest_root = (root / relative_dir).resolve()
        if not manifest_root.exists() or not manifest_root.is_dir():
            continue
        for file_path in manifest_root.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix not in {".yaml", ".yml"}:
                continue
            if any(part in EXCLUDED_DIRS for part in file_path.parts):
                continue
            yaml_files.append(file_path)

    for relative_path in manifest_paths or []:
        file_path = (root / relative_path).resolve()
        if not file_path.is_file() or file_path.suffix not in {".yaml", ".yml"}:
            continue
        if any(part in EXCLUDED_DIRS for part in file_path.parts):
            continue
        yaml_files.append(file_path)

    yaml_files = sorted(set(yaml_files))

    for file_path in yaml_files:
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for index, line in enumerate(lines):
            if not RESOURCE_RE.search(line):
                continue

            block = "\n".join(lines[index : index + 30])
            issues = [
                issue
                for issue in (
                    _metric_ratio_issue(
                        block,
                        metric_name="cpu",
                        metric_re=CPU_RE,
                        normalizer=parse_cpu_to_millicores,
                        ratio_limit=ratio_limit,
                    ),
                    _metric_ratio_issue(
                        block,
                        metric_name="memory",
                        metric_re=MEM_RE,
                        normalizer=parse_mem_to_mib,
                        ratio_limit=ratio_limit,
                    ),
                )
                if issue
            ]

            if issues:
                rel_path = file_path.relative_to(root).as_posix()
                violations.append(f"{rel_path}:{index + 1}: {'; '.join(issues)}")

    return violations


def main() -> int:
    """Run the command-line ratio checker and print any violations.

    Command-line arguments select an optional repository root, maximum ratio, and one or more
    manifest directories. Results are written to standard output so the script can be used both
    manually and from lightweight repository checks.

    Returns:
        ``0`` when no violations are found, otherwise ``1`` after printing the
        offending manifest locations.
    """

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
    args = parser.parse_args()

    manifest_dirs = args.manifest_dir or (
        [] if args.manifest_path else list(DEFAULT_MANIFEST_DIRS)
    )
    violations = find_ratio_violations(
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
