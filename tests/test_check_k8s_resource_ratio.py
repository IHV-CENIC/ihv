"""Tests for Kubernetes resource request/limit ratio checks."""

from __future__ import annotations

from pathlib import Path

import k8s.dev.check_k8s_resource_ratio as ratio_command
from k8s.dev.check_k8s_resource_ratio import (
    DEFAULT_MANIFEST_DIRS,
    DEFAULT_ROOT,
    main,
)
from k8s.dev.k8s_resource_ratio import (
    find_ratio_violations,
    parse_cpu_to_millicores,
    parse_mem_to_mib,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_resource_quantity_normalizers_use_common_units() -> None:
    """Normalize CPU and memory quantities into comparable base units."""

    assert parse_cpu_to_millicores("500m") == 500
    assert parse_cpu_to_millicores("2") == 2000
    assert parse_mem_to_mib("512Mi") == 512
    assert parse_mem_to_mib("2Gi") == 2048


def test_default_root_points_to_repository_root() -> None:
    """Default manifest discovery starts at the repository root."""

    assert DEFAULT_ROOT == Path(__file__).resolve().parents[1]


def test_default_manifest_dirs_cover_all_maintained_deployment_owners() -> None:
    """Keep the repo-wide advisory scoped to every maintained deployment owner."""

    assert set(DEFAULT_MANIFEST_DIRS) == {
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
    }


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


def test_find_ratio_violations_normalizes_a_symlinked_checkout_root(
    tmp_path: Path,
) -> None:
    """Use resolved paths when a staged checkout root passes through a symlink."""

    checkout_root = tmp_path / "checkout"
    manifest_dir = checkout_root / "map" / "k8s"
    manifest_dir.mkdir(parents=True)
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
        limits:
          cpu: "1"
""".lstrip(),
        encoding="utf-8",
    )
    symlinked_root = tmp_path / "staged-checkout"
    symlinked_root.symlink_to(checkout_root, target_is_directory=True)

    assert find_ratio_violations(
        symlinked_root,
        1.2,
        [],
        ["map/k8s/pod.yaml"],
    ) == ["map/k8s/pod.yaml:8: cpu 500m->1 ratio=2.00"]


def test_field_capture_manifests_satisfy_resource_ratio_policy() -> None:
    """Keep the newly added protected service compatible with the staged hook."""

    assert (
        find_ratio_violations(
            DEFAULT_ROOT,
            1.2,
            [],
            ["map/k8s/field-capture.yaml", "map/k8s/field-capture-stt.yaml"],
        )
        == []
    )


def test_manifest_path_scan_and_advisory_mode_support_staged_commit_checks(
    tmp_path: Path, capsys
) -> None:
    """Check an individual staged manifest and allow nonblocking backlog reports."""

    manifest = tmp_path / "pod.yaml"
    manifest.write_text(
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
        limits:
          cpu: "1"
""".lstrip(),
        encoding="utf-8",
    )

    assert find_ratio_violations(tmp_path, 1.2, [], ["pod.yaml"]) == [
        "pod.yaml:8: cpu 500m->1 ratio=2.00"
    ]

    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "--manifest-path",
                "pod.yaml",
                "--advisory",
            ]
        )
        == 0
    )

    assert "advisory only" in capsys.readouterr().out


def test_command_keeps_scanner_policy_on_its_direct_owner() -> None:
    """Prevent the package command from rebuilding an aggregate policy facade."""

    assert not hasattr(ratio_command, "find_ratio_violations")
    assert not hasattr(ratio_command, "parse_cpu_to_millicores")
    assert not hasattr(ratio_command, "parse_mem_to_mib")


def test_repo_entrypoints_use_the_package_command() -> None:
    """Keep Make and staged-manifest checks on the import-safe module entrypoint."""

    command = "-m k8s.dev.check_k8s_resource_ratio"
    for relative_path in ("Makefile", ".githooks/pre-commit"):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert command in source
        assert "k8s/dev/check_k8s_resource_ratio.py" not in source
