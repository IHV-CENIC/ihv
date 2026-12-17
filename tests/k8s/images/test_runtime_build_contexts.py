"""Exercise canonical image context staging without upload or cluster mutation."""

import os
import shlex
import shutil
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import pytest
from k8s.images.native_image_catalog import load_native_image_catalog

from k8s.images import image_push_pipeline as pipeline
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize(
    "image_key,copy_target,payload_relative",
    [
        ("auth", "better_auth", "./map/better_auth/notes.DS_Store.txt"),
        ("dagster", "dagster", "./ingestion/dagster/notes.DS_Store.txt"),
    ],
)
def test_runtime_context_excludes_changing_finder_metadata(
    tmp_path, monkeypatch, image_key, copy_target, payload_relative
):
    """Finder state must not enter published contexts or alter their content identity."""

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    real_cp = shutil.which("cp")
    assert real_cp
    copier = bin_dir / "cp"
    write_executable(
        copier,
        f"#!{sys.executable}\n"
        "import os,subprocess,sys\n"
        "from pathlib import Path, PurePosixPath\n"
        f"subprocess.run([{real_cp!r},*sys.argv[1:]],check=True)\n"
        "target=Path(sys.argv[-1])\n"
        "if target.is_dir() and target.name==os.environ['FINDER_TEST_TARGET']:\n"
        " for folder in (target,target.parent,target.parent.parent):\n"
        "  (folder/'.DS_Store').write_text(os.environ['FINDER_TEST_CONTENT'])\n"
        " (target/'notes.DS_Store.txt').write_text(os.environ['PAYLOAD_TEST_CONTENT'])\n",
    )
    kubectl = bin_dir / "kubectl"
    write_executable(kubectl, "#!/bin/sh\necho 'Unexpected cluster call' >&2\nexit 99\n")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("FINDER_TEST_TARGET", copy_target)
    monkeypatch.setenv("FINDER_TEST_CONTENT", "first Finder state")
    monkeypatch.setenv("PAYLOAD_TEST_CONTENT", "real build input")
    root = Path(__file__).resolve().parents[3]
    first = tmp_path / "first.tgz"
    first_digest = pipeline.prepare(root, pipeline.IMAGES[image_key], first).inputs_sha256
    with tarfile.open(first) as archive:
        assert not any(Path(name).name == ".DS_Store" for name in archive.getnames())
        source = archive.extractfile(payload_relative)
        assert source is not None and source.read() == b"real build input"
    monkeypatch.setenv("FINDER_TEST_CONTENT", "different Finder state")
    assert (
        first_digest
        == pipeline.prepare(
            root, pipeline.IMAGES[image_key], tmp_path / "second.tgz"
        ).inputs_sha256
    )
    monkeypatch.setenv("PAYLOAD_TEST_CONTENT", "changed build input")
    assert (
        first_digest
        != pipeline.prepare(
            root, pipeline.IMAGES[image_key], tmp_path / "changed.tgz"
        ).inputs_sha256
    )


# GPU notebook images hold only their Dockerfile and the payload that it copies.
NOTEBOOK_CONTEXTS = {
    "yolo-notebook": (
        "dev/install/constraints/yolo.txt",
        "notebooks/images/yolo-jupyterhub-requirements.txt",
        "notebooks/workflows/ultralytics_yolov8_quickstart_workflow.ipynb",
        "notebooks/workflows/yolo_training_inference_workflow.ipynb",
        "notebooks/workflows/yolov8_custom_object_detection_workflow.ipynb",
        "notebooks/workflows/yolo26_vineyard_semantic_workflow.ipynb",
        "notebooks/generators/vineyard_semantic_dataset.py",
    ),
    "sam3-notebook": (
        "dev/install/constraints/sam3.txt",
        "notebooks/images/sam3-jupyterhub-requirements.txt",
    ),
    "nerfstudio-notebook": (),
}


# The runtime builder keeps its own staging for each component here instead of a catalog list.
OWN_STAGING_COMPONENTS = frozenset({"auth"})


def _export_context(
    tmp_path: Path, builder: str, **settings: str
) -> tuple[Path, dict[str, str]]:
    """Run one real builder in BUILD_CONTEXT_OUTPUT mode, with a kubectl that must not run.

    Returns:
        The exported archive and the environment, so a caller can run the builder again.
    """
    executable = tmp_path / "bin" / "kubectl"
    executable.parent.mkdir()
    write_executable(executable, "#!/bin/sh\necho 'Unexpected cluster call' >&2\nexit 99\n")
    archive = tmp_path / "context.tgz"
    env = {
        **os.environ,
        **settings,
        "BUILD_CONTEXT_OUTPUT": str(archive),
        "PATH": str(executable.parent) + os.pathsep + os.environ["PATH"],
    }
    result = subprocess.run(["bash", builder], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return archive, env


def _assert_copy_sources_staged(
    dockerfile: str, dockerfile_text: str, names: set[str]
) -> None:
    """Fail when a COPY in the Dockerfile has no input in the staged context names."""
    for line in dockerfile_text.replace("\\\n", " ").splitlines():
        if not line.startswith("COPY "):
            continue
        tokens = shlex.split(line)[1:]
        if any(token.startswith("--from=") for token in tokens):
            continue
        sources = [token for token in tokens[:-1] if not token.startswith("--")]
        for source_path in sources:
            pattern = source_path.removeprefix("./").rstrip("/")
            assert any(
                PurePosixPath(name).full_match(pattern, case_sensitive=True) for name in names
            ), (dockerfile, source_path, "COPY has no staged input")


@pytest.mark.parametrize(
    "component,dockerfile,required",
    [
        (
            "cvat-postgres",
            "vision/k8s/Dockerfile.postgres-replica",
            "vision/k8s/Dockerfile.postgres-replica",
        ),
        (
            "postgres-tls",
            "map/k8s/Dockerfile.postgres-tls",
            "map/postgres/postgres_tls_service.py",
        ),
        (
            "timescaledb-spilo",
            "sensors/influxdb/runtime/Dockerfile.timescaledb-spilo",
            "sensors/influxdb/runtime/timescaledb-patroni-run.sh",
        ),
        (
            "gitlab-runner",
            "k8s/ci/Dockerfile.gitlab-runner",
            "k8s/ci/runner_postrenderer/scripts/entrypoint",
        ),
        (
            "sensor",
            "ingestion/sensors/k8s/Dockerfile.sensor-ingestion",
            "k8s/runtime/incluster_runtime.py",
        ),
        (
            "sensor-notebook",
            "notebooks/images/Dockerfile.sensor-jupyterhub",
            "notebooks/sensor-notebooks/influx-sensor-export.ipynb",
        ),
        (
            "yolo-notebook",
            "notebooks/images/Dockerfile.yolo-jupyterhub",
            "notebooks/generators/vineyard_semantic_dataset.py",
        ),
        (
            "sam3-notebook",
            "notebooks/images/Dockerfile.sam3-jupyterhub",
            "notebooks/images/Dockerfile.sam3-jupyterhub",
        ),
        (
            "nerfstudio-notebook",
            "notebooks/images/Dockerfile.nerfstudio-jupyterhub",
            "notebooks/images/Dockerfile.nerfstudio-jupyterhub",
        ),
        (
            "failure-runtime",
            "k8s/images/Dockerfile.failure-runtime",
            "k8s/failure_logging/run_with_python_failure_logging.py",
        ),
        pytest.param(
            "failure-runtime",
            "k8s/images/Dockerfile.failure-runtime",
            "sensors/chirpstack/chirpstack_archive_deadman.py",
            id="failure-runtime-extras",
        ),
        ("api", "map/k8s/Dockerfile.field-capture", "map/field_capture/api/app.py"),
        ("stt", "map/k8s/Dockerfile.field-capture-stt", "map/field_capture/api/app.py"),
        (
            "sensor-reconciliation",
            "sensors/reconciliation/k8s/Dockerfile.reconciliation",
            "sensors/reconciliation/sensor_store_reconciliation_job.py",
        ),
        ("collectors", "sensors/k8s/Dockerfile.collectors", "sensors/purpleair/sync.py"),
        (
            "alert-audit-backup",
            "storage/recovery/protection/Dockerfile.alert-audit-backup",
            "runtime/storage/recovery/protection/alert_audit_backup.py",
        ),
        (
            "influx-public-api",
            "sensors/influxdb/public_api/Dockerfile",
            "sensors/data/device_block_map.json",
        ),
        (
            "s3-mirror",
            "storage/k8s/Dockerfile.s3-mirror",
            "storage/recovery/mirror/shared_media_mirror.py",
        ),
        (
            "operations",
            "k8s/images/Dockerfile.operations",
            "ingestion/dagster/health/run_pod_health_cli.py",
        ),
        (
            "influx-runtime",
            "sensors/influxdb/runtime/Dockerfile.python",
            "sensors/influxdb/runtime/watchdog.py",
        ),
        (
            "dagster",
            "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
            "ingestion/dagster/dagster_defs.py",
        ),
        (
            "sorter",
            "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
            "ingestion/sorter/scan/discovery_policy.py",
        ),
        pytest.param(
            "sorter",
            "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
            "k8s/alerting/send_failure_alert.py",
            id="sorter-failure-logging",
        ),
    ],
)
def test_context_only_stages_runtime_payload(tmp_path, component, dockerfile, required):
    """The real builder must stage each relocated payload before any network operation."""

    builder = (
        "ingestion/deploy/dagster/build_dagster_image_in_k8s.sh"
        if component == "dagster"
        else "k8s/images/build_support_image_in_k8s.sh"
        if component == "sorter"
        else "k8s/images/build_runtime_image_in_k8s.sh"
    )
    archive, env = _export_context(
        tmp_path, builder, FIELD_CAPTURE_COMPONENT=component, DOCKERFILE=dockerfile
    )
    with tarfile.open(archive) as bundle:
        names = {name.removeprefix("./") for name in bundle.getnames()}
        assert {dockerfile, required} <= names
        member = bundle.extractfile("./" + dockerfile)
        assert member is not None
        source = member.read().decode()
        _assert_copy_sources_staged(dockerfile, source, names)
        if component in {"sorter", "dagster"}:
            helper = bundle.extractfile("./common/io/subprocess_helpers.py")
            assert helper is not None
            assert helper.read() == Path("common/io/subprocess_helpers.py").read_bytes()
        if component == "sorter":
            assert {
                "common/values/geographic_distance.py",
                "common/values/summary_values.py",
            } <= names
        if component == "dagster":
            assert {
                "ingestion/kubernetes/kubectl_batch_api.py",
                "common/io/kubectl.py",
            } <= names
            assert not any(name.startswith("mcp/") for name in names)
        if component == "sensor-reconciliation":
            files = {
                member.name.removeprefix("./")
                for member in bundle.getmembers()
                if member.isfile()
            }
            (row,) = [
                entry
                for entry in load_native_image_catalog()
                if entry.component == "sensor-reconciliation"
            ]
            assert row.sources_file is not None
            listed = Path(row.sources_file).read_text(encoding="utf-8").split()
            assert files == {dockerfile, *listed}
            parity = "sensors/reconciliation/sensor-store-parity.json"
            # The image makes the report readable for its non-root user, whatever mode the
            # checkout copy has.
            assert f"RUN chmod a+r /workspace/{parity}" in source
            report_file = bundle.extractfile("./" + parity)
            assert report_file is not None
            assert report_file.read() == Path(parity).read_bytes()
        if component == "sensor":
            assert "ingestion/sensors/main.py" in names
            assert "ingestion/sensors/sensors/main.py" not in names
        if component == "sensor-notebook":
            assert f"COPY {required} /opt/ihv/{required}" in source
            assert "common/io/file_hashes.py" in names
            staged_hashes = bundle.extractfile("./common/io/file_hashes.py")
            assert staged_hashes is not None
            assert staged_hashes.read() == Path("common/io/file_hashes.py").read_bytes()
        if component in NOTEBOOK_CONTEXTS:
            files = {
                member.name.removeprefix("./")
                for member in bundle.getmembers()
                if member.isfile()
            }
            assert files == {dockerfile, *NOTEBOOK_CONTEXTS[component]}
        if component == "operations":
            assert "ingestion/dagster/health/application_health.py" in names
            for path in (
                "map/scripts/pgstac_migrate.py",
                "k8s/nodes/cluster_node_exclusions.py",
                "map/postgres/writer_guard/common.sh",
                "map/postgres/writer_guard/probe.sh",
                "map/postgres/writer_guard/start.sh",
                "ingestion/odm/direct/big_sets_tick.py",
                "sensors/thingsboard/k8s/native/zookeeper/start-node.sh",
                "storage/scripts/regional_reports/copy_regional_s3_reports.sh",
                "storage/scripts/regional_reports/resume_regional_s3_report_copy.sh",
                "storage/scripts/regional_reports/copy_regional_s3_report_batch.sh",
                "splat/scripts/run_nerfstudio_standalone.sh",
                "splat/images/splat-trainer/nerfstudio_command_helpers.sh",
                "vision/cvat/database_scripts/clickhouse/setup",
                "vision/cvat/database_scripts/redis-start/start-master",
                "vision/cvat/database_scripts/redis-health/ping_readiness_local",
                "vision/cvat/database_scripts/LICENSE",
                "vision/cvat/database_scripts/NOTICE",
                "notebooks/hub_chart_scripts/jupyterhub_config",
                "notebooks/hub_chart_scripts/z2jh",
                "notebooks/hub_chart_scripts/LICENSE",
                "notebooks/hub_chart_scripts/NOTICE",
            ):
                packaged = bundle.extractfile("./" + path)
                assert packaged is not None
                assert packaged.read() == Path(path).read_bytes()
        if component in {"failure-runtime", "s3-mirror"}:
            wrapper = "k8s/failure_logging/run_with_python_failure_logging.py"
            archive_member = bundle.getmember("./failure-logging.pyz")
            assert archive_member.mode == 0o644
            archive_file = bundle.extractfile(archive_member)
            helper_file = bundle.extractfile("./" + wrapper)
            assert archive_file is not None and helper_file is not None
            with ZipFile(BytesIO(archive_file.read())) as package:
                assert package.read(wrapper) == helper_file.read()
                assert {name.split("/")[0] for name in package.namelist()} <= {
                    "__main__.py",
                    "common",
                    "k8s",
                }
        if component == "s3-mirror":
            assert "COPY failure-logging.pyz /opt/ihv/failure-logging.pyz" in source
        if component == "influx-runtime":
            assert {
                "sensors/influxdb/sensor_notebook_sources.py",
                "sensors/influxdb/runtime/active_field_sources.py",
                "sensors/influxdb/runtime/field_freshness.py",
            } <= names
            assert "COPY sensors/influxdb/sensor_notebook_sources.py /app/" in source
        assert not any("__pycache__" in name or ".secret." in name for name in names)
    if component in {"sorter", "sensor-reconciliation", "dagster", "sensor-notebook"}:
        payload = tmp_path / "payload"
        with tarfile.open(archive) as bundle:
            bundle.extractall(payload, filter="data")
        imported = subprocess.run(
            [
                sys.executable,
                "-c",
                "import "
                + ", ".join(
                    {
                        "dagster": ("ingestion.review.actions.copy_requests",),
                        "sorter": ("ingestion.sorter.sort_unsorted_media_by_block",),
                        "sensor-reconciliation": (
                            "sensors.reconciliation.sensor_store_reconciliation_job",
                            "ingestion.sensors.backfill_influx",
                        ),
                        "sensor-notebook": ("sensors.influxdb.sensor_csv_analysis_cache",),
                    }[component]
                ),
            ],
            cwd=payload,
            env={
                **os.environ,
                "PYTHONPATH": str(payload),
            },
            capture_output=True,
            text=True,
        )
        assert imported.returncode == 0, imported.stderr
        if component == "dagster":
            help_result = subprocess.run(
                [sys.executable, "-m", "ingestion.odm.direct.retry_batch", "--help"],
                cwd=payload,
                env={
                    **os.environ,
                    "PYTHONPATH": str(payload),
                },
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert help_result.returncode == 0, help_result.stderr
            assert "--retry-token" in help_result.stdout
    previous = archive.read_bytes()
    repeated = subprocess.run(["bash", builder], env=env, capture_output=True, text=True)
    assert repeated.returncode != 0
    assert archive.read_bytes() == previous


@pytest.mark.parametrize(
    "entry",
    [
        entry
        for entry in load_native_image_catalog()
        if entry.family == "cvat" and entry.component != "semantic-frontend"
    ],
    ids=lambda entry: entry.component,
)
def test_cvat_context_stages_every_copy_source(tmp_path, entry):
    """Each CVAT source list gives the real builder every input its Dockerfile copies.

    The semantic-frontend context is left out, because it downloads the upstream CVAT source.
    """
    archive, _ = _export_context(
        tmp_path,
        "vision/scripts/build_cvat_runtime_image_in_k8s.sh",
        CVAT_COMPONENT=entry.component,
    )
    with tarfile.open(archive) as bundle:
        names = {name.removeprefix("./") for name in bundle.getnames()}
        member = bundle.extractfile("./" + entry.dockerfile)
        assert member is not None
        _assert_copy_sources_staged(entry.dockerfile, member.read().decode(), names)


@pytest.mark.parametrize(
    "entry",
    [
        entry
        for entry in load_native_image_catalog()
        if entry.family == "runtime"
        and entry.sources_file is None
        and entry.component not in OWN_STAGING_COMPONENTS
    ],
    ids=lambda entry: entry.component,
)
def test_a_component_without_a_source_list_stages_only_its_dockerfile(tmp_path, entry):
    """A runtime row without a list stages only its Dockerfile."""
    archive, _ = _export_context(
        tmp_path,
        "k8s/images/build_runtime_image_in_k8s.sh",
        FIELD_CAPTURE_COMPONENT=entry.component,
    )
    with tarfile.open(archive) as bundle:
        files = {
            member.name.removeprefix("./") for member in bundle.getmembers() if member.isfile()
        }
    assert files == {entry.dockerfile}


def test_every_builder_archive_leaves_out_macos_metadata():
    """A context archived on a Mac must match the CI archive of the same inputs.

    On a Mac, plain ``tar`` adds an AppleDouble ``._*`` entry for each staged file with
    extended attributes. On December 12 a local sorter plan had 9 extra entries and a different
    input hash than CI for that reason.
    """
    root = Path(__file__).resolve().parents[3]
    builders = subprocess.run(
        ["git", "-C", str(root), "ls-files", "*build*image*in_k8s.sh"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    common = "k8s/images/k8s_image_build_common.sh"
    archive_lines = [
        (builder, line.strip())
        for builder in (*builders, common)
        for line in (root / builder).read_text().splitlines()
        if "tar " in line and "-czf" in line
    ]
    # The staging builders pack through the shared k8s_image_pack_context.
    assert common in {builder for builder, _ in archive_lines}
    packers = [b for b in builders if "k8s_image_pack_context" in (root / b).read_text()]
    assert len(packers) >= 5
    for builder, line in archive_lines:
        assert line.startswith("COPYFILE_DISABLE=1 tar "), builder
        assert "--exclude='._*'" in line, builder
        assert "--exclude='.DS_Store'" in line, builder
