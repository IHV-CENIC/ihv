"""Keep the scripts of our manifests in tracked script files, as we chose on December 31, 2026.

A script of five or more lines in a container ``command`` or ``args`` moves into a file of a
kustomize folder. The folder holds ``kustomization.yaml``, the workload, and the script files.
A ``configMapGenerator`` makes a ConfigMap of the scripts with a hash of their text in its
name, and the workload mounts it. ShellCheck and the tests then read the file itself.

``INLINE`` lists each manifest that still holds such a script, with the number of them. The
list only shrinks: a new inline script fails, and a move must lower its count.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import PurePosixPath
import shutil
import subprocess
from typing import Any

import yaml

from tests.support.k8s_manifest_support import REPO_ROOT, tracked_yaml_files, yaml_documents

MIN_LINES = 5
WORKLOAD_KINDS = {"CronJob", "DaemonSet", "Deployment", "Job", "Pod", "StatefulSet"}

INLINE: dict[str, int] = {
    "ingestion/deploy/dagster/k8s/dagster-data-v6-migrate.yaml": 1,
    "ingestion/deploy/dagster/k8s/dagster-restart.yaml": 1,
    "ingestion/deploy/dagster/k8s/dagster.yaml": 2,
    "ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml": 1,
    "ingestion/deploy/sorter/k8s/sort-unsorted-job.yaml": 1,
    "k8s/dev/debug_skopeo_inspect.yaml": 1,
    "k8s/jobs/build-support-image.job.yaml": 1,
    "map/k8s/postgis-pgstac.yaml": 1,
    "map/k8s/postgis-readonly-roles.job.yaml": 2,
    "map/k8s/scaleodm-direct-odm-ca-202602081133.yaml": 3,
    "map/k8s/scaleodm-direct-odm-f-202607031233.yaml": 3,
    "map/k8s/scaleodm-direct-odm-job.yaml": 3,
    "map/k8s/scaleodm-fullres-cog-ca-202602081133.yaml": 3,
    "map/k8s/scaleodm-fullres-cog-f-202607031233.yaml": 3,
    "map/k8s/scaleodm-fullres-cog-job.yaml": 3,
    "notebooks/k8s/check-nerfstudio-jupyterhub-env.pod.yaml": 1,
    "notebooks/k8s/check-sam3-jupyterhub-env.pod.yaml": 1,
    "notebooks/k8s/check-sensor-jupyterhub-env.pod.yaml": 1,
    "notebooks/k8s/check-yolo-jupyterhub-env.pod.yaml": 1,
    "notebooks/k8s/failure-log-validation-python-rclone.jobs.yaml": 1,
    "notebooks/k8s/jhub-hub-restart.yaml": 1,
    "sensors/reconciliation/k8s/sensor-history-backfill.job.yaml": 1,
    "sensors/reconciliation/k8s/sync-thingsboard-postgres-secret.job.yaml": 1,
    "sensors/thingsboard/k8s/native/02-kafka.yaml": 1,
    "sensors/thingsboard/k8s/native/07-backup.yaml": 1,
    "splat/k8s/jobs/build-colmap-image.job.yaml": 3,
    "splat/k8s/jobs/build-runtime-image.job.yaml": 5,
    "splat/k8s/jobs/build-train-image.job.yaml": 3,
    "splat/k8s/jobs/debug/gpu-smoke.job.yaml": 1,
    "splat/k8s/jobs/debug/nerfstudio-h4-images.pod.yaml": 1,
    "splat/k8s/jobs/export-splat.job.yaml": 1,
    "splat/k8s/jobs/nerfstudio-config-viewer.job.yaml": 3,
    "splat/k8s/jobs/nerfstudio-standalone.job.yaml": 2,
    "splat/k8s/jobs/s3-mkbucket.job.yaml": 1,
    "splat/k8s/jobs/s3-public-read-policy.job.yaml": 1,
    "splat/k8s/jobs/s3-sync.job.yaml": 1,
    "splat/k8s/jobs/scene-runner.job.yaml": 1,
    "splat/k8s/jobs/upload.job.yaml": 1,
    "storage/k8s/chirpstack-archive-backup-east.yaml": 1,
    "storage/k8s/dagster-artifacts-east.yaml": 1,
    "storage/k8s/qdrant-snapshot-east-restore-drill.yaml": 1,
    "storage/k8s/qdrant-snapshot-east.yaml": 1,
    "storage/k8s/s3-to-cephfs-cronjob.yaml": 2,
    "storage/k8s/seed-ihv-data-cephfs-from-s3.job.yaml": 1,
    "storage/k8s/storage-copy-pod.yaml": 1,
    "storage/k8s/west-shared-media-reconcile.job.yaml": 1,
    "storage/k8s/west-shared-media-stage.job.yaml": 1,
    "vision/cvat/k8s/cvat-i360-transcode-benchmark.yaml": 2,
    "vision/cvat/k8s/cvat-yolo26-shims.yaml": 2,
    "vision/k8s/cvat-sam3-shim.yaml": 2,
    "vision/k8s/i360-fisheye-frame-sampler.yaml": 3,
    "vision/k8s/i360-two-stream-transcode.yaml": 3,
    "vision/k8s/sam3-i360-p-20260724-dense.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-prepare.yaml": 3,
    "vision/k8s/sam3-i360-p-20260724-refine.yaml": 1,
    "vision/k8s/sam3-i360-p-20260724-segment0-stream0.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-segment0-stream1.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-stream-publish.yaml": 1,
    "vision/k8s/sam3-i360-p-20260724-v2-dense.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-v2-dirt.yaml": 1,
    "vision/k8s/sam3-i360-p-20260724-v2-pilot.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-v2-prompt-tune.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-v2-segment29-pilot.yaml": 2,
    "vision/k8s/sam3-i360-p-20260724-v2-trunk-oom-pilot.yaml": 2,
    "vision/k8s/sam3-mirror-job.yaml": 2,
}


def _pod_spec(document: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Return the Pod spec of a workload, a bare Pod, or ``None``."""

    spec = document.get("spec")
    if not isinstance(spec, Mapping):
        return None
    if isinstance(spec.get("jobTemplate"), Mapping):
        spec = spec["jobTemplate"].get("spec") or {}
    template = spec.get("template")
    pod = template.get("spec") if isinstance(template, Mapping) else spec
    return pod if isinstance(pod, Mapping) and "containers" in pod else None


def inline_scripts(documents: list[Any]) -> Iterator[str]:
    """Yield each command or argument word of five or more lines in the containers."""

    for document in documents:
        if not isinstance(document, Mapping) or "kind" not in document:
            continue
        pod = _pod_spec(document)
        if pod is None:
            continue
        for container in [*(pod.get("initContainers") or []), *(pod.get("containers") or [])]:
            for word in [*(container.get("command") or []), *(container.get("args") or [])]:
                if str(word).count("\n") + 1 >= MIN_LINES:
                    yield str(word)


def inline_counts() -> dict[str, int]:
    """Return the number of inline scripts of each tracked manifest that holds one."""

    counts = {}
    for path in tracked_yaml_files():
        try:
            documents = yaml_documents((REPO_ROOT / path).read_text(encoding="utf-8"))
        except (yaml.YAMLError, FileNotFoundError):
            continue
        if count := sum(1 for _ in inline_scripts(documents)):
            counts[path] = count
    return counts


def test_no_manifest_gains_an_inline_script() -> None:
    """A new inline script fails, and a script that moved lowers the count of its manifest."""

    counts = inline_counts()
    grown = {
        path: f"{INLINE.get(path, 0)} -> {count}"
        for path, count in counts.items()
        if count > INLINE.get(path, 0)
    }
    assert not grown, (
        "Move each script of 5 or more lines into a file of a kustomize folder, as "
        f"tests/k8s/test_manifest_scripts.py says: {grown}"
    )
    shrunk = {
        path: f"{count} -> {counts.get(path, 0)}"
        for path, count in INLINE.items()
        if counts.get(path, 0) < count
    }
    assert not shrunk, f"Lower INLINE in tests/k8s/test_manifest_scripts.py: {shrunk}"


def script_folders() -> list[tuple[PurePosixPath, dict[str, Any]]]:
    """Return each tracked kustomize folder with a ConfigMap generator, and its settings."""

    folders = []
    for path in map(PurePosixPath, tracked_yaml_files()):
        if path.name != "kustomization.yaml" or not (REPO_ROOT / path).exists():
            continue
        kustomization = yaml.safe_load((REPO_ROOT / path).read_text(encoding="utf-8"))
        if kustomization.get("configMapGenerator"):
            folders.append((path.parent, kustomization))
    return folders


def _generator_files(kustomization: Mapping[str, Any]) -> list[str]:
    """Return the resources and the generator files that a kustomization names."""

    names = list(kustomization.get("resources") or [])
    for generator in kustomization.get("configMapGenerator") or []:
        names += [entry.split("=", 1)[-1] for entry in generator.get("files") or []]
    return names


def test_each_kustomize_folder_renders_its_tracked_scripts() -> None:
    """Each folder names tracked files, and each workload mounts the hashed ConfigMap."""

    assert shutil.which("kubectl"), "kubectl must be installed to render kustomize folders"
    tracked = set(tracked_yaml_files()) | set(
        subprocess.check_output(
            ["git", "ls-files", "--", ":!tmp/**"], cwd=REPO_ROOT, text=True
        )
        .strip()
        .splitlines()
    )
    folders = script_folders()
    assert folders, "No kustomize folder generates a script ConfigMap"
    for folder, kustomization in folders:
        untracked = [
            name
            for name in _generator_files(kustomization)
            if str(folder / name) not in tracked
        ]
        assert not untracked, f"{folder} names files that Git does not track: {untracked}"

        rendered = subprocess.run(
            ["kubectl", "kustomize", str(REPO_ROOT / folder)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert rendered.returncode == 0, f"{folder}: {rendered.stderr}"
        documents = [document for document in yaml_documents(rendered.stdout) if document]
        workloads = [document for document in documents if document["kind"] in WORKLOAD_KINDS]
        assert workloads, f"{folder} holds no workload"
        mounted = {
            volume["configMap"]["name"]
            for workload in workloads
            for volume in (_pod_spec(workload) or {}).get("volumes") or []
            if "configMap" in volume
        }
        for generator in kustomization.get("configMapGenerator") or []:
            namespaces = {workload["metadata"].get("namespace") for workload in workloads}
            assert {generator.get("namespace")} == namespaces, (
                f"{folder}: give {generator['name']} the namespace of its workloads, "
                f"{sorted(map(str, namespaces))}, so kustomize writes its hash into them"
            )
            hashed = [
                document["metadata"]["name"]
                for document in documents
                if document["kind"] == "ConfigMap"
                and document["metadata"]["name"].startswith(f"{generator['name']}-")
            ]
            assert len(hashed) == 1 and hashed[0] in mounted, (
                f"{folder}: no workload mounts {generator['name']}: {sorted(mounted)}"
            )
