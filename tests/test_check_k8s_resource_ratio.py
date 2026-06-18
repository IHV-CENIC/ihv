"""Tests for Kubernetes resource request/limit ratio checks."""

from __future__ import annotations

from pathlib import Path

from scripts.dev.check_k8s_resource_ratio import (
    DEFAULT_ROOT,
    find_ratio_violations,
    parse_cpu_to_millicores,
    parse_mem_to_mib,
)


def test_resource_quantity_normalizers_use_common_units() -> None:
    """Normalize CPU and memory quantities into comparable base units."""

    assert parse_cpu_to_millicores("500m") == 500
    assert parse_cpu_to_millicores("2") == 2000
    assert parse_mem_to_mib("512Mi") == 512
    assert parse_mem_to_mib("2Gi") == 2048


def test_default_root_points_to_repository_root() -> None:
    """Default manifest discovery starts at the repository root."""

    assert DEFAULT_ROOT == Path(__file__).resolve().parents[1]


def test_find_ratio_violations_reports_cpu_and_memory(tmp_path: Path) -> None:
    """Report both CPU and memory ratios from one Kubernetes resource block."""

    manifest_dir = tmp_path / "k8s"
    manifest_dir.mkdir()
    (manifest_dir / "pod.yaml").write_text(
        """
apiVersion: v1
kind: Pod
metadata:
  name: over-provisioned
spec:
  containers:
    - name: app
      resources:
        requests:
          cpu: "500m"
          memory: "512Mi"
        limits:
          cpu: "1"
          memory: "2Gi"
""".lstrip(),
        encoding="utf-8",
    )

    violations = find_ratio_violations(tmp_path, 1.2, ["k8s"])

    assert violations == [
        "k8s/pod.yaml:8: cpu 500m->1 ratio=2.00; memory 512Mi->2Gi ratio=4.00"
    ]
