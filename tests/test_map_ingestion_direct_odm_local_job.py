"""Local scratch lifecycle and durable upload failure regressions."""

import os
import hashlib
import shlex
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.direct_odm_batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.direct_odm_local_job import (
    _local_process_script,
    _local_upload_script,
    _persist_local_metadata_script,
    _upload_result_script,
    _upload_script,
    build_local_odm_diagnostic_job,
    build_local_odm_metadata_job,
    build_local_odm_job,
    local_retry_metadata_dir,
)
from ingestion.direct_odm_batch_transitions import advance_execution_state


def entry():
    """Return an approved native RGB source."""
    return {
        "dataset_id": "rgb-example",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 141,
        "total_size": 8 * 1024**3,
        "source_image_scope": "root_native_only",
    }


def test_local_processor_retains_the_standard_48_hour_deadline():
    """A local workspace must retain the documented processor time gate."""
    job = build_local_odm_job(entry(), batch_id="deadline")
    assert job["spec"]["activeDeadlineSeconds"] == 48 * 60 * 60


def test_local_job_rejects_exclusions_without_root_scope():
    """Local processing uses the same source-selection guard as shared scratch."""
    record = entry()
    del record["source_image_scope"]
    record["excluded_native_image_names"] = ["preview_F.JPG"]
    with pytest.raises(ValueError, match="require root_native_only download scope"):
        build_local_odm_job(record, batch_id="test")


def test_local_job_keeps_all_stages_on_one_disk():
    """Keep large source and output files local while persisting processor logs."""
    job = build_local_odm_job(entry(), batch_id="test")
    pod = job["spec"]["template"]["spec"]
    assert pod["volumes"][0] == {"name": "workspace", "emptyDir": {"sizeLimit": "80Gi"}}
    assert next(volume for volume in pod["volumes"] if volume["name"] == "diagnostics") == {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }
    download, process = pod["initContainers"]
    assert [download["name"], process["name"], pod["containers"][0]["name"]] == [
        "download",
        "process",
        "upload",
    ]
    assert "--max-depth 1" in download["args"][0]
    assert "-eq 141" in download["args"][0]
    assert "--feature-quality high" in process["args"][0]
    assert "--pc-quality high" in process["args"][0]
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in process["volumeMounts"]
    assert "/odm-diagnostics/local-process-logs/" in process["args"][0]
    for container in [download, process, *pod["containers"]]:
        assert container["resources"]["requests"]["ephemeral-storage"] == "80Gi"
        assert {"name": "workspace", "mountPath": "/workspace"} in container["volumeMounts"]


def test_local_metadata_preflight_uses_small_disk_and_shared_evidence():
    """Metadata parsing downloads fresh images and writes proof to the scratch claim."""

    job = build_local_odm_metadata_job(
        {**entry(), "workspace_mode": "node_local"},
        batch_id="orientation-retry-preflight",
        job_name="map-odm-metadata-rgb-example-retry-one",
    )
    pod = job["spec"]["template"]["spec"]
    assert pod["volumes"][0] == {"name": "workspace", "emptyDir": {"sizeLimit": "64Gi"}}
    assert pod["volumes"][-1]["persistentVolumeClaim"]["claimName"] == (
        DIRECT_ODM_SCRATCH_CLAIM
    )
    assert pod["initContainers"][0]["name"] == "download"
    metadata = pod["containers"][0]
    assert metadata["resources"]["requests"]["cpu"] == "2"
    assert metadata["resources"]["requests"]["ephemeral-storage"] == "64Gi"
    assert {"name": "metadata", "mountPath": "/odm-metadata"} in metadata["volumeMounts"]
    assert "odm-orientation-review.json" in metadata["args"][0]
    assert "odm-input-family-review.json" in metadata["args"][0]
    assert "odm-source-rtk-summary.json" in metadata["args"][0]


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_local_metadata_evidence_survives_orientation_rejection(tmp_path, processor_exit):
    """A failed pitch review still leaves its review file for an operator."""

    source = tmp_path / "source"
    source.mkdir()
    evidence = tmp_path / "evidence"
    names = (
        [
            "images.json",
            "odm-metadata-source-sha256.json",
            "odm-input-family-review.json",
            "odm-orientation-review.json",
            "odm-source-rtk-summary.json",
        ]
        if processor_exit == 0
        else ["odm-orientation-review.json"]
    )
    commands = [f"printf proof > {shlex.quote(str(source / name))}" for name in names]
    command = "\n".join([*commands, f"exit {processor_exit}"])
    script = _persist_local_metadata_script(command, str(source), str(evidence))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == processor_exit
    assert sorted(path.name for path in evidence.iterdir()) == sorted(names)


def test_local_workspace_override_reserves_each_stage_without_changing_processing():
    """An audited larger budget changes storage only, including the volume limit."""
    baseline = build_local_odm_job(entry(), batch_id="test")
    larger = build_local_odm_job({**entry(), "local_workspace_gib": 656}, batch_id="test")
    pod = larger["spec"]["template"]["spec"]
    assert pod["volumes"][0]["emptyDir"]["sizeLimit"] == "656Gi"
    pod["volumes"][0]["emptyDir"]["sizeLimit"] = "80Gi"
    for container in [*pod["initContainers"], *pod["containers"]]:
        for role in ("requests", "limits"):
            assert container["resources"][role]["ephemeral-storage"] == "656Gi"
            container["resources"][role]["ephemeral-storage"] = "80Gi"
    assert larger == baseline


def test_local_memory_override_changes_only_processor_reservation():
    """A targeted OOM retry retains its source and processing settings."""
    record = {**entry(), "file_count": 3485, "total_size": 35130097664}
    baseline = build_local_odm_job(record, batch_id="test")
    larger = build_local_odm_job({**record, "local_process_memory_gib": 512}, batch_id="test")
    baseline_pod = baseline["spec"]["template"]["spec"]
    pod = larger["spec"]["template"]["spec"]
    assert baseline_pod["initContainers"][1]["resources"]["limits"]["memory"] == "320Gi"
    for role in ("requests", "limits"):
        assert pod["initContainers"][1]["resources"][role]["memory"] == "512Gi"
        pod["initContainers"][1]["resources"][role]["memory"] = "320Gi"
    assert larger == baseline


@pytest.mark.parametrize("budget", [None, True, False, "512", 512.0, 0, -1, 319])
def test_local_memory_override_rejects_invalid_or_reduced_budgets(budget):
    """Explicit memory must be whole GiB and at least the selected profile."""
    record = {**entry(), "file_count": 3485, "total_size": 35130097664}
    with pytest.raises(ValueError, match="integer at least as large as the profile"):
        build_local_odm_job({**record, "local_process_memory_gib": budget}, batch_id="test")


def test_local_memory_override_respects_maximum_memory_profile():
    """A TiB profile cannot be reduced through the local memory override."""
    record = {**entry(), "odm_resource_profile": "maximum-memory"}
    with pytest.raises(ValueError, match="integer at least as large as the profile"):
        build_local_odm_job({**record, "local_process_memory_gib": 512}, batch_id="test")


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_local_process_streams_logs_and_retains_processor_exit(tmp_path, processor_exit):
    """The upload reads the true exit while shared logs survive local loss."""
    work = tmp_path / "work"
    work.mkdir()
    diagnostics = tmp_path / "diagnostics"
    command = f"printf 'ODM progress\\n'; exit {processor_exit}"
    script = _local_process_script(command, str(work), "", str(diagnostics))
    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0
    assert "ODM progress" in result.stdout
    assert (work / "local-process.log").read_text() == "ODM progress\n"
    assert (work / "local-process.exit").read_text() == f"{processor_exit}\n"
    shutil.rmtree(work)
    assert (diagnostics / "local-process.log").read_text() == "ODM progress\n"


def test_local_process_detects_log_write_failure(tmp_path):
    """A failed tee cannot turn a successful processor into a verified upload."""
    (tmp_path / "local-process.log").mkdir()
    script = _local_process_script("exit 0", str(tmp_path), "", str(tmp_path / "durable"))
    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0
    assert "Is a directory" in result.stderr
    assert (tmp_path / "local-process.exit").read_text() == "1\n"


def test_local_process_detects_durable_log_write_failure(tmp_path):
    """A shared-log failure prevents a successful processor from appearing successful."""
    diagnostics = tmp_path / "durable"
    diagnostics.mkdir()
    (diagnostics / "local-process.log").mkdir()
    script = _local_process_script("exit 0", str(tmp_path), "", str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert "Is a directory" in result.stderr
    assert (tmp_path / "local-process.exit").read_text() == "1\n"


def test_local_process_records_guard_failure(tmp_path):
    """A failed filesystem guard still streams diagnostics and starts the upload."""
    diagnostics = tmp_path / "durable"
    guard = "printf 'filesystem rejected\\n' >&2; exit 23\n"
    script = _local_process_script("exit 0", str(tmp_path), guard, str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert (tmp_path / "local-process.exit").read_text() == "23\n"
    assert (tmp_path / "local-process.log").read_text() == "filesystem rejected\n"
    assert (diagnostics / "local-process.log").read_text() == "filesystem rejected\n"


def test_local_process_records_diagnostics_setup_failure(tmp_path):
    """A failed shared directory setup still records a checkpointable exit."""
    diagnostics = tmp_path / "not-a-directory"
    diagnostics.write_text("occupied")
    script = _local_process_script("exit 0", str(tmp_path), "", str(diagnostics))

    result = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)

    assert result.returncode == 0
    assert (tmp_path / "local-process.exit").read_text() != "0\n"
    assert "not-a-directory" in (tmp_path / "local-process.log").read_text()


@pytest.mark.parametrize("budget", [None, True, False, "656", 656.0, 0, -1, 79])
def test_local_workspace_override_rejects_invalid_or_reduced_budgets(budget):
    """Explicit budgets must be whole GiB and cannot reduce the source-based default."""
    with pytest.raises(ValueError, match="integer at least as large as the default"):
        build_local_odm_job({**entry(), "local_workspace_gib": budget}, batch_id="test")


@pytest.mark.parametrize(
    "processor_exit,check_exit,check_stage,expected",
    [(0, 0, "all", 0), (7, 0, "all", 7), (0, 9, "all", 9), (0, 9, "bulk", 9)],
)
def test_upload_verifies_before_cleanup(
    tmp_path, processor_exit, check_exit, check_stage, expected
):
    """A failed processor or verification retains local files and fails the Job."""
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    executable.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
        'case " $* " in *" --files-from-raw "*) '
        'if [ "$CHECK_STAGE" = bulk ]; then exit 0; fi ;; esac\n'
        'if [ "$1" = check ]; then exit "$CHECK_EXIT"; fi\n'
    )
    executable.chmod(0o755)
    calls = tmp_path / "calls"
    script = _upload_script(str(work), "IHV/SORTED/example", "example").replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
            "CHECK_EXIT": str(check_exit),
            "CHECK_STAGE": check_stage,
        },
        check=False,
    )
    assert result.returncode == expected
    assert work.exists() == (expected != 0)
    lines = calls.read_text().splitlines()
    assert lines[0].startswith("copy ") and lines[1].startswith("check ")
    assert "s3:ihv-cenic/IHV/PUBLISHED/example/derivatives/" in lines[0]
    assert "IHV/SORTED/" not in lines[0]
    assert "--download" in lines[1]
    assert all("--exclude /images/**" in line or "--files-from-raw" in line for line in lines)
    if processor_exit == 0 and check_exit == 0:
        assert len(lines) == 4
        assert "--files-from-raw" in lines[0]
        assert "--exclude /images/**" in lines[2]
    assert ("odm-checkpoints" in lines[0]) == (processor_exit != 0)


@pytest.mark.parametrize("processor_exit", [0, 7])
def test_diagnostic_upload_stays_outside_public_derivatives(tmp_path, processor_exit):
    """A diagnostic result uses its own private prefix and keeps the failure status."""
    job = build_local_odm_diagnostic_job(
        {**entry(), "workspace_mode": "node_local"},
        job_name="map-odm-diagnostic-rgb-example",
        metadata_job_name="map-odm-metadata-rgb-example",
    )
    pod = job["spec"]["template"]["spec"]
    process = pod["initContainers"][1]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert "map-odm-metadata-rgb-example" in process["args"][0]
    assert job["metadata"]["labels"]["ihv.cenic/diagnostic"] == "true"

    work = tmp_path / "odm-rgb-example"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    executable.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n')
    executable.chmod(0o755)
    calls = tmp_path / "calls"
    script = (
        pod["containers"][0]["args"][0]
        .replace("/workspace/odm-rgb-example", str(work))
        .replace("/config/rclone", str(tmp_path / "config"))
        .replace("/odm-diagnostics", str(tmp_path / "diagnostics"))
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
        },
        check=False,
    )

    assert result.returncode == processor_exit
    assert work.exists() == (processor_exit != 0)
    lines = calls.read_text().splitlines()
    assert len(lines) == (2 if processor_exit else 4)
    assert all("s3:ihv-cenic/IHV_UPLOAD/_dagster_artifacts/" in line for line in lines)
    assert all("IHV/PUBLISHED/" not in line for line in lines)
    destination = "checkpoint/" if processor_exit else "output/"
    assert all(destination in line for line in lines)


def test_checkpoint_filter_keeps_nested_undistorted_images(tmp_path):
    """Exclude source images while retaining photos needed to resume texturing."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is not installed")
    root = tmp_path / "project"
    source = root / "images" / "source.TIF"
    cached = root / "opensfm" / "undistorted" / "images" / "source.TIF.tif"
    source.parent.mkdir(parents=True)
    cached.parent.mkdir(parents=True)
    source.write_bytes(b"raw")
    cached.write_bytes(b"undistorted")
    result = subprocess.run(
        [rclone, "lsf", "-R", "--files-only", str(root), "--exclude", "/images/**"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == ["opensfm/undistorted/images/source.TIF.tif"]


def test_bulk_upload_failure_retains_verified_orthomosaic_and_reviews(tmp_path):
    """A late transfer failure must leave the completed deliverables recoverable."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is not installed")
    work = tmp_path / "work with spaces"
    output = tmp_path / "remote-output"
    artifacts = {
        "odm_orthophoto/odm_orthophoto.tif": b"completed orthomosaic",
        "odm_report/stats.json": b'{"reconstructed_shots":456}',
        "odm_geometry_guard.json": b'{"status":"pass"}',
        "odm-selected-source-review.json": b'{"status":"pass"}',
    }
    for name, data in {**artifacts, "images/source.TIF": b"raw"}.items():
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (work / "local-process.exit").write_text("0\n")
    wrapper = tmp_path / "rclone"
    wrapper.write_text(
        '#!/bin/sh\ncase " $* " in\n'
        '  *" --files-from-raw "*) ;;\n'
        '  *) if [ "$1" = copy ]; then exit 19; fi ;;\nesac\n'
        f'exec {shlex.quote(rclone)} "$@"\n'
    )
    wrapper.chmod(0o755)
    script = _upload_result_script(str(work), str(output), str(tmp_path / "checkpoint"))
    result = subprocess.run(
        ["/bin/sh", "-c", script.replace("/config/rclone", str(tmp_path / "config"))],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 19, result.stderr
    assert work.is_dir()
    for name, data in artifacts.items():
        assert (output / name).read_bytes() == data
    receipt = (output / "odm-priority-artifacts.sha256").read_text()
    for name, data in artifacts.items():
        assert f"{hashlib.sha256(data).hexdigest()}  {name}\n" in receipt
    assert not (output / "images").exists()


@pytest.mark.parametrize(
    "processor_exit,stage,failures,check_exit,expected,attempts",
    [
        (0, "priority", 1, 5, 0, 2),
        (0, "bulk", 1, 5, 0, 2),
        (7, "bulk", 1, 5, 7, 2),
        (0, "priority", 5, 5, 5, 3),
        (0, "bulk", 5, 5, 5, 3),
        (0, "bulk", 5, 1, 1, 1),
        (0, "bulk", 5, 7, 7, 1),
        (0, "bulk", 5, 10, 10, 1),
        (0, "bulk", 5, 137, 137, 1),
    ],
)
def test_upload_retries_only_temporary_verification_failures(
    tmp_path, processor_exit, stage, failures, check_exit, expected, attempts
):
    """Temporary verification can recover without repeating copy or hiding failures."""
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    calls = tmp_path / "calls"
    sleeps = tmp_path / "sleeps"
    binary = tmp_path / "rclone"
    binary.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
        'stage=bulk\ncase " $* " in *" --files-from-raw "*) stage=priority;; esac\n'
        'if [ "$1" = check ] && [ "$stage" = "$FAIL_STAGE" ]; then\n'
        '  count=0; test ! -f "$COUNTER" || count=$(cat "$COUNTER")\n'
        '  count=$((count + 1)); printf "%s" "$count" > "$COUNTER"\n'
        '  if [ "$count" -le "$FAILURES" ]; then\n'
        '    printf "injected verification failure\\n" >&2; exit "$CHECK_EXIT"\n'
        "  fi\nfi\nexit 0\n"
    )
    binary.chmod(0o755)
    sleep = tmp_path / "sleep"
    sleep.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$SLEEPS"\n')
    sleep.chmod(0o755)
    diagnostics = tmp_path / "diagnostics"
    command = _upload_result_script(str(work), "output", "checkpoint")
    script = _local_upload_script(command, str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "CALLS": str(calls),
            "SLEEPS": str(sleeps),
            "COUNTER": str(tmp_path / "count"),
            "FAIL_STAGE": stage,
            "FAILURES": str(failures),
            "CHECK_EXIT": str(check_exit),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert work.exists() == (expected != 0)
    commands = calls.read_text().splitlines()
    failed_checks = [
        c
        for c in commands
        if c.startswith("check ") and ("--files-from-raw" in c) == (stage == "priority")
    ]
    assert len(failed_checks) == attempts
    copy_commands = [c for c in commands if c.startswith("copy ")]
    assert len(copy_commands) == (
        1 if processor_exit or stage == "priority" and expected else 2
    )
    for c in copy_commands:
        assert "--retries 3" in c and "--low-level-retries 5" in c
        assert "--retries-sleep 15s" in c
        assert "--ignore-existing" not in c and "--ignore-times" not in c
    assert all("--download" in c and "--one-way" in c for c in failed_checks)
    assert (sleeps.read_text().splitlines() if sleeps.exists() else []) == [
        str(15 * n) for n in range(1, attempts)
    ]
    log = (diagnostics / "local-upload.log").read_text()
    assert f"upload stage={stage} attempt=1 exit={check_exit}" in log
    assert (diagnostics / "local-upload.exit").read_text() == f"{expected}\n"
    assert (diagnostics / "local-upload-capture.exit").read_text() == "0\n"


@pytest.mark.parametrize("processor_exit,transfer_exit", [(0, 0), (0, 9), (7, 0)])
def test_upload_diagnostics_survive_local_workspace_cleanup(
    tmp_path, processor_exit, transfer_exit
):
    """Retain both uploader output channels and its actual exit on the shared claim."""
    job = build_local_odm_job(entry(), batch_id="capture", job_name="capture-upload")
    upload = job["spec"]["template"]["spec"]["containers"][0]
    work = tmp_path / "work"
    (work / "odm_orthophoto").mkdir(parents=True)
    (work / "odm_orthophoto/odm_orthophoto.tif").write_text("raster")
    (work / "local-process.exit").write_text(str(processor_exit))
    executable = tmp_path / "rclone"
    executable.write_text(
        '#!/bin/sh\nprintf "transfer stdout\\n"\nprintf "transfer stderr\\n" >&2\n'
        'exit "$TRANSFER_EXIT"\n'
    )
    executable.chmod(0o755)
    evidence = tmp_path / "evidence"
    script = (
        upload["args"][0]
        .replace("/workspace/odm-rgb-example", str(work))
        .replace("/config/rclone", str(tmp_path / "config"))
        .replace("/odm-diagnostics", str(evidence))
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
            "TRANSFER_EXIT": str(transfer_exit),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    expected = transfer_exit or processor_exit
    assert result.returncode == expected, result.stderr
    assert work.exists() == (expected != 0)
    diagnostics = evidence / "local-process-logs/capture-upload"
    assert "transfer stdout\n" in (diagnostics / "local-upload.log").read_text()
    assert "transfer stderr\n" in (diagnostics / "local-upload.log").read_text()
    assert (diagnostics / "local-upload.exit").read_text() == f"{expected}\n"
    assert "transfer stdout" in result.stdout and "transfer stderr" in result.stdout
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in upload["volumeMounts"]


@pytest.mark.parametrize("upload_exit", [0, 13])
def test_upload_log_failure_cannot_hide_actual_upload_status(tmp_path, upload_exit):
    """A failed logger must fail capture while preserving the uploader's own status."""
    diagnostics = tmp_path / "diagnostics"
    (diagnostics / "local-upload.log").mkdir(parents=True)
    command = f"printf 'upload progress\\n'; exit {upload_exit}"
    script = _local_upload_script(command, str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == (upload_exit or 1)
    assert (diagnostics / "local-upload.exit").read_text() == f"{upload_exit}\n"
    assert (diagnostics / "local-upload-capture.exit").read_text() == "1\n"


def test_upload_diagnostics_setup_failure_prevents_unlogged_transfer(tmp_path):
    """Do not start the transfer when its durable log directory cannot be created."""
    diagnostics = tmp_path / "not-a-directory"
    diagnostics.write_text("occupied")
    marker = tmp_path / "transfer-started"
    script = _local_upload_script(f"touch {shlex.quote(str(marker))}", str(diagnostics))
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode != 0
    assert not marker.exists()


@pytest.mark.parametrize("upload_exit", [0, 13])
@pytest.mark.parametrize("blocked", ["local-upload.exit", "local-upload-capture.exit"])
def test_upload_receipt_failure_preserves_upload_error(tmp_path, upload_exit, blocked):
    """Failed receipt writes cannot replace a transfer error or permit false success."""
    diagnostics = tmp_path / "diagnostics"
    (diagnostics / blocked).mkdir(parents=True)
    script = _local_upload_script(f"exit {upload_exit}", str(diagnostics)).replace(
        "/config/rclone", str(tmp_path / "config")
    )
    result = subprocess.run(
        ["/bin/sh", "-c", script], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == (upload_exit or 1)


@pytest.mark.parametrize("upload_exit", [0, 13])
def test_upload_fifo_cleanup_does_not_replace_captured_status(tmp_path, upload_exit):
    """Disposable FIFO cleanup cannot change the recorded upload outcome."""
    executable = tmp_path / "rm"
    executable.write_text("#!/bin/sh\nexit 8\n")
    executable.chmod(0o755)
    script = _local_upload_script(f"exit {upload_exit}", str(tmp_path / "diagnostics"))
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    result = subprocess.run(
        ["/bin/sh", "-c", script],
        env={**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == upload_exit


@pytest.mark.parametrize(
    "state,expected",
    [
        ("running", "local_odm_submitted"),
        ("succeeded", "workspace_upload_submitted"),
        ("failed", "failed"),
        (None, "failed"),
    ],
)
def test_local_transition_requires_verified_job_success(state, expected):
    """A local processor alone cannot release publication."""
    api = BatchApiDouble()
    api.states[("ihv-cenic", "local-test")] = state
    execution = {"state": "local_odm_submitted", "direct_odm_job_name": "local-test"}
    advance_execution_state(entry(), execution, {}, {}, context=SimpleNamespace(batch_api=api))
    assert execution["state"] == expected
    assert not api.created
    if state == "succeeded":
        assert execution["workspace_upload_job_name"] == "local-test"


@pytest.mark.parametrize("workspace_gib", [None, 656])
def test_local_retry_redownloads_without_a_ceph_workspace(tmp_path, workspace_gib):
    """A failed local Job receives a distinct local retry and checkpoint identity."""
    import json
    from ingestion.direct_odm_batch_retries import retry_failed_direct_odm_entry
    from ingestion.direct_odm_metadata_job import (
        ORIENTATION_PREFLIGHT_VERSION,
        odm_metadata_job_name,
    )

    candidate = {
        **entry(),
        "workspace_mode": "node_local",
        "execution": {
            "state": "failed",
            "direct_odm_job_name": "old-local",
            "odm_metadata_job_name": odm_metadata_job_name(entry()["dataset_id"]),
            "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
            "reason": "local_odm_job_failed",
        },
    }
    if workspace_gib is not None:
        candidate["local_workspace_gib"] = workspace_gib
    manifest = tmp_path / "approval.json"
    manifest.write_text(json.dumps({"candidates": [candidate]}))
    api = BatchApiDouble()
    api.states[("ihv-cenic", odm_metadata_job_name(candidate["dataset_id"]))] = "succeeded"
    result = retry_failed_direct_odm_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=candidate["dataset_id"],
        retry_token="retry1",
        reason="retry local source",
        batch_api=api,
    )
    assert result["state"] == "local_odm_submitted"
    pod = api.created[0]["spec"]["template"]["spec"]
    assert "emptyDir" in pod["volumes"][0]
    assert pod["volumes"][0]["emptyDir"]["sizeLimit"] == f"{workspace_gib or 80}Gi"
    for container in [*pod["initContainers"], *pod["containers"]]:
        assert container["resources"]["requests"]["ephemeral-storage"] == (
            f"{workspace_gib or 80}Gi"
        )
    assert result["job_name"] in pod["containers"][0]["args"][0]
    assert api.created[0]["metadata"]["labels"]["ihv.cenic/retry-of"] == "old-local"
    history = json.loads(manifest.read_text())["candidates"][0]["execution"]["retry_history"]
    assert history[-1]["reused_cephfs_workspace"] is False


def test_legacy_local_retry_reads_only_its_token_preflight(tmp_path):
    """A prior generic metadata cache cannot satisfy a legacy local retry."""

    import json
    from ingestion.direct_odm_batch_retries import retry_failed_direct_odm_entry
    from ingestion.direct_odm_metadata_job import odm_retry_metadata_job_name

    candidate = {
        **entry(),
        "workspace_mode": "node_local",
        "execution": {"state": "failed", "direct_odm_job_name": "old-local"},
    }
    manifest = tmp_path / "approval.json"
    manifest.write_text(json.dumps({"candidates": [candidate]}))
    metadata_name = odm_retry_metadata_job_name(candidate["dataset_id"], "review-one")
    api = BatchApiDouble()
    api.states[("ihv-cenic", metadata_name)] = "succeeded"

    retry_failed_direct_odm_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=candidate["dataset_id"],
        retry_token="review-one",
        reason="fresh orientation review passed",
        batch_api=api,
    )

    pod = api.created[0]["spec"]["template"]["spec"]
    download, process = pod["initContainers"]
    assert "python3" not in download["args"][0]
    assert not any(mount["name"] == "metadata" for mount in download["volumeMounts"])
    assert (
        local_retry_metadata_dir(candidate["dataset_id"], metadata_name)
        in (process["args"][0])
    )
    assert "odm-metadata-source-sha256.json" in process["args"][0]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in process["volumeMounts"]
    assert next(volume for volume in pod["volumes"] if volume["name"] == "diagnostics") == {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


def test_native_exclusions_remove_only_named_downloaded_previews(tmp_path):
    """Exact reviewed exclusions preserve native images and cannot escape the workspace."""
    record = entry()
    record["file_count"] = 1
    record["excluded_native_image_names"] = ["preview_F.JPG"]
    job = build_local_odm_job(record, batch_id="test")
    script = job["spec"]["template"]["spec"]["initContainers"][0]["args"][0]
    start = script.index("test -f ")
    script = script[start:].replace("/workspace/odm-rgb-example", str(tmp_path))
    images = tmp_path / "images"
    images.mkdir()
    (images / "preview_F.JPG").write_text("preview")
    (images / "native_D.JPG").write_text("native")
    subprocess.run(["sh", "-ec", script], check=True)
    assert sorted(p.name for p in images.iterdir()) == ["native_D.JPG"]
    record["excluded_native_image_names"] = ["../outside.JPG"]
    with pytest.raises(ValueError, match="basenames"):
        build_local_odm_job(record, batch_id="test")
