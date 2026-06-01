"""Regression tests for shared splat Kubernetes shell helpers."""

from __future__ import annotations

import os
from pathlib import Path

from shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SH = REPO_ROOT / "splat" / "scripts" / "common.sh"


def test_apply_file_configmap_creates_and_applies_yaml(tmp_path: Path) -> None:
    """Create the ConfigMap manifest once and apply it through kubectl stdin."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_log = tmp_path / "payload.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n"
        "if [[ \"$3\" == \"create\" ]]; then\n"
        "  printf 'kind: ConfigMap\\nmetadata:\\n  name: test\\n'\n"
        "else\n"
        "  cat >\"$PAYLOAD_LOG\"\n"
        "fi\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
            "PAYLOAD_LOG": str(payload_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{COMMON_SH}'\n"
        "apply_file_configmap demo-ns demo-cm --from-file=context.tgz=/tmp/archive.tgz\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert sorted(kubectl_log.read_text(encoding="utf-8").splitlines()) == sorted([
        "-n demo-ns create configmap demo-cm "
        "--from-file=context.tgz=/tmp/archive.tgz --dry-run=client -o yaml",
        "-n demo-ns apply -f -",
    ])
    assert "kind: ConfigMap" in payload_log.read_text(encoding="utf-8")


def test_delete_k8s_job_if_present_uses_ignore_not_found(tmp_path: Path) -> None:
    """Delete rerun Jobs idempotently with the shared ignore-not-found wrapper."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{COMMON_SH}'\n"
        "delete_k8s_job_if_present demo-ns rerun-job\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n demo-ns delete job rerun-job --ignore-not-found",
    ]


def test_apply_rendered_k8s_manifest_renders_template_before_apply(tmp_path: Path) -> None:
    """Render a template to a temp manifest, apply it once, and clean up afterward."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_log = tmp_path / "payload.log"
    template_path = tmp_path / "example.yaml"
    template_path.write_text(
        "kind: ConfigMap\nmetadata:\n  name: __NAME__\n",
        encoding="utf-8",
    )

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n"
        "cat \"$5\" >\"$PAYLOAD_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBECTL_LOG": str(kubectl_log),
            "PAYLOAD_LOG": str(payload_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{COMMON_SH}'\n"
        f"apply_rendered_k8s_manifest '{template_path}' demo-ns NAME rendered-cm\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    lines = kubectl_log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("-n demo-ns apply -f ")
    assert lines[0].endswith("/example.yaml")

    payload = payload_log.read_text(encoding="utf-8")
    assert "name: rendered-cm" in payload
    assert "__NAME__" not in payload
