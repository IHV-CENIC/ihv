"""A rerun with a finer mesh, and a rerun that starts at products from an earlier upload."""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import batch_retries
from ingestion.odm.direct.batch_process_job import build_direct_odm_job, odm_mesh_size
from ingestion.odm.direct.batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.odm.direct.metadata_job import ORIENTATION_PREFLIGHT_VERSION
from ingestion.odm.direct.workspace_reuse import restore_container
from ingestion.odm.runner import advance_direct_odm_batch
from tests.support.direct_odm_batch_runner_test_support import (
    BatchApiDouble,
    ready_sorted_metadata_report,
)
from tests.support.direct_odm_job_test_support import direct_odm_entry
from tests.support.direct_odm_rerun_test_support import (
    SET,
    SOURCE_ID,
    add_rerun,
    manifest_entries,
    write_manifest,
)
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable
from tests.support.sorted_odm_pipeline_test_support import m3m_file_rows

NAMESPACE = "ihv-cenic"
REUSED = f"{SOURCE_ID}-pose-1224"
REUSE = f"{SOURCE_ID}-mesh-0101"
UPLOAD = f"s3:ihv-cenic/{SET}/derivatives/odm-pose-1224/derivatives/odm/"


def _odm_args(job: dict[str, Any]) -> list[str]:
    """Return the arguments of the first ODM command of a processor Job."""
    script = pod_spec_of(job)["containers"][0]["args"][0]
    command = script[script.index("python3 run.py ") :].replace("\\\n", " ")
    return shlex.split(command[: command.index("--project-path")])


def _mesh_size_arg(job: dict[str, Any]) -> str:
    """Return the ``--mesh-size`` value of the first ODM command of a processor Job."""
    args = _odm_args(job)
    return args[args.index("--mesh-size") + 1]


def test_the_mesh_size_of_an_entry_reaches_its_odm_command() -> None:
    """An entry without ``odm_mesh_size`` gets 1,000,000 vertices, else it gets its own."""
    plain = build_direct_odm_job(direct_odm_entry(), batch_id="b")
    coarse = build_direct_odm_job(
        direct_odm_entry() | {"odm_mesh_size": 200_000}, batch_id="b"
    )

    assert _mesh_size_arg(plain) == "1000000"
    assert _mesh_size_arg(coarse) == "200000"


@pytest.mark.parametrize("value", [0, -5, True, "1000000", 1e6])
def test_a_mesh_size_must_be_a_positive_integer(value: object) -> None:
    """A mesh size that ODM would refuse or read wrongly stops before any Job."""
    with pytest.raises(ValueError, match="odm_mesh_size must be a positive integer"):
        odm_mesh_size({"odm_mesh_size": value})


def _manifest_with_completed_run(tmp_path: Path, **fields: Any) -> Path:
    """Write a manifest with the source set and one completed pose rerun of it.

    Args:
        tmp_path: Test folder.
        **fields: Fields that replace those of the completed rerun.

    Returns:
        Path of the manifest.
    """
    manifest = write_manifest(tmp_path)
    add_rerun(
        tmp_path,
        manifest,
        run_token="pose-1224",
        overrides={"pose_recipe": "on", "heading_offset": 2.0},
    )
    data = json.loads(manifest.read_text())
    for entry in data["candidates"]:
        if entry["dataset_id"] == REUSED:
            entry["execution"] = {
                "state": "completed",
                "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
            }
            entry.update(fields)
    manifest.write_text(json.dumps(data))
    return manifest


def test_a_reuse_takes_the_pose_choices_and_the_upload_of_the_reused_run(
    tmp_path: Path,
) -> None:
    """The rerun keeps its own set and mesh size, and takes the poses of the reused run."""
    manifest = _manifest_with_completed_run(tmp_path)

    add_rerun(
        tmp_path,
        manifest,
        run_token="mesh-0101",
        overrides={"reuse_workspace_of": REUSED, "odm_mesh_size": 1_000_000},
    )

    entries = manifest_entries(manifest)
    entry = entries[REUSE]
    assert entry["reuse_workspace_of"] == REUSED
    assert entry["reuse_workspace_uri"] == UPLOAD
    assert (entry["pose_recipe"], entry["heading_offset"]) == ("on", 2.0)
    assert entry["workspace_mode"] == "cephfs_staged"
    assert entry["odm_mesh_size"] == 1_000_000
    assert entry["set_prefix"] == entries[REUSED]["set_prefix"]
    assert entry["execution"] == {"state": "queued", "report_paths": {}}


@pytest.mark.parametrize(
    ("fields", "overrides", "message"),
    [
        ({}, {"reuse_workspace_of": "unknown-run"}, "needs one entry to reuse"),
        ({}, {"reuse_workspace_of": " "}, "must name a run"),
        ({"execution": {"state": "failed"}}, {}, "must be completed"),
        ({"rerun_of": "another-set"}, {}, "run of the same set"),
        (
            {"execution": {"state": "completed", "odm_metadata_orientation_version": "v2"}},
            {},
            "older metadata preflight",
        ),
        ({"set_prefix": "IHV/SORTED/BLOCKS/H4/old"}, {}, "set changed since.*set_prefix"),
        ({}, {"heading_offset": 3.0}, "keeps the pose choices.*heading_offset"),
        ({}, {"workspace_mode": "node_local"}, "runs as cephfs_staged"),
    ],
)
def test_a_reuse_that_does_not_fit_the_reused_run_writes_nothing(
    tmp_path: Path, fields: dict[str, Any], overrides: dict[str, Any], message: str
) -> None:
    """A reuse needs a completed run of the same photos, with the current metadata records."""
    manifest = _manifest_with_completed_run(tmp_path, **fields)
    before = manifest.read_text()

    with pytest.raises(ValueError, match=message):
        add_rerun(
            tmp_path,
            manifest,
            run_token="mesh-0101",
            overrides={"reuse_workspace_of": REUSED} | overrides,
        )

    assert manifest.read_text() == before


def _reuse_entry(tmp_path: Path) -> dict[str, Any]:
    """Return the reuse entry that ``add`` writes."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    manifest = _manifest_with_completed_run(tmp_path)
    add_rerun(
        tmp_path,
        manifest,
        run_token="mesh-0101",
        overrides={"reuse_workspace_of": REUSED, "odm_mesh_size": 1_000_000},
    )
    return manifest_entries(manifest)[REUSE]


def test_the_download_job_of_a_reuse_restores_the_workspace_after_the_photos(
    tmp_path: Path,
) -> None:
    """The photos download in an init container, then the restore copies the reused upload."""
    job = build_direct_odm_transfer_job(
        _reuse_entry(tmp_path), stage="source-download", batch_id="b"
    )

    pod = pod_spec_of(job)
    assert pod["initContainers"][-1]["name"] == "download"
    (restore,) = pod["containers"]
    assert restore["name"] == "restore"
    script = restore["args"][0]
    assert f"rclone copy {UPLOAD} " in script
    for excluded in ("/images/**", "/odm_orthophoto/**", "/odm_texturing_25d/**"):
        assert f"--exclude '{excluded}'" in script
    assert "--exclude '/opensfm/undistorted/openmvs/depthmaps/**'" in script


def _workspace_folder(root: Path, dataset_id: str) -> Path:
    """Return the workspace folder of a dataset below a test root."""
    from common.values.text_values import identifier_slug

    return root / "workspace" / f"odm-{identifier_slug(dataset_id)}"


def _run_restore(
    tmp_path: Path, entry: dict[str, Any], upload: Path
) -> subprocess.CompletedProcess[str]:
    """Run the restore script of ``entry`` with a fake rclone that copies ``upload``.

    The script runs below ``tmp_path`` in place of ``/workspace``, after its rclone setup.
    """
    full = restore_container(entry)["args"][0]
    script = full[full.index("set -eu\nW=") :].replace("/workspace/", f"{tmp_path}/workspace/")
    script = script.replace(" --config /config/rclone/rclone.conf", "")
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    write_executable(
        bin_folder / "rclone",
        f'#!/bin/sh\ncp -R {shlex.quote(str(upload))}/. "$3"\n',
    )
    return subprocess.run(
        ["/bin/sh", "-c", script],
        capture_output=True,
        text=True,
        env={"PATH": f"{bin_folder}:/usr/bin:/bin"},
        check=False,
    )


def _upload(tmp_path: Path, first_image: str) -> Path:
    """Write the upload of a reused run, with an NVM whose first image is ``first_image``."""
    old = _workspace_folder(tmp_path, REUSED)
    upload = tmp_path / "upload"
    for name, text in {
        "images.json": "[]",
        "odm_sparse.sha256": "",
        "odm_filterpoints/point_cloud.ply": "ply",
        "opensfm/undistorted/images/a_MS_G.TIF.tif": "",
        "opensfm/undistorted/reconstruction.nvm": f"NVM_V3\n\n1\n{first_image} 1 0 0 0 0\n",
        "opensfm/image_list.txt": f"{old}/images/a_MS_G.TIF\n{old}/images/b_MS_G.TIF\n",
    }.items():
        path = upload / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return upload


def test_the_restore_moves_the_image_list_to_the_new_workspace(tmp_path: Path) -> None:
    """The restore rewrites the old workspace path of the image list, and checks the inputs."""
    entry = _reuse_entry(tmp_path / "manifest")
    workspace = _workspace_folder(tmp_path, entry["dataset_id"])
    (workspace / "images").mkdir(parents=True)

    result = _run_restore(tmp_path, entry, _upload(tmp_path, "images/a_MS_G.TIF.tif"))

    assert result.returncode == 0, result.stderr
    old = _workspace_folder(tmp_path, REUSED)
    # macOS wc pads its count with spaces, and busybox wc does not.
    assert f"restored from {old}: 1 undistorted" in " ".join(result.stdout.split())
    assert (workspace / "opensfm/image_list.txt").read_text().splitlines() == [
        f"{workspace}/images/a_MS_G.TIF",
        f"{workspace}/images/b_MS_G.TIF",
    ]


def test_the_restore_refuses_an_nvm_with_absolute_image_paths(tmp_path: Path) -> None:
    """Texturing would read the photos of the old workspace, so the restore stops."""
    entry = _reuse_entry(tmp_path / "manifest")
    (_workspace_folder(tmp_path, entry["dataset_id"]) / "images").mkdir(parents=True)

    result = _run_restore(tmp_path, entry, _upload(tmp_path, "/workspace/old/a_MS_G.TIF.tif"))

    assert result.returncode == 1
    assert "absolute image path" in result.stderr


def _staged_reuse_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[dict[str, Any], BatchApiDouble, Path]:
    """Approve one staged set, submit its download, and make it a reuse of an earlier run.

    Returns:
        The runner arguments, the Kubernetes double, and the approval manifest path.
    """
    report = ready_sorted_metadata_report()
    sets = [
        s
        for s in report["set_validation"]["sets"]
        if s["asset_class"] == "drone_multispectral"
    ]
    files = []
    for record in sets:
        record.update(workspace_mode="cephfs_staged", file_count=1384 * 5 + 4)
        files += m3m_file_rows(str(record["relative_set_path"]), 1384)
    report["set_validation"]["sets"] = sets
    report["files"] = files
    metadata_path = tmp_path / "sorted-media-metadata-report.json"
    metadata_path.write_text(json.dumps(report), encoding="utf-8")
    manifest_path = tmp_path / "direct-odm-batch-approval.json"
    api = BatchApiDouble()
    monkeypatch.setattr(
        "ingestion.odm.direct.batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    args: dict[str, Any] = {
        "metadata_report_path": metadata_path,
        "approval_manifest_path": manifest_path,
        "report_root": tmp_path,
        "approved_by": "operator@example.com",
        "create_approval": True,
        "submit": True,
        "store_kind": "local",
        "store_root": tmp_path / "catalog",
        "batch_api": api,
    }
    advance_direct_odm_batch(**args)
    args["create_approval"] = False
    data = json.loads(manifest_path.read_text())
    (entry,) = data["candidates"]
    entry.update(
        reuse_workspace_of="earlier-run",
        reuse_workspace_uri="s3:ihv-cenic/earlier/derivatives/odm/",
        odm_mesh_size=200_000,
    )
    manifest_path.write_text(json.dumps(data))
    return args, api, manifest_path


def _finish(api: BatchApiDouble, prefix: str, state: str) -> None:
    """Set every created Job whose name starts with ``prefix`` to ``state``."""
    for job in api.created:
        if job["metadata"]["name"].startswith(prefix):
            api.states[(NAMESPACE, job["metadata"]["name"])] = state


def _execution(manifest_path: Path) -> dict[str, Any]:
    """Return the execution record of the only candidate."""
    (candidate,) = json.loads(manifest_path.read_text(encoding="utf-8"))["candidates"]
    return candidate["execution"]


def test_a_reuse_skips_the_metadata_job_and_runs_only_the_products_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the restore, the products Job with the entry's mesh size runs, then the upload."""
    args, api, manifest_path = _staged_reuse_batch(tmp_path, monkeypatch)
    _finish(api, "map-download-", "succeeded")

    advance_direct_odm_batch(**args)

    names = [job["metadata"]["name"] for job in api.created]
    assert not any(name.startswith("map-odm-metadata-") for name in names)
    execution = _execution(manifest_path)
    assert execution["state"] == "odm_submitted"
    assert execution["odm_stage"] == "products"
    assert execution["odm_metadata_reused_from"] == "earlier-run"
    assert execution["odm_metadata_orientation_version"] == ORIENTATION_PREFLIGHT_VERSION
    products = api.created[-1]
    assert products["metadata"]["labels"]["ihv.cenic/odm-stage"] == "products"
    assert _mesh_size_arg(products) == "200000"
    assert "--rerun-from odm_meshing" in pod_spec_of(products)["containers"][0]["args"][0]

    _finish(api, "map-odm-products-", "succeeded")
    advance_direct_odm_batch(**args)

    execution = _execution(manifest_path)
    assert execution["state"] == "workspace_upload_submitted"
    assert execution["odm_stages_completed"] == ["products"]


def test_a_failed_products_stage_of_a_reuse_retries_without_a_metadata_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The retry resumes products on the kept workspace, with no metadata Job to check."""
    args, api, manifest_path = _staged_reuse_batch(tmp_path, monkeypatch)
    _finish(api, "map-download-", "succeeded")
    advance_direct_odm_batch(**args)
    _finish(api, "map-odm-products-", "failed")
    advance_direct_odm_batch(**args)
    assert _execution(manifest_path)["state"] == "failed"
    dataset_id = json.loads(manifest_path.read_text())["candidates"][0]["dataset_id"]

    result = batch_retries.retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="products-0101",
        reason="products stage failed",
        batch_api=api,
        retried_at="2027-01-01T20:00:00Z",
    )

    retry = api.created[-1]
    assert result["state"] == "odm_submitted"
    assert retry["metadata"]["labels"]["ihv.cenic/odm-stage"] == "products"
    assert _execution(manifest_path)["odm_stage"] == "products"
