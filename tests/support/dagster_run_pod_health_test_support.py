"""Run Dagster pod-health scripts with local kubectl responses and evidence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]


SCRIPT = REPO_ROOT / "ingestion/dagster/check_dagster_run_pods.sh"


def _write_kubectl_fake(fake_bin: Path) -> None:
    """Write a kubectl fake that returns supplied pod or event-list JSON."""
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"${KUBECTL_LOG}"\n'
        'if [[ "${1:-}" == "config" ]]; then\n'
        '    if [[ "${2:-}" == "current-context" ]]; then\n'
        '        [[ "${KUBECTL_HAS_CONTEXT:-1}" == "1" ]]\n'
        "        exit $?\n"
        "    fi\n"
        "    exit 0\n"
        "fi\n"
        'if [[ "${KUBECTL_FAIL_GET:-0}" == "1" ]]; then\n'
        "    printf '%s\\n' \\\n"
        "        'error: server has asked for the client to provide credentials' >&2\n"
        "    exit 1\n"
        "fi\n"
        'if [[ " $* " == *" get events "* ]]; then\n'
        '    cat "${KUBECTL_EVENTS_JSON}"\n'
        "else\n"
        '    cat "${KUBECTL_PODS_JSON}"\n'
        "fi\n",
    )


def run_health_script(
    tmp_path: Path,
    pod_payload: dict[str, object],
    *,
    event_payload: dict[str, object] | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the health-check script with a fake kubectl response."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_path = tmp_path / "pods.json"
    events_path = tmp_path / "events.json"
    payload_path.write_text(json.dumps(pod_payload), encoding="utf-8")
    events_path.write_text(json.dumps(event_payload or {"items": []}), encoding="utf-8")
    _write_kubectl_fake(fake_bin)

    application_stub = tmp_path / "application_stub.py"
    application_stub.write_text('print("Application fixture passed.")\n')
    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECTL_EVENTS_JSON": str(events_path),
            "KUBECTL_PODS_JSON": str(payload_path),
            "KUBECTL_HAS_CONTEXT": "1",
            "MAP_DAGSTER_RUN_POD_HEALTH_NOW_EPOCH": "1700000000",
            "MAP_DAGSTER_RUN_POD_KUBECTL_RETRY_DELAY_SECONDS": "0",
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "PYTHON": sys.executable,
            "MAP_DAGSTER_APPLICATION_HEALTH_ANALYZER": str(application_stub),
        }
    )
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
