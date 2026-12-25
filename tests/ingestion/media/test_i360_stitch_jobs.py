"""Tests for I360 Media SDK stitch Kubernetes Job rendering."""

from __future__ import annotations

import json
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pytest

import ingestion.media.i360_stitch_runner as i360_stitch_runner
import ingestion.media.i360_stitch_transfer_jobs as i360_stitch_transfer_jobs
from ingestion.commands.cli import main as ingestion_main
from ingestion.media.i360_stitch_job_support import (
    I360_STITCH_JOB_NAMESPACE,
    I360_STITCH_SCRATCH_CLAIM,
)
from ingestion.media.i360_stitch_process_job import (
    build_i360_stitch_process_job,
    i360_stitch_process_job_name,
)
from ingestion.media.i360_stitch_transfer_jobs import (
    build_i360_stitch_transfer_job,
    i360_stitch_transfer_job_name,
)
from ingestion.media.i360_stitch_runner import build_i360_stitch_kubernetes_list
from tests.support.direct_odm_job_test_support import stage_node_affinity
from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import pod_spec_of


PROCESS_IMAGE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
    "ihv-map-i360-media-sdk@sha256:"
    "1111111111111111111111111111111111111111111111111111111111111111"
)


def test_i360_stitch_jobs_split_transfers_from_media_sdk_processing() -> None:
    """Only the Media SDK stage reserves heavy resources; transfers stay small."""

    jobs = _render_direct_stage_jobs(
        _i360_job(),
        batch_id="20260726-i360-stitch",
        process_image=PROCESS_IMAGE,
    )

    download, process, publish = jobs
    assert [job["metadata"]["namespace"] for job in jobs] == [
        I360_STITCH_JOB_NAMESPACE,
        I360_STITCH_JOB_NAMESPACE,
        I360_STITCH_JOB_NAMESPACE,
    ]
    assert [job["metadata"]["labels"]["ihv.cenic/stage"] for job in jobs] == [
        "source-download",
        "media-sdk-stitch",
        "publish",
    ]
    assert [job["metadata"]["labels"]["ihv.cenic/resource-profile"] for job in jobs] == [
        "transfer",
        "media-sdk",
        "transfer",
    ]
    assert [pod_spec_of(job)["volumes"][0] for job in jobs] == [
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": I360_STITCH_SCRATCH_CLAIM},
        },
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": I360_STITCH_SCRATCH_CLAIM},
        },
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": I360_STITCH_SCRATCH_CLAIM},
        },
    ]

    downloader = pod_spec_of(download)["containers"][0]
    stitcher = pod_spec_of(process)["containers"][0]
    publisher = pod_spec_of(publish)["containers"][0]
    assert downloader["resources"]["requests"] == {
        "cpu": "2",
        "memory": "8Gi",
        "ephemeral-storage": "10Gi",
    }
    assert stitcher["resources"]["requests"] == {
        "cpu": "16",
        "memory": "96Gi",
        "ephemeral-storage": "20Gi",
        "nvidia.com/gpu": "1",
    }
    assert stitcher["resources"]["limits"]["nvidia.com/gpu"] == "1"
    assert pod_spec_of(process)["nodeSelector"] == {
        "feature.node.kubernetes.io/pci-10de.present": "true",
        "kubernetes.io/os": "linux",
    }
    assert pod_spec_of(process)["tolerations"] == [
        {"effect": "NoSchedule", "key": "nvidia.com/gpu", "operator": "Exists"}
    ]
    assert "nvidia.com/gpu" not in downloader["resources"]["requests"]
    assert "nvidia.com/gpu" not in publisher["resources"]["requests"]
    assert publisher["resources"]["requests"] == {
        "cpu": "1",
        "memory": "2Gi",
        "ephemeral-storage": "2Gi",
    }
    assert stitcher["image"] == PROCESS_IMAGE
    for container in (downloader, publisher):
        assert_pinned(container["image"], "docker.io/rclone/rclone", r"1\.\d+\.\d+")
    assert "rclone copy" not in stitcher["args"][0]
    assert "--filter '+ *.insv'" in downloader["args"][0]
    assert "--filter '- derivatives/**'" in downloader["args"][0]
    assert "rclone lsl" in publisher["args"][0]
    assert "metadata/stabilized.validation.json" in publisher["args"][0]


def test_i360_stitch_process_script_uses_media_sdk_contract_and_validates_metadata() -> None:
    """The process script maps to MediaSDK APIs and rejects unvalidated output."""

    process = _render_direct_stage_jobs(
        _i360_job(),
        batch_id="sdk-contract",
        process_image=PROCESS_IMAGE,
    )[1]
    script = pod_spec_of(process)["containers"][0]["args"][0]

    assert "ihv-i360-media-sdk-stitch" in script
    assert "source-groups.tsv" in script
    assert "stitch_input_args+=(--input" in script
    assert "--stitch-type aiflow" in script
    assert "--enable-flowstate" in script
    assert "--encoding h265" in script
    assert "--output-bitrate source" in script
    assert "--output-size auto" in script
    assert "--software-encode" in script
    assert "--software-decode" in script
    assert "--projection" not in script
    assert "--preserve-metadata" not in script
    assert "--quality" not in script
    assert "ffmpeg -nostdin -hide_banner -y -f concat" in script
    assert "-map 0 -c copy" in script
    assert "ingestion.media.i360_metadata_attachment build" in script
    assert "--stabilization" in script
    assert '"-XMP-dc:Description<=${attachment_path}"' in script
    assert "ingestion.media.i360_metadata_attachment verify" in script
    assert "python3 -m ingestion.media.i360_stitch_validation" in script
    assert "i360_metadata_attachment_codec" not in script


def test_i360_stitch_job_names_are_bounded_and_stage_distinct() -> None:
    """Generated names fit Kubernetes limits and remain distinct per stage."""

    dataset_id = "i360-2026-01-07-vid-022-with-a-very-long-stitching-dataset-name"
    names = {
        i360_stitch_transfer_job_name(dataset_id, stage="source-download"),
        i360_stitch_process_job_name(dataset_id),
        i360_stitch_transfer_job_name(dataset_id, stage="publish"),
    }

    assert len(names) == 3
    assert all(len(name) <= 63 for name in names)

    unsupported_stage: Any = "archive"
    with pytest.raises(ValueError, match="unsupported I360 transfer stage: archive"):
        i360_stitch_transfer_job_name(dataset_id, stage=unsupported_stage)


def test_i360_stitch_jobs_use_batch_isolated_names_and_selected_sources() -> None:
    """A retry gets a fresh workspace and can limit the source transfer to one INSV."""

    entry = _i360_job() | {"source_files": ["VID_20250926_115010_00_004.insv"]}
    first = _render_direct_stage_jobs(
        entry,
        batch_id="i360-proof-one",
        process_image=PROCESS_IMAGE,
    )
    second = _render_direct_stage_jobs(
        entry,
        batch_id="i360-proof-two",
        process_image=PROCESS_IMAGE,
    )

    assert {job["metadata"]["name"] for job in first}.isdisjoint(
        {job["metadata"]["name"] for job in second}
    )
    first_download_script = pod_spec_of(first[0])["containers"][0]["args"][0]
    assert "--filter '+ /VID_20250926_115010_00_004.insv'" in first_download_script
    assert "--filter '+ *.insv'" not in first_download_script


def test_i360_selected_patterns_use_shared_download_lifecycle() -> None:
    """Retain exact-source selection while sharing reset, copy, and result verification."""

    source = Path(i360_stitch_transfer_jobs.__file__).read_text(encoding="utf-8")

    assert not hasattr(i360_stitch_transfer_jobs, "_selected_download_container")
    assert "def _selected_download_container" not in source
    assert "def _download_script" not in source
    assert source.count("build_rclone_source_download_script(") == 1


def test_i360_stitch_jobs_can_pin_transfer_stages_without_constraining_gpu() -> None:
    """A temporary CephFS node issue can avoid only the non-GPU stages."""

    jobs = _render_direct_stage_jobs(
        _i360_job(),
        batch_id="transfer-node",
        process_image=PROCESS_IMAGE,
        transfer_node="hcc-nrp-shor-c5905.unl.edu",
    )

    assert pod_spec_of(jobs[0])["nodeSelector"] == {
        "kubernetes.io/hostname": "hcc-nrp-shor-c5905.unl.edu",
        "kubernetes.io/os": "linux",
    }
    assert pod_spec_of(jobs[2])["nodeSelector"] == {
        "kubernetes.io/hostname": "hcc-nrp-shor-c5905.unl.edu",
        "kubernetes.io/os": "linux",
    }
    assert pod_spec_of(jobs[1])["nodeSelector"] == {
        "feature.node.kubernetes.io/pci-10de.present": "true",
        "kubernetes.io/os": "linux",
    }


def test_i360_stitch_jobs_can_use_an_isolated_scratch_claim() -> None:
    """A single proof can bypass a separately unhealthy workspace volume."""

    jobs = _render_direct_stage_jobs(
        _i360_job(),
        batch_id="isolated-scratch",
        process_image=PROCESS_IMAGE,
        scratch_claim="map-i360-recovery-scratch",
    )

    assert [pod_spec_of(job)["volumes"][0] for job in jobs] == [
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": "map-i360-recovery-scratch"},
        }
    ] * 3
    assert [pod_spec_of(job)["affinity"]["nodeAffinity"] for job in jobs] == [
        stage_node_affinity(west_required=False)
    ] * 3


def test_i360_stitch_stages_run_in_us_west_on_the_west_scratch_claim() -> None:
    """Each stage reads or writes the West scratch claim in bulk, so it must run in us-west.

    The stages also avoid the nodes of the ``dagster-runs`` exclusion profile, as the
    direct-ODM stages do.
    """

    jobs = _render_direct_stage_jobs(
        _i360_job(), batch_id="west-scratch", process_image=PROCESS_IMAGE
    )

    assert [pod_spec_of(job)["volumes"][0] for job in jobs] == [
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch-west-v1"},
        }
    ] * 3
    assert [pod_spec_of(job)["affinity"]["nodeAffinity"] for job in jobs] == [
        stage_node_affinity(west_required=True)
    ] * 3


def test_cli_i360_stitch_jobs_writes_kubernetes_list(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI writes directly applicable Kubernetes Jobs for I360 derivatives."""

    report_path = tmp_path / "derivatives.json"
    output_path = tmp_path / "i360-stitch-jobs.json"
    report_path.write_text(json.dumps(_derivative_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "i360-stitch-jobs",
                "--report",
                str(report_path),
                "--output",
                str(output_path),
                "--batch-id",
                "20260726-i360",
                "--process-image",
                PROCESS_IMAGE,
                "--scratch-claim",
                "map-i360-recovery-scratch",
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    manifest = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["summary"] == {
        "by_stage": {"media-sdk-stitch": 1, "publish": 1, "source-download": 1},
        "dataset_count": 1,
        "job_count": 3,
    }
    assert manifest["kind"] == "List"
    assert [item["kind"] for item in manifest["items"]] == ["Job", "Job", "Job"]
    assert {
        pod_spec_of(item)["volumes"][0]["persistentVolumeClaim"]["claimName"]
        for item in manifest["items"]
    } == {"map-i360-recovery-scratch"}


def test_i360_stitch_manifest_ignores_non_i360_derivatives() -> None:
    """Only MediaSDK-backed I360 panorama rows become stitch Jobs."""

    manifest = build_i360_stitch_kubernetes_list(
        _derivative_report(),
        batch_id="filter",
        process_image=PROCESS_IMAGE,
    )

    assert len(manifest["items"]) == 3


def test_i360_stitch_manifest_composes_direct_stage_owners() -> None:
    """Keep the retired aggregate renderer absent from production and imports."""

    source = Path(i360_stitch_runner.__file__).read_text(encoding="utf-8")

    assert find_spec("ingestion.i360_stitch_jobs") is None
    assert "from ingestion.media.i360_stitch_process_job import" in source
    assert "from ingestion.media.i360_stitch_transfer_jobs import" in source
    assert "i360_stitch_jobs import" not in source
    assert i360_stitch_transfer_jobs.__all__ == [
        "build_i360_stitch_transfer_job",
        "i360_stitch_transfer_job_name",
    ]
    for retired_name in (
        "build_i360_stitch_download_job",
        "build_i360_stitch_publish_job",
        "i360_stitch_download_job_name",
        "i360_stitch_publish_job_name",
    ):
        assert not hasattr(i360_stitch_transfer_jobs, retired_name)


def _render_direct_stage_jobs(
    entry: dict[str, object],
    *,
    batch_id: str,
    process_image: str,
    transfer_node: str | None = None,
    scratch_claim: str = I360_STITCH_SCRATCH_CLAIM,
) -> list[dict[str, object]]:
    """Build direct stage manifests for assertions that span the full pipeline."""

    return [
        build_i360_stitch_transfer_job(
            entry,
            stage="source-download",
            batch_id=batch_id,
            transfer_node=transfer_node,
            scratch_claim=scratch_claim,
        ),
        build_i360_stitch_process_job(
            entry,
            batch_id=batch_id,
            process_image=process_image,
            scratch_claim=scratch_claim,
        ),
        build_i360_stitch_transfer_job(
            entry,
            stage="publish",
            batch_id=batch_id,
            transfer_node=transfer_node,
            scratch_claim=scratch_claim,
        ),
    ]


def _derivative_report() -> dict[str, object]:
    """Build one derivative report holding an i360 job beside a thumbnail job."""

    return {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic"},
        "summary": {"derivative_generation": {"planned_product_count": 2}},
        "derivative_jobs": [
            _i360_job(),
            {
                "destination_prefix": "IHV/PUBLISHED/BLOCKS/H4/set/derivatives/thumbnail/",
                "destination_uri": "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/set/derivatives/thumbnail/",
                "job_id": "i360-2026-01-07-vid-022::thumbnail",
                "product_name": "thumbnail",
                "product_type": "thumbnail",
                "required_tool": "ffmpeg",
                "set_id": "i360-2026-01-07-vid-022",
                "source_asset_class": "i360_row_video",
                "source_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/",
                "source_uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/",
                "status": "planned",
            },
        ],
    }


def _i360_job() -> dict[str, object]:
    """Build one planned i360 panorama derivative job."""

    return {
        "destination_prefix": (
            "IHV/PUBLISHED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/derivatives/panorama/"
        ),
        "destination_uri": (
            "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-07/i360/"
            "20260107_120100_022/derivatives/panorama/"
        ),
        "job_id": "i360-2026-01-07-vid-022::panorama",
        "product_name": "panorama",
        "product_type": "panorama",
        "required_tool": "i360_media_sdk",
        "set_id": "i360-2026-01-07-vid-022",
        "source_asset_class": "i360_row_video",
        "source_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/",
        "source_uri": (
            "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
        ),
        "status": "planned",
    }


@pytest.mark.parametrize(
    ("source_total_size", "cpu", "memory"),
    [
        # The December 24 qualification set: one 80 MB clip.
        (80_007_520, "8", "24Gi"),
        (2 * 1024**3, "8", "24Gi"),
        # Above the small class, and without a known size, the Job keeps the full request.
        (2 * 1024**3 + 1, "16", "96Gi"),
        (None, "16", "96Gi"),
    ],
)
def test_stitch_reservation_follows_the_source_size_class(
    source_total_size: int | None, cpu: str, memory: str
) -> None:
    """Small sets get a GPU sooner. Large or unsized sets keep the full reservation."""

    entry = _i360_job()
    if source_total_size is not None:
        entry["source_total_size"] = source_total_size
    process = build_i360_stitch_process_job(
        entry, batch_id="20261224-size", process_image=PROCESS_IMAGE
    )
    requests = pod_spec_of(process)["containers"][0]["resources"]["requests"]

    assert (requests["cpu"], requests["memory"], requests["nvidia.com/gpu"]) == (
        cpu,
        memory,
        "1",
    )


def test_publication_keeps_the_mediasdk_log_of_each_segment() -> None:
    """Publish each segment's SDK log beside the JSON metadata, before the workspace goes."""

    publish = build_i360_stitch_transfer_job(
        _i360_job(), stage="publish", batch_id="20261224-mediasdk-320"
    )
    script = pod_spec_of(publish)["containers"][0]["args"][0]
    copies = script.split("rclone copy ")
    (metadata_copy,) = [block for block in copies if "/metadata' " in block.split("\n")[0]]

    assert "--include '*.json'" in metadata_copy
    assert "--include '*.mediasdk.log'" in metadata_copy
    assert script.index("/metadata' ") < script.index("rm -rf ")


def test_derivative_destination_uris_match_published_prefixes() -> None:
    """Keep split URI literals consistent with the product's actual destination."""
    for job in _derivative_report()["derivative_jobs"]:
        assert job["destination_prefix"].startswith("IHV/PUBLISHED/")
        assert job["destination_uri"] == "s3://ihv-cenic/" + job["destination_prefix"]
