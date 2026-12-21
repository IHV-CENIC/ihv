"""Protect the CVAT deploy, check, image-build, and CLI operator scripts."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_server_nginx_liveness_does_not_call_the_application(tmp_path: Path) -> None:
    """Keep nginx live during application failures and keep readiness end to end."""
    script = (REPO_ROOT / "vision" / "cvat" / "scripts" / "deploy_cvat.sh").read_text()
    patch_header = (
        'python3 - "${CHART_WORKDIR}/cvat/templates/cvat_backend/server/deployment.yml"'
        " <<'PY'\n"
    )
    patch = script.split(patch_header, 1)[1].split("\nPY\n", 1)[0]
    template = tmp_path / "deployment.yml"
    template.write_text(
        """containers:
        - name: cvat-nginx
          imagePullPolicy: IfNotPresent
          {{- if $localValues.readinessProbe.enabled }}
          readinessProbe:
            httpGet:
              path: /api/server/about
              port: 8080
          {{- end }}
          {{- if $localValues.livenessProbe.enabled }}
          livenessProbe:
            httpGet:
              path: /api/server/about
              port: 8080
          {{- end }}
        - name: other
          livenessProbe:
            httpGet:
              path: /health
              port: 8080
"""
    )
    subprocess.run(
        [sys.executable, "-", str(template)], input=patch, text=True, check=True, timeout=5
    )
    rendered = "\n".join(
        line
        for line in template.read_text().splitlines()
        if not line.lstrip().startswith("{{")
    )
    nginx, other = yaml.safe_load(rendered)["containers"]
    assert nginx["readinessProbe"] == {"httpGet": {"path": "/api/server/about", "port": 8080}}
    assert nginx["livenessProbe"] == {"tcpSocket": {"port": 8080}}
    assert other["livenessProbe"] == {"httpGet": {"path": "/health", "port": 8080}}


def test_cvat_check_uses_a_single_pod_for_optional_sam3_smoke_checks() -> None:
    """Avoid execing into the short-lived smoke Pod before it has started."""
    script = (REPO_ROOT / "vision" / "cvat" / "scripts" / "check_cvat.sh").read_text()

    assert 'SAM3_SHIM_REQUIRED="${SAM3_SHIM_REQUIRED:-0}"' in script
    assert "expected parked cvat-sam3-shim to have zero replicas" in script
    assert 'smoke_checks+="' in script
    assert '--command -- sh -ceu "${smoke_checks}"' in script
    assert 'exec "${SMOKE_POD}"' not in script


def test_cvat_image_build_waits_until_the_build_job_deadline() -> None:
    """Report a slow but healthy build as a success, not as a timeout.

    On December 7 the SAM3 image was still publishing when a 60-minute wait ended. The wait
    script returns early when the Job fails, so a long wait delays only a hung Job.
    """
    script = (REPO_ROOT / "vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh").read_text()
    defaults = (REPO_ROOT / "k8s/images/k8s_image_build_resources.sh").read_text()

    assert ': "${IMAGE_BUILD_DEADLINE_SECONDS:=14400}"' in defaults
    assert 'WAIT_TIMEOUT="${WAIT_TIMEOUT:-${IMAGE_BUILD_DEADLINE_SECONDS:-14400}s}"' in script


def test_cvat_operator_cli_reads_its_token_only_from_the_namespace_secret() -> None:
    """Keep the reproducible CLI authenticated without committing credentials."""
    script = (REPO_ROOT / "vision" / "cvat" / "scripts" / "cvat_cli.sh").read_text()
    configure_script = (
        REPO_ROOT / "vision" / "cvat" / "scripts" / "configure_cvat_cli.sh"
    ).read_text()
    readme = (REPO_ROOT / "vision" / "cvat" / "README.md").read_text()

    assert 'SECRET_NAME="${CVAT_CLI_SECRET:-cvat-cli-access}"' in script
    assert (
        'CVAT_ACCESS_TOKEN="$(k8s_secret_value "${NAMESPACE}" "${SECRET_NAME}" access-token)"'
        in script
    )
    assert 'server-host "${SERVER_HOST}"' in script
    assert 'organization_args=(--organization "${ORGANIZATION}")' in script
    assert "# Purpose: Run a CVAT CLI command" in script
    assert "CVAT_CLI_TOKEN_NAME" in configure_script
    assert "tail -n 1" in configure_script
    assert "^[A-Za-z0-9]{8}\\.[A-Za-z0-9]{32}$" in configure_script
    assert "# Side effects: Revokes the previous dedicated access token" in configure_script
    assert "vision/cvat/scripts/cvat_cli.sh task ls" in readme
    assert "## CVAT Operator CLI" in readme
    assert "CVAT imports the image data asynchronously" in readme
