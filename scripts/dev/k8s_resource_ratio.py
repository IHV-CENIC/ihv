"""Discover Kubernetes manifests and evaluate request-to-limit ratio policy.

This direct owner keeps filesystem discovery and resource-block interpretation separate from
the developer command that parses arguments and renders terminal output. It intentionally
uses lightweight text matching so repository checks do not require Kubernetes client or YAML
dependencies.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

_RESOURCE_RE = re.compile(r"\bresources:\s*$")
_CPU_RE = r'cpu:\s*"?([0-9.]+m?)"?'
_MEMORY_RE = r'memory:\s*"?([0-9.]+(?:Mi|Gi))"?'
_EXCLUDED_DIRS = {
    ".git",
    "qdrant_storage",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
}
_RESOURCE_BLOCK_LINE_LIMIT = 30


@dataclass(frozen=True)
class _MetricSpec:
    """Describe one Kubernetes resource metric and its unit normalizer.

    Attributes:
        name: Human-readable metric label used in violations.
        pattern: Regular expression fragment whose first group captures the quantity.
        normalizer: Converter from a Kubernetes quantity to a comparable numeric unit.
    """

    name: str
    pattern: str
    normalizer: Callable[[str], float]


def parse_cpu_to_millicores(value: str) -> float:
    """Convert a Kubernetes CPU quantity into millicores.

    Args:
        value: CPU quantity such as ``500m`` or ``2``.

    Returns:
        The normalized quantity in millicores.

    Raises:
        ValueError: If the numeric quantity cannot be parsed as a float.
    """

    return float(value[:-1]) if value.endswith("m") else float(value) * 1000


def parse_mem_to_mib(value: str) -> float:
    """Convert a Kubernetes memory quantity into mebibytes.

    Args:
        value: Memory quantity such as ``512Mi`` or ``2Gi``.

    Returns:
        The normalized quantity in MiB.

    Raises:
        ValueError: If the numeric quantity cannot be parsed as a float.
    """

    return float(value[:-2]) if value.endswith("Mi") else float(value[:-2]) * 1024


_METRIC_SPECS = (
    _MetricSpec("cpu", _CPU_RE, parse_cpu_to_millicores),
    _MetricSpec("memory", _MEMORY_RE, parse_mem_to_mib),
)


def _quantity_from_section(block: str, section_name: str, metric_re: str) -> str | None:
    """Return the first metric quantity from one resource subsection.

    Args:
        block: Text window beginning at a Kubernetes ``resources:`` line.
        section_name: Subsection to inspect, such as ``requests`` or ``limits``.
        metric_re: Regular expression fragment with the quantity in capture group one.

    Returns:
        The first matching quantity, or ``None`` when the metric is absent.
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
    metric: _MetricSpec,
    ratio_limit: float,
) -> str | None:
    """Return one formatted policy issue from a resource block.

    Missing quantities, non-positive requests, and ratios within the configured threshold are
    not violations.

    Args:
        block: Text window beginning at a Kubernetes ``resources:`` line.
        metric: Resource metric and unit-normalization policy.
        ratio_limit: Maximum allowed limit-to-request ratio.

    Returns:
        A formatted issue, or ``None`` when the metric satisfies policy.

    Raises:
        ValueError: If a matched quantity cannot be normalized.
    """

    request_value = _quantity_from_section(block, "requests", metric.pattern)
    limit_value = _quantity_from_section(block, "limits", metric.pattern)
    if request_value is None or limit_value is None:
        return None

    request_quantity = metric.normalizer(request_value)
    limit_quantity = metric.normalizer(limit_value)
    if request_quantity <= 0:
        return None

    ratio = limit_quantity / request_quantity
    if ratio <= ratio_limit:
        return None

    return f"{metric.name} {request_value}->{limit_value} ratio={ratio:.2f}"


def _is_manifest_file(file_path: Path) -> bool:
    """Return whether a path is a scannable repository YAML manifest."""

    return (
        file_path.is_file()
        and file_path.suffix in {".yaml", ".yml"}
        and not any(part in _EXCLUDED_DIRS for part in file_path.parts)
    )


def _manifest_files(
    root: Path,
    manifest_dirs: Iterable[str],
    manifest_paths: Iterable[str],
) -> list[Path]:
    """Resolve configured manifest directories and explicit files.

    Args:
        root: Resolved repository root.
        manifest_dirs: Repository-relative directories to search recursively.
        manifest_paths: Repository-relative files to include directly.

    Returns:
        Unique manifest paths in stable lexical order.
    """

    yaml_files: list[Path] = []
    for relative_dir in manifest_dirs:
        manifest_root = (root / relative_dir).resolve()
        if not manifest_root.is_dir():
            continue
        yaml_files.extend(
            file_path for file_path in manifest_root.rglob("*") if _is_manifest_file(file_path)
        )

    yaml_files.extend(
        file_path
        for relative_path in manifest_paths
        if _is_manifest_file(file_path := (root / relative_path).resolve())
    )
    return sorted(set(yaml_files))


def _resource_block_issues(block: str, ratio_limit: float) -> list[str]:
    """Return every CPU and memory issue in one resource block."""

    return [
        issue
        for metric in _METRIC_SPECS
        if (issue := _metric_ratio_issue(block, metric=metric, ratio_limit=ratio_limit))
    ]


def _file_ratio_violations(
    file_path: Path,
    *,
    root: Path,
    ratio_limit: float,
) -> list[str]:
    """Return formatted resource-ratio violations from one manifest.

    Args:
        file_path: YAML manifest to scan.
        root: Resolved repository root used to format the relative path.
        ratio_limit: Maximum allowed limit-to-request ratio.

    Returns:
        Stable ``path:line: issue`` records in source order.
    """

    violations: list[str] = []
    lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    for index, line in enumerate(lines):
        if not _RESOURCE_RE.search(line):
            continue

        block = "\n".join(lines[index : index + _RESOURCE_BLOCK_LINE_LIMIT])
        issues = _resource_block_issues(block, ratio_limit)
        if issues:
            relative_path = file_path.relative_to(root).as_posix()
            violations.append(f"{relative_path}:{index + 1}: {'; '.join(issues)}")
    return violations


def find_ratio_violations(
    root: Path,
    ratio_limit: float,
    manifest_dirs: Iterable[str],
    manifest_paths: Iterable[str] | None = None,
) -> list[str]:
    """Collect CPU and memory ratio violations from YAML manifests.

    Configured directories are searched recursively outside generated and dependency-heavy
    paths. Explicit files can be supplied for staged-manifest checks. The root and discovered
    paths are resolved before comparison so symlinked macOS temporary checkouts retain stable
    repository-relative output.

    Args:
        root: Repository root used to resolve manifest inputs.
        ratio_limit: Maximum allowed limit-to-request ratio.
        manifest_dirs: Relative directories to scan recursively.
        manifest_paths: Optional relative YAML files to scan directly.

    Returns:
        Sorted violation strings containing paths, line numbers, and offending ratios.
    """

    resolved_root = root.resolve()
    yaml_files = _manifest_files(
        resolved_root,
        manifest_dirs,
        manifest_paths or (),
    )
    return [
        violation
        for file_path in yaml_files
        for violation in _file_ratio_violations(
            file_path,
            root=resolved_root,
            ratio_limit=ratio_limit,
        )
    ]
