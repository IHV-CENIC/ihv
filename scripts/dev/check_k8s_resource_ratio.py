#!/usr/bin/env python3
"""Check Kubernetes request-to-limit ratios across repo manifests.

The helper scans the configured manifest directories, skips generated and dependency-heavy
folders, and reports any CPU or memory limit-to-request ratio that exceeds a configurable
threshold.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

RESOURCE_RE = re.compile(r"\bresources:\s*$")
CPU_RE = r'cpu:\s*"?([0-9.]+m?)"?'
MEM_RE = r'memory:\s*"?([0-9.]+(?:Mi|Gi))"?'
REQ_RE = r"requests:\s*(?:\n\s+[^\n]*)*?\n\s*{metric}"
LIM_RE = r"limits:\s*(?:\n\s+[^\n]*)*?\n\s*{metric}"
EXCLUDED_DIRS = {".git", "qdrant_storage", "node_modules", ".venv", "venv", "__pycache__"}
DEFAULT_MANIFEST_DIRS = ("k8s", "splat/k8s")


def parse_cpu_to_millicores(value: str) -> float:
    """Convert a Kubernetes CPU quantity into millicores.

    Args:
        value: CPU quantity string such as ``500m`` or ``2``.

    Returns:
        The normalized quantity in millicores.
    """

    return float(value[:-1]) if value.endswith("m") else float(value) * 1000


def parse_mem_to_mib(value: str) -> float:
    """Convert a Kubernetes memory quantity into mebibytes.

    Args:
        value: Memory quantity string such as ``512Mi`` or ``2Gi``.

    Returns:
        The normalized quantity in MiB.
    """

    return float(value[:-2]) if value.endswith("Mi") else float(value[:-2]) * 1024


def find_ratio_violations(
    root: Path,
    ratio_limit: float,
    manifest_dirs: list[str],
) -> list[str]:
    """Collect CPU and memory ratio violations from YAML manifests.

    Args:
        root: Repository root used to resolve manifest directories.
        ratio_limit: Maximum allowed limit-to-request ratio.
        manifest_dirs: Relative directories to scan for YAML manifests.

    Returns:
        A sorted list of violation strings containing file paths, line numbers,
        and the offending CPU and/or memory ratios.
    """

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

    yaml_files.sort()

    for file_path in yaml_files:
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for index, line in enumerate(lines):
            if not RESOURCE_RE.search(line):
                continue

            block = "\n".join(lines[index : index + 30])
            req_cpu = re.search(REQ_RE.format(metric=CPU_RE), block)
            lim_cpu = re.search(LIM_RE.format(metric=CPU_RE), block)
            req_mem = re.search(REQ_RE.format(metric=MEM_RE), block)
            lim_mem = re.search(LIM_RE.format(metric=MEM_RE), block)

            issues: list[str] = []
            if req_cpu and lim_cpu:
                req = parse_cpu_to_millicores(req_cpu.group(1))
                lim = parse_cpu_to_millicores(lim_cpu.group(1))
                if req > 0 and (lim / req) > ratio_limit:
                    issues.append(
                        f"cpu {req_cpu.group(1)}->{lim_cpu.group(1)} ratio={lim / req:.2f}"
                    )

            if req_mem and lim_mem:
                req = parse_mem_to_mib(req_mem.group(1))
                lim = parse_mem_to_mib(lim_mem.group(1))
                if req > 0 and (lim / req) > ratio_limit:
                    issues.append(
                        f"memory {req_mem.group(1)}->{lim_mem.group(1)} ratio={lim / req:.2f}"
                    )

            if issues:
                rel_path = file_path.relative_to(root).as_posix()
                violations.append(f"{rel_path}:{index + 1}: {'; '.join(issues)}")

    return violations


def main() -> int:
    """Run the command-line ratio checker and print any violations.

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
        default=Path(__file__).resolve().parents[1],
        help="Repository root to scan (default: parent of tmp/)",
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
        help="Relative directory to scan (repeatable). Defaults to k8s and splat/k8s",
    )
    args = parser.parse_args()

    manifest_dirs = args.manifest_dir or list(DEFAULT_MANIFEST_DIRS)
    violations = find_ratio_violations(args.root, args.ratio_limit, manifest_dirs)
    if not violations:
        print("OK: no resource ratio violations found")
        return 0

    for violation in violations:
        print(violation)
    print(f"-- total violations: {len(violations)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
