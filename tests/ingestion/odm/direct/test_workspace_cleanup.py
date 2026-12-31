"""Tests of the claim workspace cleanup after a direct-ODM entry is complete."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct import batch_publication, workspace_cleanup
from ingestion.odm.direct.batch_entry import (
    DirectOdmBatchEntryContext,
    advance_direct_odm_batch_entry,
)
from ingestion.odm.direct.batch_transfer_jobs import (
    build_direct_odm_transfer_job,
    direct_odm_workspace_output,
)
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.direct_odm_job_test_support import direct_odm_entry, stage_node_affinity
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable

NAMESPACE = "ihv-cenic"
FOLDER = "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002"

# A stand-in for rclone check. FAKE_CHECK picks the result: match, differ, missing, or error.
FAKE_RCLONE = r"""#!/bin/sh
while [ "$#" -gt 0 ]; do
  case "$1" in
    --missing-on-dst) missing=$2; shift ;;
    --differ) differ=$2; shift ;;
  esac
  shift
done
case "$FAKE_CHECK" in
  match) exit 0 ;;
  differ) echo report.txt > "$differ"; exit 1 ;;
  missing) echo report.txt > "$missing"; exit 1 ;;
  error) exit 2 ;;
esac
"""
# BSD stat on macOS has no -c, so the tests give the busybox form of the rclone image.
FAKE_STAT = r"""#!/bin/sh
shift 2
for file in "$@"; do wc -c < "$file"; done
"""


def _claim_entry(**changes: object) -> dict[str, Any]:
    """Return a completed multispectral entry on the claim."""
    return direct_odm_entry() | {"workspace_mode": "cephfs_staged"} | changes


class _Claim:
    """One scratch root with a workspace and fake tools, to run the cleanup script."""

    def __init__(self, root: Path) -> None:
        """Make the root, the fake rclone and stat, and the paths of the script."""
        self.root = root.resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, text in (("rclone", FAKE_RCLONE), ("stat", FAKE_STAT)):
            write_executable(self.bin / name, text)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.folder = self.workspace / "odm-set-a"
        self.log = self.root / "termination-log"

    def fill(self) -> None:
        """Write source images and two output files, as after ODM and the upload."""
        (self.folder / "images").mkdir(parents=True)
        (self.folder / "images" / "a.tif").write_text("img")
        (self.folder / "odm_orthophoto").mkdir()
        (self.folder / "odm_orthophoto" / "odm_orthophoto.tif").write_text("ortho-bytes")
        (self.folder / "report.txt").write_text("report")

    def run(self, check: str = "match", folder: Path | None = None) -> int:
        """Run the cleanup script with the fake tools and return its exit code."""
        script = workspace_cleanup.cleanup_script(
            str(folder or self.folder), "s3:ihv-cenic/x/"
        )
        # Replace only the fixed paths of the script. In CI, pytest makes tmp_path under /tmp/,
        # so a bare "/tmp/" would also match the folder and the termination log.
        script = script.replace(workspace_cleanup.TERMINATION_LOG, str(self.log))
        for name in ("missing-on-s3", "other-size"):
            script = script.replace(f"=/tmp/{name}", f"={self.root}/{name}")
        env = os.environ | {"PATH": f"{self.bin}:{os.environ['PATH']}", "FAKE_CHECK": check}
        done = subprocess.run(["/bin/sh", "-c", "set -eu\n" + script], env=env, text=True)
        return done.returncode

    def message(self) -> dict[str, Any]:
        """Return the JSON termination message of the script."""
        return json.loads(self.log.read_text())


def test_the_cleanup_script_removes_a_workspace_that_matches_its_upload(
    tmp_path: Path,
) -> None:
    """Every output file is in S3 at its size, so the folder goes and the record says so."""
    claim = _Claim(tmp_path)
    claim.fill()
    assert claim.run() == 0
    assert not claim.folder.exists()
    message = claim.message()
    assert message["folder"] == str(claim.folder)
    assert (message["bytes"], message["files"], message["checked_files"]) == (20, 3, 2)
    assert message["removed_at"].endswith("Z")


@pytest.mark.parametrize(("check", "code"), [("differ", 3), ("missing", 3), ("error", 1)])
def test_a_workspace_that_does_not_match_its_upload_stays(
    tmp_path: Path, check: str, code: int
) -> None:
    """A file of another size or missing in S3 exits 3. Another rclone error exits 1."""
    claim = _Claim(tmp_path)
    claim.fill()
    assert claim.run(check) == code
    assert (claim.folder / "report.txt").is_file()
    assert not claim.log.exists()


def test_a_workspace_with_no_output_file_stays(tmp_path: Path) -> None:
    """A folder with only source images has nothing in S3 to compare, so it stays."""
    claim = _Claim(tmp_path)
    (claim.folder / "images").mkdir(parents=True)
    (claim.folder / "images" / "a.tif").write_text("img")
    assert claim.run() == workspace_cleanup.MISMATCH_EXIT
    assert claim.folder.is_dir()


def test_the_cleanup_script_refuses_links_and_other_paths(tmp_path: Path) -> None:
    """A link, a path that resolves elsewhere, or a file exits 4 and removes nothing."""
    claim = _Claim(tmp_path)
    target = claim.root / "elsewhere" / "odm-set-a"
    target.mkdir(parents=True)
    (target / "keep.txt").write_text("keep")
    claim.folder.symlink_to(target)
    assert claim.run() == workspace_cleanup.REFUSED_EXIT
    assert (target / "keep.txt").is_file()

    linked_root = claim.root / "linked-workspace"
    linked_root.symlink_to(target.parent)
    assert claim.run(folder=linked_root / "odm-set-a") == workspace_cleanup.REFUSED_EXIT
    assert (target / "keep.txt").is_file()

    claim.folder.unlink()
    claim.folder.symlink_to(claim.root / "gone")
    assert claim.run() == workspace_cleanup.REFUSED_EXIT
    assert claim.folder.is_symlink()
    assert not claim.log.exists()

    claim.folder.unlink()
    claim.folder.write_text("not a folder")
    assert claim.run() == workspace_cleanup.REFUSED_EXIT
    assert claim.folder.is_file()


def test_an_absent_workspace_is_recorded_as_absent(tmp_path: Path) -> None:
    """A folder that an earlier upload removed gives an absent record, not a failure."""
    claim = _Claim(tmp_path)
    assert claim.run() == 0
    assert claim.message() == {"folder": str(claim.folder), "absent": True}


@pytest.mark.parametrize(
    "folder",
    [
        "/data/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        "/workspace/../etc/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        "/workspace/sub/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        "/workspace/odm-another-set",
        "/workspace/",
        "/workspace",
    ],
)
def test_a_folder_outside_the_root_or_of_another_entry_is_refused(folder: str) -> None:
    """Only the workspace of the entry, directly under the scratch root, passes."""
    with pytest.raises(ValueError, match="refused workspace folder"):
        workspace_cleanup.checked_workspace_folder(folder, _claim_entry())
    assert workspace_cleanup.checked_workspace_folder(FOLDER, _claim_entry()) == FOLDER


def test_node_local_entries_have_no_claim_workspace() -> None:
    """A node-local workspace goes with its Pod, so it gets no cleanup Job or record."""
    entry = direct_odm_entry() | {"workspace_mode": "node_local"}
    with pytest.raises(ValueError, match="no claim workspace"):
        workspace_cleanup.build_workspace_cleanup_job(entry, batch_id="b")
    execution: dict[str, Any] = {"state": "completed"}
    workspace_cleanup.plan_workspace_cleanup(entry, execution)
    assert "workspace_cleanup" not in execution


def test_the_cleanup_job_is_small_reads_s3_and_keeps_its_exit_codes() -> None:
    """One CPU, 2 GiB, the West claim, the upload prefix, and no S3 write or delete."""
    entry = _claim_entry()
    job = workspace_cleanup.build_workspace_cleanup_job(entry, batch_id="cleanup-test")
    pod = pod_spec_of(job)
    (container,) = pod["containers"]
    script = container["args"][0]
    assert job["metadata"]["name"].startswith("map-cleanup-")
    assert job["metadata"]["labels"]["ihv.cenic/stage"] == "workspace-cleanup"
    assert container["resources"]["requests"]["cpu"] == "1"
    assert container["resources"]["limits"]["memory"] == "2Gi"
    assert container["terminationMessagePath"] == "/dev/termination-log"
    assert {"name": "workspace", "mountPath": "/workspace"} in container["volumeMounts"]
    assert pod["restartPolicy"] == "Never"
    assert pod["affinity"]["nodeAffinity"] == stage_node_affinity(west_required=True)
    assert {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch-west-v1"},
    } in pod["volumes"]
    rule = job["spec"]["podFailurePolicy"]["rules"][1]
    assert rule["action"] == "FailJob"
    assert rule["onExitCodes"] == {
        "containerName": "cleanup",
        "operator": "In",
        "values": [3, 4],
    }
    output = direct_odm_workspace_output(entry)
    assert f'rclone check "$folder" {output} --one-way --size-only' in script
    upload = build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="b")
    assert f"'{output}'" in pod_spec_of(upload)["containers"][0]["args"][0]
    for word in (
        "rclone copy",
        "rclone sync",
        "rclone move",
        "rclone delete",
        "purge",
        "deletefile",
    ):
        assert word not in script
    assert f"folder={FOLDER}\n" in script


def test_a_rerun_entry_checks_its_own_run_folder_before_the_removal() -> None:
    """The upload and the check of a rerun entry use its run folder, not the published set."""
    entry = _claim_entry(rerun_of="published-map", run_token="second")
    output = direct_odm_workspace_output(entry)
    assert output.endswith("/derivatives/odm-second/derivatives/odm/")
    assert output != direct_odm_workspace_output(_claim_entry())
    job = workspace_cleanup.build_workspace_cleanup_job(entry, batch_id="cleanup-test")
    assert f"{output} --one-way --size-only" in pod_spec_of(job)["containers"][0]["args"][0]
    upload = build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="b")
    assert f"'{output}'" in pod_spec_of(upload)["containers"][0]["args"][0]


def _completed(entry: dict[str, Any]) -> dict[str, Any]:
    """Plan the cleanup of a completed entry and return its execution record."""
    execution: dict[str, Any] = {"state": "completed", "report_paths": {}}
    entry["execution"] = execution
    workspace_cleanup.plan_workspace_cleanup(entry, execution)
    return execution


def _advance(entry: dict[str, Any], api: BatchApiDouble, *, submit: bool = True) -> None:
    """Run one cleanup step of a completed entry."""
    workspace_cleanup.advance_workspace_cleanup(
        entry, entry["execution"], batch_id="cleanup-test", submit=submit, batch_api=api
    )


def _fail(api: BatchApiDouble, code: int | None) -> None:
    """Fail the last created Job, with the exit code that its failure policy kept."""
    name = api.created[-1]["metadata"]["name"]
    api.states[(NAMESPACE, name)] = "failed"
    if code is not None:
        api.conditions[(NAMESPACE, name)] = [
            {
                "type": "Failed",
                "status": "True",
                "reason": "PodFailurePolicy",
                "message": f"Container cleanup for pod {NAMESPACE}/{name}-q2x7v failed with "
                f"exit code {code} matching FailJob rule at index 1",
            }
        ]


def test_a_completed_entry_removes_its_workspace_and_records_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pending, then a submitted Job, then a removal record with folder, bytes, and time."""
    entry = _claim_entry()
    execution = _completed(entry)
    assert execution["workspace_cleanup"] == {
        "state": "pending",
        "folder": FOLDER,
        "attempts": 0,
    }
    api = BatchApiDouble()

    _advance(entry, api, submit=False)
    assert api.created == []
    _advance(entry, api)
    (job,) = api.created
    api.states[(NAMESPACE, job["metadata"]["name"])] = "running"
    assert execution["workspace_cleanup"]["state"] == "submitted"
    assert execution["workspace_cleanup_job_name"] == job["metadata"]["name"]
    _advance(entry, api)
    assert execution["workspace_cleanup"]["state"] == "submitted"

    message = {
        "folder": FOLDER,
        "bytes": 812_345_678,
        "files": 4_211,
        "checked_files": 1_034,
        "removed_at": "2026-12-24T08:10:00Z",
    }
    monkeypatch.setattr(workspace_cleanup, "cleanup_message", lambda api, identity: message)
    api.states[(NAMESPACE, job["metadata"]["name"])] = "succeeded"
    _advance(entry, api)
    assert execution["workspace_cleanup"] == {
        "state": "removed",
        "folder": FOLDER,
        "attempts": 1,
        "bytes": 812_345_678,
        "files": 4_211,
        "checked_files": 1_034,
        "removed_at": "2026-12-24T08:10:00Z",
    }
    assert execution["state"] == "completed"


def test_a_lost_termination_message_still_records_the_removal() -> None:
    """The Job succeeded only after the removal, so the record keeps the time it saw that."""
    entry = _claim_entry()
    execution = _completed(entry)
    api = BatchApiDouble()
    _advance(entry, api)
    api.states[(NAMESPACE, api.created[-1]["metadata"]["name"])] = "succeeded"
    _advance(entry, api)
    record = execution["workspace_cleanup"]
    assert record["state"] == "removed"
    assert "observed_at" in record
    assert "bytes" not in record


@pytest.mark.parametrize("keep", [True, "yes", None])
def test_keep_workspace_keeps_the_folder(keep: object) -> None:
    """``keep_workspace`` with any value but false keeps the folder and submits no Job."""
    entry = _claim_entry(keep_workspace=keep)
    execution = _completed(entry)
    assert execution["workspace_cleanup"] == {"state": "kept", "reason": "keep_workspace"}
    api = BatchApiDouble()
    assert not workspace_cleanup.cleanup_in_progress(execution)
    assert api.created == []


def test_keep_workspace_set_after_completion_stops_a_pending_cleanup() -> None:
    """A pending cleanup reads the opt-out again before it submits the Job."""
    entry = _claim_entry()
    execution = _completed(entry)
    entry["keep_workspace"] = True
    api = BatchApiDouble()
    _advance(entry, api)
    assert execution["workspace_cleanup"] == {"state": "kept", "reason": "keep_workspace"}
    assert api.created == []


def test_an_upload_that_does_not_match_keeps_the_folder_and_flags_the_entry() -> None:
    """Exit 3 keeps the folder for review and marks the execution."""
    entry = _claim_entry()
    execution = _completed(entry)
    api = BatchApiDouble()
    _advance(entry, api)
    _fail(api, workspace_cleanup.MISMATCH_EXIT)
    _advance(entry, api)
    assert execution["workspace_cleanup"]["state"] == "kept"
    assert execution["workspace_cleanup"]["reason"] == "upload_mismatch"
    assert execution["workspace_upload_mismatch"] is True
    _advance(entry, api)
    assert len(api.created) == 1


def test_a_refused_folder_is_kept_without_a_retry() -> None:
    """Exit 4 keeps the folder and records the refusal."""
    entry = _claim_entry()
    execution = _completed(entry)
    api = BatchApiDouble()
    _advance(entry, api)
    _fail(api, workspace_cleanup.REFUSED_EXIT)
    _advance(entry, api)
    assert execution["workspace_cleanup"]["reason"] == "folder_refused"
    assert "workspace_upload_mismatch" not in execution


def test_another_failure_retries_twice_and_then_keeps_the_folder() -> None:
    """A failure without a kept exit code, such as an rclone error, gets three attempts.

    Each attempt has its own Job name, so a new attempt never adopts the failed Job.
    """
    entry = _claim_entry()
    execution = _completed(entry)
    api = BatchApiDouble()
    for _ in range(3):
        _advance(entry, api)
        assert execution["workspace_cleanup"]["state"] == "submitted"
        _fail(api, None)
        _advance(entry, api)
    assert execution["workspace_cleanup"]["state"] == "failed"
    assert execution["workspace_cleanup"]["reason"] == "cleanup_job_failed"
    assert execution["workspace_cleanup"]["attempts"] == 3
    names = [job["metadata"]["name"] for job in api.created]
    assert len(set(names)) == 3
    assert all(len(name) <= 63 for name in names)


def test_a_missing_cleanup_job_goes_back_to_pending() -> None:
    """A Job that Kubernetes removed before the tick saw it runs again."""
    entry = _claim_entry()
    execution = _completed(entry)
    api = BatchApiDouble()
    _advance(entry, api)
    api.states.clear()
    _advance(entry, api)
    assert execution["workspace_cleanup"]["state"] == "pending"


def _context(api: BatchApiDouble, tmp_path: Path) -> DirectOdmBatchEntryContext:
    """Return the batch context of one tick."""
    return DirectOdmBatchEntryContext(
        metadata={},
        report_directory=tmp_path,
        batch_id="cleanup-test",
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        titiler_url="https://titiler.invalid",
        batch_api=api,
    )


def test_the_batch_tick_advances_the_cleanup_of_a_completed_entry(tmp_path: Path) -> None:
    """A completed entry stays completed while its cleanup Job runs."""
    entry = _claim_entry()
    _completed(entry)
    api = BatchApiDouble()
    result = advance_direct_odm_batch_entry(entry, context=_context(api, tmp_path))
    assert result["state"] == "completed"
    assert api.created[-1]["metadata"]["name"].startswith("map-cleanup-")


@pytest.mark.parametrize("state", ["failed", "completed"])
def test_an_entry_without_a_planned_cleanup_submits_nothing(
    state: str, tmp_path: Path
) -> None:
    """A failed entry keeps its workspace for a resume. An old completed entry has no plan."""
    entry = _claim_entry(execution={"state": state, "report_paths": {}})
    api = BatchApiDouble()
    assert advance_direct_odm_batch_entry(entry, context=_context(api, tmp_path)) == {
        "dataset_id": entry["dataset_id"],
        "state": state,
    }
    assert api.created == []


@pytest.mark.parametrize(
    ("final", "planned"), [("completed", True), ("awaiting_public_cog", False)]
)
def test_only_a_registered_product_plans_the_cleanup(
    monkeypatch: pytest.MonkeyPatch, final: str, planned: bool
) -> None:
    """The cleanup waits for the verified public COG and the catalog record."""

    def register(transition: Any) -> dict[str, str]:
        transition.execution["state"] = final
        return {"dataset_id": transition.entry["dataset_id"], "state": final}

    monkeypatch.setattr(batch_publication._registration, "register_publication", register)
    entry = _claim_entry()
    execution: dict[str, Any] = {"state": "awaiting_public_cog", "report_paths": {}}
    transition = batch_publication.DirectOdmTransition(
        entry=entry,
        execution=execution,
        plan={},
        product={},
        context=None,  # type: ignore[arg-type]
    )
    batch_publication.advance_publication_state(transition)
    assert ("workspace_cleanup" in execution) is planned
