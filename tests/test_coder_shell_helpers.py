"""Regression tests for direct Coder runtime and deployment-readiness owners."""

from __future__ import annotations

import os
from pathlib import Path
import stat

from shell_script_test_support import read_lines, run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
CODER_SCRIPTS = REPO_ROOT / "coder" / "scripts"
CODER_RUNTIME = CODER_SCRIPTS / "coder_runtime.sh"
CODER_READINESS = CODER_SCRIPTS / "coder_deploy_readiness.sh"
CODER_DEPLOY = CODER_SCRIPTS / "deploy.sh"
CODER_STOP = CODER_SCRIPTS / "stop.sh"
CODER_VERIFY = CODER_SCRIPTS / "verify.sh"


def test_coder_entrypoints_compose_disjoint_direct_owners() -> None:
    """Keep environment mechanics and readiness policy out of public orchestration roots."""

    runtime_source = CODER_RUNTIME.read_text(encoding="utf-8")
    readiness_source = CODER_READINESS.read_text(encoding="utf-8")
    deploy_source = CODER_DEPLOY.read_text(encoding="utf-8")
    verify_source = CODER_VERIFY.read_text(encoding="utf-8")
    runtime_functions = (
        "coder_require_command",
        "coder_require_env_file",
        "coder_read_env_value",
        "coder_write_env_value",
    )
    readiness_functions = (
        "coder_wait_for_postgres",
        "coder_check_wildcard_ready",
        "coder_wait_for_public_health",
        "coder_wait_for_rollout",
    )

    for function_name in runtime_functions:
        definition = f"\n{function_name}() {{"
        assert definition in runtime_source
        assert definition not in readiness_source
        assert definition not in deploy_source
        assert definition not in verify_source
    for function_name in readiness_functions:
        definition = f"\n{function_name}() {{"
        assert definition in readiness_source
        assert definition not in runtime_source
        assert definition not in deploy_source
        assert definition not in verify_source

    assert "coder_runtime.sh" in deploy_source
    assert "coder_deploy_readiness.sh" in deploy_source
    assert "coder_runtime.sh" in verify_source
    assert "coder_deploy_readiness.sh" not in verify_source
    assert "\nread_env_value() {" not in deploy_source + verify_source


def test_coder_deploy_uses_the_stable_release_and_native_first_user_api() -> None:
    """Keep the stable chart pin and idempotent native owner-bootstrap contract."""

    deploy_source = CODER_DEPLOY.read_text(encoding="utf-8")

    assert 'CHART_VERSION="2.35.4"' in deploy_source
    assert "${BOOTSTRAP_URL}/api/v2/users/first" in deploy_source
    assert "200) ;;" in deploy_source
    assert "404)" in deploy_source
    assert not (REPO_ROOT / "coder/k8s/bootstrap-admin.job.yaml").exists()


def test_coder_stop_keeps_database_owners_and_storage() -> None:
    """Retain database owners and persistent storage while stopping their processes."""

    source = CODER_STOP.read_text(encoding="utf-8")

    assert "delete deployment coder --ignore-not-found --wait=true" in source
    assert "get statefulset coder-postgres" in source
    assert "delete statefulset" not in source
    assert "delete pvc" not in source


def test_coder_stop_converges_operator_state_and_preserves_claims(tmp_path: Path) -> None:
    """Stop through the database owner and wait for its Pods without deleting storage."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log = tmp_path / "kubectl.log"
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        'printf \'%s\\n\' "$*" >> "$KUBECTL_LOG"\n'
        'if [[ "$*" == *"get deployment coder"* ]]; then exit 1; fi\n'
        'if [[ "$*" == *"get pvc"* ]]; then\n'
        '  printf \'%s\\n\' \'{"items":[{"metadata":{"name":"pgdata",'
        '"uid":"original"},"spec":{"volumeName":"original-pv"}}]}\'\n'
        "fi\n",
    )
    env = os.environ.copy()
    env.update(
        {"PATH": f"{fake_bin}:{env['PATH']}", "KUBECTL_LOG": str(log), "NAMESPACE": "demo-ns"}
    )
    proc = run_shell(f"bash '{CODER_STOP}'", env)

    assert proc.returncode == 0, proc.stderr
    calls = read_lines(log)
    assert any(
        'patch postgresql coder-postgres --type=merge -p {"spec":{"numberOfInstances":0}}'
        in call
        for call in calls
    )
    assert any(
        "wait --for=jsonpath={.spec.replicas}=0 statefulset/coder-postgres" in call
        for call in calls
    )
    assert any(
        "wait --for=delete pod -l cluster-name=coder-postgres" in call for call in calls
    )
    assert sum("get pvc" in call for call in calls) == 2
    assert all("delete pvc" not in call and "delete postgresql" not in call for call in calls)


def test_coder_runtime_reads_exact_keys_and_atomically_writes_mode_600(
    tmp_path: Path,
) -> None:
    """Share exact-key CRLF decoding and protected replacement across both entrypoints."""

    env_file = tmp_path / ".env"
    env_file.write_bytes(b"CODER_USER=owner\r\nCODER_USERNAME=not-owner\nCODER_PASS=\n")
    env = os.environ.copy()
    env["CODER_TEST_ENV_FILE"] = str(env_file)

    proc = run_shell(
        f"set -euo pipefail\nsource '{CODER_RUNTIME}'\n"
        'coder_read_env_value "$CODER_TEST_ENV_FILE" CODER_USER\n'
        'coder_write_env_value "$CODER_TEST_ENV_FILE" CODER_PASS generated-secret\n'
        'coder_write_env_value "$CODER_TEST_ENV_FILE" CODER_EMAIL owner@example.test\n',
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "owner"
    assert env_file.read_text(encoding="utf-8").splitlines() == [
        "CODER_USER=owner",
        "CODER_USERNAME=not-owner",
        "CODER_PASS=generated-secret",
        "CODER_EMAIL=owner@example.test",
    ]
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_coder_runtime_reports_missing_command_and_environment_file(
    tmp_path: Path,
) -> None:
    """Keep prerequisite failures explicit without terminating the sourced helper itself."""

    missing_env = tmp_path / "missing.env"
    proc = run_shell(
        f"source '{CODER_RUNTIME}'\n"
        "coder_require_command definitely-missing-coder-command || command_status=$?\n"
        f"coder_require_env_file '{missing_env}' || env_status=$?\n"
        'printf \'%s %s\\n\' "$command_status" "$env_status"\n'
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "1 1"
    assert "Missing required command: definitely-missing-coder-command" in proc.stderr
    assert f"Missing environment file: {missing_env}" in proc.stderr


def test_coder_postgres_readiness_retries_until_running(tmp_path: Path) -> None:
    """Poll the operator status with bounded explicit namespace and interval inputs."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    kubectl_count = tmp_path / "kubectl.count"
    sleep_log = tmp_path / "sleep.log"
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'count="$(cat "$KUBECTL_COUNT" 2>/dev/null || printf 0)"\n'
        'count=$((count + 1)); printf \'%s\\n\' "$count" >"$KUBECTL_COUNT"\n'
        "if [[ \"$count\" -ge 2 ]]; then printf 'Running'; else printf 'Creating'; fi\n",
    )
    write_executable(
        fake_bin / "sleep",
        '#!/bin/bash\nset -euo pipefail\nprintf \'%s\n\' "$*" >>"$SLEEP_LOG"\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_COUNT": str(kubectl_count),
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "SLEEP_LOG": str(sleep_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{CODER_READINESS}'\n"
        "coder_wait_for_postgres demo-ns 3 7\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(kubectl_log) == [
        "get postgresql coder-postgres -n demo-ns -o jsonpath={.status.PostgresClusterStatus}",
        "get postgresql coder-postgres -n demo-ns -o jsonpath={.status.PostgresClusterStatus}",
    ]
    assert read_lines(sleep_log) == ["7"]


def test_coder_wildcard_readiness_uses_server_dry_run(tmp_path: Path) -> None:
    """Validate the supplied TLS Secret and wildcard host without persisting an Ingress."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    manifest_log = tmp_path / "manifest.yaml"
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'if [[ "$1" == "apply" ]]; then cat >"$MANIFEST_LOG"; fi\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "MANIFEST_LOG": str(manifest_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{CODER_READINESS}'\n"
        "coder_check_wildcard_ready demo-ns '*.coder.example.test' demo-tls\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(kubectl_log) == [
        "get secret demo-tls -n demo-ns",
        "apply --dry-run=server -n demo-ns -f -",
    ]
    manifest = manifest_log.read_text(encoding="utf-8")
    assert manifest.count("'*.coder.example.test'") == 2
    assert "secretName: demo-tls" in manifest


def test_coder_public_health_and_rollout_use_bounded_retries(tmp_path: Path) -> None:
    """Preserve bounded retry success for public health and Kubernetes rollout checks."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl_count = tmp_path / "curl.count"
    kubectl_count = tmp_path / "kubectl.count"
    sleep_log = tmp_path / "sleep.log"
    write_executable(
        fake_bin / "curl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'count="$(cat "$CURL_COUNT" 2>/dev/null || printf 0)"\n'
        'count=$((count + 1)); printf \'%s\\n\' "$count" >"$CURL_COUNT"\n'
        '[[ "$count" -ge 3 ]]\n',
    )
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'count="$(cat "$KUBECTL_COUNT" 2>/dev/null || printf 0)"\n'
        'count=$((count + 1)); printf \'%s\\n\' "$count" >"$KUBECTL_COUNT"\n'
        '[[ "$count" -ge 2 ]]\n',
    )
    write_executable(
        fake_bin / "sleep",
        '#!/bin/bash\nset -euo pipefail\nprintf \'%s\n\' "$*" >>"$SLEEP_LOG"\n',
    )
    env = os.environ.copy()
    env.update(
        {
            "CURL_COUNT": str(curl_count),
            "KUBECTL_COUNT": str(kubectl_count),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "SLEEP_LOG": str(sleep_log),
        }
    )

    proc = run_shell(
        f"set -euo pipefail\nsource '{CODER_READINESS}'\n"
        "coder_wait_for_public_health https://coder.example.test 4 9\n"
        "coder_wait_for_rollout demo-ns 3 2s\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert curl_count.read_text(encoding="utf-8").strip() == "3"
    assert kubectl_count.read_text(encoding="utf-8").strip() == "2"
    assert read_lines(sleep_log) == ["9", "9"]
