"""Deployment contracts for image-owned failure logging scripts."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]

QUALIFIED_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
    "93bb717c931e265ecba9b5664b216a2cf964643931682f5bcffd46c44bde3e21"
)
QUALIFIED_ARCHIVE_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
    "035a3db280abd9feae9da4f5c94c18a5ea3134423baa5269e5096f425b6e921c"
)
SHARED_RUNTIME_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
    "ad305d56b73a4ffc3d817cf5741725586d2c6913eb0faa63a361bffc7c0af53d"
)


# Consumers that send failure alerts keep the runtime qualified for alert delivery.
SENDER_CRONJOBS = frozenset(
    {
        "cephfs-webdav-restart",
        "dagster-webdav-restart",
        "ihv-cephfs-free-space-health",
        "__CRONJOB_NAME__",
        "jhub-hub-restart",
        "jhub-proxy-restart",
        "map-dagster-restart",
        "map-dagster-run-pod-health",
        "map-postgis-restart",
        "map-stac-api-restart",
        "ihv-chirpstack-archive-backup-deadman",
        "ihv-chirpstack-archive-deadman",
    }
)
# Failing probes of the Bash wrapper saved their bundles on the shared runtime on December 3.
# The senders that it runs send no email, because jhub-hub-restart-email disables it.
BASH_WRAPPER = "/scripts/k8s/failure_logging/wrap_k8s_job_with_logging.sh"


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
        "ingestion/dagster/k8s",
        "notebooks/k8s",
        "storage/k8s",
        "ingestion/sorter",
        "ingestion/sorter/k8s",
    ):
        for path in (ROOT / directory).glob("*.yaml"):
            if path.name.endswith(".configmap.yaml"):
                continue
            for document in yaml.safe_load_all(path.read_text()):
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
    assert count == 16


def test_release_update_preserves_every_other_byte(tmp_path: Path) -> None:
    """A release changes only image values and can be repeated without changes."""
    import shutil

    from k8s.images.update_failure_runtime_image import (
        DIRECTORIES,
        IMAGE_REPOSITORY,
        update_image,
    )

    before = {}
    for directory in DIRECTORIES:
        shutil.copytree(ROOT / directory, tmp_path / directory, dirs_exist_ok=True)
        for path in (tmp_path / directory).glob("*.yaml"):
            before[path] = path.read_text()
    image = IMAGE_REPOSITORY + "@sha256:" + "a" * 64
    files = sum(IMAGE_REPOSITORY in source for source in before.values())
    assert update_image(image, root=tmp_path, check=True) == files
    assert all(path.read_text() == source for path, source in before.items())
    assert update_image(image, root=tmp_path) == files
    for path, source in before.items():
        import re

        expected = re.sub(re.escape(IMAGE_REPOSITORY) + r"@sha256:[0-9a-f]{64}", image, source)
        assert path.read_text() == expected
    assert update_image(image, root=tmp_path) == 0


def test_release_update_rejects_invalid_or_missing_references(tmp_path: Path) -> None:
    """Invalid release inputs and incomplete inventories fail before writes."""
    import pytest

    from k8s.images.update_failure_runtime_image import IMAGE_REPOSITORY, update_image

    with pytest.raises(ValueError, match="full sha256"):
        update_image(IMAGE_REPOSITORY + ":latest", root=tmp_path)
    directory = tmp_path / "map/k8s"
    directory.mkdir(parents=True)
    path = directory / "one.yaml"
    original = "image: " + IMAGE_REPOSITORY + "@sha256:" + "b" * 64 + "\n"
    path.write_text(original)
    with pytest.raises(ValueError, match="found 1"):
        update_image(IMAGE_REPOSITORY + "@sha256:" + "a" * 64, root=tmp_path)
    assert path.read_text() == original
    path.write_text(original.replace("b" * 64, "invalid"))
    with pytest.raises(ValueError, match="Unexpected"):
        update_image(IMAGE_REPOSITORY + "@sha256:" + "a" * 64, root=tmp_path)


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
    job = next(d for d in yaml.safe_load_all(manifest.read_text()) if d["kind"] == "CronJob")
    pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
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


def test_audited_consumers_pair_the_sender_runtime_with_archive_settings() -> None:
    """Keep all twelve core consumers able to archive a future enabled notification."""
    from k8s.images.update_failure_runtime_image import DIRECTORIES

    expected = set(SENDER_CRONJOBS)
    found = set()
    for directory in DIRECTORIES:
        for path in (ROOT / directory).glob("*.yaml"):
            if path.name.endswith(".configmap.yaml"):
                continue
            for document in yaml.safe_load_all(path.read_text()):
                if not isinstance(document, dict) or document.get("kind") != "CronJob":
                    continue
                name = document["metadata"]["name"]
                if name not in expected:
                    continue
                assert name not in found, path
                found.add(name)
                pod = document["spec"]["jobTemplate"]["spec"]["template"]["spec"]
                sender = pod["containers"][0]
                for container in pod.get("initContainers", []) + pod["containers"]:
                    if "ihv-failure-runtime@" in container["image"]:
                        expected_image = QUALIFIED_IMAGE
                        if sender["command"][0] == BASH_WRAPPER:
                            expected_image = SHARED_RUNTIME_IMAGE
                        if name == "ihv-chirpstack-archive-backup-deadman":
                            expected_image = QUALIFIED_ARCHIVE_IMAGE
                        assert container["image"] == expected_image, path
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

    manifest = ROOT / "ingestion/sorter/k8s/sort-unsorted-cronjob.yaml"
    job = next(d for d in yaml.safe_load_all(manifest.read_text()) if d["kind"] == "CronJob")
    container = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    assert container["workingDir"] == "/scripts"
    scripts = tmp_path / container["workingDir"].lstrip("/")
    scripts.mkdir()
    for package in ("k8s", "common"):
        shutil.copytree(
            ROOT / package, scripts / package, ignore=shutil.ignore_patterns("__pycache__")
        )
    # The copied failure runtime supplies generated root markers before the baked package.
    (scripts / "k8s/__init__.py").write_text("")
    baked = tmp_path / "work/repo/k8s/failure_logging"
    baked.mkdir(parents=True)
    (baked.parent / "__init__.py").write_text("")
    (baked / "__init__.py").write_text("")
    (baked / "send_k8s_failure_alert.py").write_text(
        "raise RuntimeError('stale baked sender')\n"
    )
    environment = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join((str(scripts), str(baked.parent.parent))),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json, k8s.failure_logging.send_k8s_failure_alert as sender; "
            "print(json.dumps(sender.__file__))",
        ],
        cwd=scripts,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    assert (
        Path(json.loads(result.stdout))
        == scripts / "k8s/failure_logging/send_k8s_failure_alert.py"
    )
    stale = subprocess.run(
        [sys.executable, "-c", "import k8s.failure_logging.send_k8s_failure_alert"],
        cwd=baked.parent.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert stale.returncode != 0
    assert "stale baked sender" in stale.stderr
    patch = yaml.safe_load(
        (ROOT / "ingestion/sorter/ihv-sort-unsorted-nightly.logging.patch.yaml").read_text()
    )
    patch_sender = patch["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    assert patch_sender["workingDir"] == container["workingDir"]
    assert patch_sender["env"][:3] == container["env"][:3]
    assert (
        'export PYTHONPATH="/work/repo${PYTHONPATH:+:${PYTHONPATH}}"' in container["args"][0]
    )


def test_archive_consumers_share_one_runtime_pin() -> None:
    """Every managed consumer that sends no failure alert uses one runtime digest."""
    import re

    from k8s.images.update_failure_runtime_image import DIRECTORIES, IMAGE_REPOSITORY

    def sends_no_alert(document) -> bool:
        return any(
            entry.get("name") == "SEND_FAILURE_ALERTS" and entry.get("value") == "0"
            for pod in _pod_specs(document)
            for container in pod.get("initContainers", []) + pod["containers"]
            for entry in container.get("env", [])
        )

    pattern = re.compile(re.escape(IMAGE_REPOSITORY) + r"@sha256:[0-9a-f]{64}")
    pins = set()
    for directory in DIRECTORIES:
        for path in (ROOT / directory).glob("*.yaml"):
            for document in yaml.safe_load_all(path.read_text()):
                name = (document or {}).get("metadata", {}).get("name")
                if name not in SENDER_CRONJOBS and sends_no_alert(document):
                    pins.update(pattern.findall(yaml.safe_dump(document)))
    assert len(pins) == 1, sorted(pins)
