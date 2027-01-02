"""Deployment contracts for image-owned failure logging scripts."""

from pathlib import Path

import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)

ROOT = Path(__file__).resolve().parents[3]


def _runtime_manifests() -> list[Path]:
    """Return our tracked YAML files that name the failure runtime image."""
    import subprocess

    listed = subprocess.check_output(
        ["git", "ls-files", "*.yaml", "*.yml"], cwd=ROOT, text=True
    ).splitlines()
    return [
        ROOT / name
        for name in listed
        if not name.startswith(("tmp/", "tests/"))
        and IMAGE_REPOSITORY in (ROOT / name).read_text()
    ]


def _runtime_package_markers() -> list[str]:
    """Return the package markers that the failure runtime image creates."""
    import re

    dockerfile = (ROOT / "k8s/images/Dockerfile.failure-runtime").read_text()
    return re.findall(r"/opt/ihv-runtime/(\S+/__init__\.py)", dockerfile)


IMAGE_REPOSITORY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime"
# A new consumer changes this count, so a release cannot miss one.
IMAGE_REFERENCE_COUNT = 42
# Every managed consumer runs this runtime. A release moves the failure-alert senders too, so
# qualify the Bash, Python, and rclone sender paths on a new digest before changing it here.
QUALIFIED_RUNTIME_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
    "bb8277e33e11bc2ed3c7d1700ae9f244befd21dafa7f007599fedc09dd16c5b1"
)
# Failure-alert senders keep the archive settings for a future enabled notification.
SENDER_CRONJOBS = frozenset(
    {
        "cephfs-webdav-restart",
        "dagster-webdav-restart",
        "ihv-cephfs-free-space-health",
        "__CRONJOB_NAME__",
        "ihv-purpleair-sync-restart",
        "jhub-hub-restart",
        "jhub-proxy-restart",
        "map-dagster-restart",
        "map-dagster-run-pod-health",
        "map-stac-api-restart",
        "ihv-chirpstack-archive-backup-deadman",
        "ihv-chirpstack-archive-deadman",
    }
)


def _pod_specs(value):
    if isinstance(value, dict):
        if "containers" in value and "volumes" in value:
            yield value
        for child in value.values():
            yield from _pod_specs(child)
    elif isinstance(value, list):
        for child in value:
            yield from _pod_specs(child)


def test_runtime_code_is_initialized_before_consumers() -> None:
    """Preserve unique storage volumes and install executable code before other init jobs."""
    count = 0
    for directory in (
        "k8s/monitoring",
        "map/k8s",
        "ingestion/deploy/dagster/k8s",
        "notebooks/k8s",
        "notebooks/k8s/failure-log-validation-python-rclone",
        "storage/k8s",
        "ingestion/deploy/sorter",
        "ingestion/deploy/sorter/k8s",
    ):
        for path in (ROOT / directory).glob("*.yaml"):
            if path.name.endswith(".configmap.yaml"):
                continue
            for document in manifest_documents(path):
                for pod in _pod_specs(document):
                    volumes = {v["name"]: v for v in pod["volumes"]}
                    assert len(volumes) == len(pod["volumes"]), path
                    assert not any(
                        (v.get("configMap") or {}).get("name")
                        in {
                            "k8s-failure-logging-scripts",
                            "ihv-prometheus-alert-email-scripts",
                        }
                        for v in volumes.values()
                    ), path
                    installers = [
                        c
                        for c in pod.get("initContainers", [])
                        if c["name"] == "install-runtime-scripts"
                    ]
                    if not installers:
                        continue
                    count += 1
                    installer = installers[0]
                    assert pod["initContainers"][0] is installer
                    assert installer["image"].startswith(
                        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
                    )
                    assert installer["args"] == ["cp -R /opt/ihv-runtime/. /runtime/"]
                    volume_name = installer["volumeMounts"][0]["name"]
                    assert volumes[volume_name]["emptyDir"] == {}
                    assert any(
                        m["name"] == volume_name
                        for c in pod["containers"]
                        for m in c.get("volumeMounts", [])
                    )
                    for c in pod["containers"] + pod["initContainers"]:
                        assert all(m["name"] in volumes for m in c.get("volumeMounts", [])), (
                            path
                        )
    assert count == 22


def test_runtime_image_makes_copied_shell_entrypoints_executable(tmp_path: Path) -> None:
    """Reproduce Docker COPY modes and execute a shell entrypoint after its RUN permissions."""
    import re
    import subprocess

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    entry = scripts / "run_with_rclone_failure_logging.sh"
    entry.write_text("#!/bin/sh\nprintf entrypoint-ok\n")
    entry.chmod(0o644)
    dockerfile = (ROOT / "k8s/images/Dockerfile.failure-runtime").read_text()
    for command in re.findall(r"&& ((?:chmod|find) [^\n]+)", dockerfile):
        subprocess.run(
            [
                "sh",
                "-c",
                command.replace("/opt/ihv-runtime/k8s", str(scripts)).rstrip(" \\"),
            ],
            check=True,
        )
    assert entry.stat().st_mode & 0o111, (
        "Copied shell entrypoint still lacks execute permission"
    )
    result = subprocess.run([str(entry)], capture_output=True, text=True, check=True)
    assert result.stdout == "entrypoint-ok"


def test_deadman_runs_from_one_image_without_copy_or_second_pull() -> None:
    """Keep the minute check independent of a second image pull queue."""
    manifest = ROOT / "k8s/monitoring/chirpstack-archive-deadman.yaml"
    job = manifest_resource(manifest, "CronJob")
    pod = pod_spec_of(job)
    container = pod["containers"][0]
    assert not pod.get("initContainers")
    assert container["image"].startswith(
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
    )
    assert container["workingDir"] == "/opt/ihv-runtime"
    assert container["command"] == [
        "python3",
        "-m",
        "sensors.chirpstack.chirpstack_archive_deadman",
    ]
    assert {v["name"] for v in pod["volumes"]} == {"temporary"}
    assert container["volumeMounts"] == [{"name": "temporary", "mountPath": "/tmp"}]


def test_s3_to_cephfs_lease_steps_use_the_failure_runtime() -> None:
    """Give both lease steps Pod identity and grant the holder check namespace access."""
    manifest = ROOT / "storage/k8s/s3-to-cephfs-cronjob.yaml"
    cronjob = manifest_resource(manifest, "CronJob", "ihv-s3-to-cephfs-nightly")
    assert cronjob["spec"]["jobTemplate"]["spec"]["podReplacementPolicy"] == "Failed"
    pod = pod_spec_of(cronjob)
    installer, acquire = pod["initContainers"]
    sync, release = pod["containers"]
    entrypoint = ["python", "-u", "-m", "k8s.runtime.lease_lock"]
    assert acquire["command"] == release["command"] == entrypoint
    assert acquire["image"] == release["image"] == installer["image"]
    assert_pinned(acquire["image"], OUR_REGISTRY + "ihv-failure-runtime")
    lease_args = ["--lease", "ihv-s3-to-cephfs-lock"]
    assert acquire["args"] == ["acquire", *lease_args, "--duration-seconds", "90000"]
    assert release["args"] == [
        "release",
        *lease_args,
        "--status-dir",
        "/lease-status",
        "--container",
        sync["name"],
    ]
    pod_name = {"name": "POD_NAME", "valueFrom": {"fieldRef": {"fieldPath": "metadata.name"}}}
    assert pod_name in acquire["env"]
    assert pod_name in release["env"]
    role = manifest_resource(manifest, "Role", "ihv-s3-to-cephfs-lease")
    assert {"apiGroups": [""], "resources": ["pods"], "verbs": ["get"]} in role["rules"]


def test_audited_consumers_pair_the_sender_runtime_with_archive_settings() -> None:
    """Keep all thirteen core consumers able to archive a future enabled notification."""
    expected = set(SENDER_CRONJOBS)
    found = set()
    for path in _runtime_manifests():
        if path.name.endswith(".configmap.yaml"):
            continue
        for document in manifest_documents(path):
            if not isinstance(document, dict) or document.get("kind") != "CronJob":
                continue
            name = document["metadata"]["name"]
            if name not in expected:
                continue
            assert name not in found, path
            found.add(name)
            pod = pod_spec_of(document)
            sender = pod["containers"][0]
            env = {entry["name"]: entry for entry in sender["env"]}
            assert env["FAILURE_ALERT_AUDIT_URL"]["value"] == (
                "http://ihv-alert-audit.ihv-cenic.svc:8080/"
                "chirpstack-integration?event=alert_delivery"
            ), path
            namespace = document["metadata"].get("namespace")
            secret = (
                "ihv-chirpstack-archive-deadman-token"
                if namespace == "nrp-thingsboard"
                else "map-sensor-ingestion-runtime"
            )
            assert env["FAILURE_ALERT_AUDIT_TOKEN"]["valueFrom"] == {
                "secretKeyRef": {"name": secret, "key": "SENSOR_INGESTION_TOKEN"}
            }, path
    assert found == expected


def test_sorter_selects_the_staged_sender_before_its_baked_package(tmp_path: Path) -> None:
    """Select the staged sender without changing the child's application imports."""
    import json
    import os
    import shutil
    import subprocess
    import sys

    manifest = ROOT / "ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml"
    job = manifest_resource(manifest, "CronJob")
    container = pod_spec_of(job)["containers"][0]
    assert container["workingDir"] == "/scripts"
    scripts = tmp_path / container["workingDir"].lstrip("/")
    scripts.mkdir()
    for package in ("k8s", "common"):
        shutil.copytree(
            ROOT / package, scripts / package, ignore=shutil.ignore_patterns("__pycache__")
        )
    # The copied failure runtime supplies generated root markers before the baked package.
    for marker in _runtime_package_markers():
        (scripts / marker).write_text("")
    baked = tmp_path / "work/repo/k8s/alerting"
    baked.mkdir(parents=True)
    (baked.parent / "__init__.py").write_text("")
    (baked / "__init__.py").write_text("")
    (baked / "send_failure_alert.py").write_text("raise RuntimeError('stale baked sender')\n")
    environment = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join((str(scripts), str(baked.parent.parent))),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json, k8s.alerting.send_failure_alert as sender; "
            "print(json.dumps(sender.__file__))",
        ],
        cwd=scripts,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    assert Path(json.loads(result.stdout)) == scripts / "k8s/alerting/send_failure_alert.py"
    stale = subprocess.run(
        [sys.executable, "-c", "import k8s.alerting.send_failure_alert"],
        cwd=baked.parent.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert stale.returncode != 0
    assert "stale baked sender" in stale.stderr
    patch = yaml.safe_load(
        (
            ROOT / "ingestion/deploy/sorter/ihv-sort-unsorted-nightly.logging.patch.yaml"
        ).read_text()
    )
    patch_sender = pod_spec_of(patch)["containers"][0]
    assert patch_sender["workingDir"] == container["workingDir"]
    assert patch_sender["env"][:3] == container["env"][:3]


def test_sorter_child_imports_the_image_packages_before_the_runtime(tmp_path: Path) -> None:
    """The sorter child imports its image's packages, not the runtime's packages.

    The runtime image marks some packages as regular packages. Python uses a regular package
    before a namespace package that comes earlier on the path, so the image's ``common`` hides
    behind the runtime's copy when the runtime folder is on ``PYTHONPATH`` or is the current
    folder, which ``python -m`` puts first.
    """
    import os
    import re
    import subprocess
    import sys

    markers = _runtime_package_markers()
    assert "common/__init__.py" in markers
    sorter_dockerfile = (
        ROOT / "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    ).read_text()
    image_workdir = re.search(r"^WORKDIR (\S+)", sorter_dockerfile, re.MULTILINE)
    assert image_workdir is not None
    image = tmp_path / "work/repo"
    (image / "common/io").mkdir(parents=True)
    (image / "common/io/subprocess_helpers.py").write_text("")
    # -S keeps the virtual environment's editable install off the path.
    probe = 'exec "$0" -S -c "import common.io.subprocess_helpers as m; print(m.__file__)"'
    for name in ("sort-unsorted-cronjob.yaml", "sort-unsorted-job.yaml"):
        document = yaml.safe_load((ROOT / "ingestion/deploy/sorter/k8s" / name).read_text())
        container = pod_spec_of(document)["containers"][0]
        inherited = next(e["value"] for e in container["env"] if e["name"] == "PYTHONPATH")
        runtime = tmp_path / inherited.lstrip("/")
        workdir = tmp_path / container.get("workingDir", image_workdir[1]).lstrip("/")
        for marker in markers:
            (runtime / marker).parent.mkdir(parents=True, exist_ok=True)
            (runtime / marker).write_text("")
        # The preamble before the first blank line sets up the child's imports.
        preamble = container["args"][0].split("\n\n", 1)[0].replace("/work/repo", str(image))
        result = subprocess.run(
            ["sh", "-c", f"{preamble}\n{probe}", sys.executable],
            cwd=workdir,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(runtime)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, (name, result.stderr)
        assert Path(result.stdout.strip()) == image / "common/io/subprocess_helpers.py", name


def test_managed_consumers_share_one_runtime_pin() -> None:
    """Every managed consumer, sender or not, runs the qualified failure runtime digest."""
    import re

    pattern = re.compile(re.escape(IMAGE_REPOSITORY) + r"@sha256:[0-9a-f]{64}")
    references = [
        reference
        for path in _runtime_manifests()
        for reference in pattern.findall(path.read_text())
    ]
    assert len(references) == IMAGE_REFERENCE_COUNT
    assert set(references) == {QUALIFIED_RUNTIME_IMAGE}, sorted(set(references))
