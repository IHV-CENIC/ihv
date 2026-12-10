"""Regression tests for direct splat scene-identity and Kubernetes helper owners."""

from __future__ import annotations

import os
from pathlib import Path

from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
SCENE_IDENTITY_SH = REPO_ROOT / "splat" / "scripts" / "scene_identity.sh"
KUBECTL_RUNTIME_SH = REPO_ROOT / "splat" / "scripts" / "kubectl_runtime.sh"
KUBERNETES_SECRET_SYNC_SH = REPO_ROOT / "splat" / "scripts" / "kubernetes_secret_sync.sh"
INCLUSTER_STORAGE_JOB_SH = REPO_ROOT / "splat" / "scripts" / "incluster_storage_job.sh"
NERFSTUDIO_SUBMIT_PERMISSIONS_SH = (
    REPO_ROOT / "splat" / "scripts" / "nerfstudio_submit_permissions.sh"
)
RETIRED_KUBERNETES_ENVIRONMENT_SH = (
    REPO_ROOT / "splat" / "scripts" / "kubernetes_environment.sh"
)
PUSH_IMAGE_FROM_POD_SH = REPO_ROOT / "k8s/images/push_image_from_pod.sh"


def test_aggregate_common_sh_stays_absent() -> None:
    """Prevent direct helper owners from regressing to an aggregate shell facade."""

    assert not (REPO_ROOT / "splat" / "scripts" / "common.sh").exists()
    assert not (REPO_ROOT / "splat" / "scripts" / "common_manifest_jobs.sh").exists()
    assert not RETIRED_KUBERNETES_ENVIRONMENT_SH.exists()


def test_kubernetes_helpers_have_one_direct_owner() -> None:
    """Keep runtime, Secret, storage bootstrap, and RBAC functions on separate owners."""

    owners = {
        KUBECTL_RUNTIME_SH: {
            "ensure_kubectl_binary",
            "current_kubectl_namespace",
            "ensure_kubectl_incluster_config",
        },
        KUBERNETES_SECRET_SYNC_SH: {"ensure_secret_in_namespace"},
        INCLUSTER_STORAGE_JOB_SH: {"prepare_incluster_storage_job"},
        NERFSTUDIO_SUBMIT_PERMISSIONS_SH: {
            "ensure_kubectl_auth_can_i",
            "ensure_nerfstudio_submit_permissions",
        },
    }
    sources = {path: path.read_text(encoding="utf-8") for path in owners}

    for owner, functions in owners.items():
        for function in functions:
            assert f"\n{function}() {{" in sources[owner]
            for other_owner, source in sources.items():
                if other_owner != owner:
                    assert f"\n{function}() {{" not in source


def test_kubernetes_entrypoints_source_only_required_direct_owners() -> None:
    """Keep every maintained caller off the retired aggregate environment helper."""

    expected_helpers = {
        "splat/scripts/submit_nerfstudio_job.sh": {
            "kubectl_runtime.sh",
            "kubernetes_secret_sync.sh",
            "incluster_storage_job.sh",
            "nerfstudio_submit_permissions.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
        "splat/scripts/submit_nerfstudio_viewer_job.sh": {
            "kubectl_runtime.sh",
            "kubernetes_secret_sync.sh",
            "incluster_storage_job.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
        "splat/scripts/submit_scene.sh": {
            "kubectl_runtime.sh",
            "kubernetes_secret_sync.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
            "scene_gpu_preflight_manifest.sh",
            "scene_gpu_preflight_execution.sh",
        },
        "k8s/images/push_image_from_pod.sh": {
            "kubectl_runtime.sh",
            "kubernetes_secret_sync.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
        "storage/scripts/common.sh": {
            "kubectl_runtime.sh",
            "kubernetes_secret_sync.sh",
            "incluster_storage_job.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
        "splat/scripts/expose_nerfstudio_viewer.sh": {
            "kubectl_runtime.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
        "splat/scripts/cleanup_scene.sh": {"kubectl_runtime.sh"},
        "splat/scripts/verify_run.sh": {"kubectl_runtime.sh", "verify_run_stages.sh"},
        "splat/scripts/verify_run_stages.sh": {"verify_run_kubernetes.sh"},
        "splat/scripts/upload_buildctx_from_archive.sh": {
            "kubectl_runtime.sh",
            "manifest_rendering.sh",
            "kubernetes_manifest_jobs.sh",
        },
    }

    for relative_path, helper_names in expected_helpers.items():
        source = REPO_ROOT.joinpath(relative_path).read_text(encoding="utf-8")
        assert "kubernetes_environment.sh" not in source
        for helper_name in helper_names:
            assert helper_name in source


def test_push_image_from_pod_uses_direct_splat_helpers_and_templates() -> None:
    """Keep relay recovery on direct helpers, templates, and the canonical Job waiter."""

    script = PUSH_IMAGE_FROM_POD_SH.read_text(encoding="utf-8")
    canonical_wait = (
        'WAIT_TIMEOUT="${POD_WAIT_TIMEOUT_SECONDS}s" "${root}/k8s/jobs/wait_job.sh"'
    )

    assert 'source "${root}/splat/scripts/scene_identity.sh"' in script
    assert 'source "${root}/splat/scripts/kubectl_runtime.sh"' in script
    assert 'source "${root}/splat/scripts/kubernetes_secret_sync.sh"' in script
    assert 'source "${root}/splat/scripts/manifest_rendering.sh"' in script
    assert 'source "${root}/splat/scripts/kubernetes_manifest_jobs.sh"' in script
    assert "common_manifest_jobs.sh" not in script
    assert '"${root}/splat/k8s/rbac/push-image-from-pod.rbac.yaml"' in script
    assert '"${root}/splat/k8s/jobs/push-image-from-pod.job.yaml"' in script
    assert "SOURCE_TAR_FETCH_RETRIES:=5" in script
    assert "SOURCE_IMAGE_REFERENCE:=${DESTINATION_IMAGE}" in script
    assert canonical_wait in script
    assert "WAIT_JOB_HELPER" not in script
    assert "wait_for_push_job_completion" not in script
    assert "wait_for_relay_job" not in script


def test_kubernetes_environment_bootstraps_incluster_kubectl_config(tmp_path: Path):
    """Bootstrap an in-cluster kubeconfig before copying a secret across namespaces."""
    serviceaccount_dir = tmp_path / "serviceaccount"
    serviceaccount_dir.mkdir()
    (serviceaccount_dir / "token").write_text("token-value", encoding="utf-8")
    (serviceaccount_dir / "ca.crt").write_text("ca-value", encoding="utf-8")
    (serviceaccount_dir / "namespace").write_text("source-ns", encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    kubeconfig_state = tmp_path / "kubeconfig.state"
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "from pathlib import Path\n"
        "import os\n"
        "import sys\n"
        "log_path = Path(os.environ['KUBECTL_LOG'])\n"
        "log_path.parent.mkdir(parents=True, exist_ok=True)\n"
        "with log_path.open('a', encoding='utf-8') as handle:\n"
        "    handle.write(' '.join(sys.argv[1:]) + '\\n')\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['config', 'current-context']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    if state.exists() and state.read_text(encoding='utf-8').strip():\n"
        "        print('incluster')\n"
        "        raise SystemExit(0)\n"
        "    raise SystemExit(1)\n"
        "if args[:2] == ['config', 'view']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    if state.exists():\n"
        "        print(state.read_text(encoding='utf-8'), end='')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-cluster']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    state.write_text('cluster: set\\n', encoding='utf-8')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-credentials']:\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-context']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    state.write_text(\n"
        "        'current-context: incluster\\n  namespace: source-ns\\n',\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'use-context']:\n"
        "    raise SystemExit(0)\n"
        "if len(args) >= 4 and args[0] == '-n' and args[2] == 'get' and args[3] == 'secret':\n"
        "    if args[1] != 'source-ns' or args[4] != 's3-credentials':\n"
        "        raise SystemExit(2)\n"
        "    raise SystemExit(0)\n"
        "if len(args) >= 4 and args[0] == '-n' and args[2] == 'apply' and args[3] == '-f':\n"
        "    if args[1] != 'target-ns':\n"
        "        raise SystemExit(2)\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(2)\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECONFIG_STATE": str(kubeconfig_state),
            "KUBERNETES_SERVICEACCOUNT_DIR": str(serviceaccount_dir),
            "KUBERNETES_SERVICE_HOST": "kubernetes.default.svc",
            "KUBERNETES_SERVICE_PORT": "443",
        }
    )

    script = f"""
        set -euo pipefail
        source '{SCENE_IDENTITY_SH}'
        source '{KUBECTL_RUNTIME_SH}'
        source '{KUBERNETES_SECRET_SYNC_SH}'
        namespace="$(current_kubectl_namespace)"
        ensure_secret_in_namespace s3-credentials target-ns "$namespace"
        printf '%s\n' "$namespace"
    """

    proc = run_shell(script, env)

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines()[-1] == "source-ns"
    log = kubectl_log.read_text(encoding="utf-8")
    assert "config set-cluster" in log
    assert "-n source-ns get secret s3-credentials" in log
    assert "-n target-ns apply -f -" in log


def test_kubernetes_environment_rejects_missing_nerfstudio_permissions(tmp_path: Path):
    """Emit the permission hint when Nerfstudio submit RBAC is missing."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['auth', 'can-i']:\n"
        "    print('no')\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(0)\n",
    )

    env = os.environ.copy()
    env.update({"PATH": f"{fake_bin}:{env.get('PATH', '')}"})

    script = f"""
        set -euo pipefail
        source '{SCENE_IDENTITY_SH}'
        source '{KUBECTL_RUNTIME_SH}'
        source '{NERFSTUDIO_SUBMIT_PERMISSIONS_SH}'
        ensure_nerfstudio_submit_permissions ihv-cenic
    """

    proc = run_shell(script, env)

    assert proc.returncode == 1
    assert "Nerfstudio notebook permissions are missing" in proc.stderr
    assert "kubectl auth can-i create jobs -n ihv-cenic" in proc.stderr
    assert "configmaps" not in proc.stderr


def test_scene_identity_normalizes_s3_prefixes() -> None:
    """Normalize leading and trailing slashes in S3-style prefix values."""
    script = f"""
        set -euo pipefail
        source '{SCENE_IDENTITY_SH}'
        printf '%s\n' "$(normalize_s3_prefix '/IHV_UPLOAD/input///')"
        printf '%s\n' "$(normalize_s3_prefix 'IHV_UPLOAD/output')"
    """

    proc = run_shell(script)

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == ["IHV_UPLOAD/input/", "IHV_UPLOAD/output/"]
