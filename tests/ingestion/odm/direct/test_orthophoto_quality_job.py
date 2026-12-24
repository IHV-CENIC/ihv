"""Render the orthophoto review Job, and submit it when a COG Job succeeds."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ingestion.odm.direct import batch_publication
from ingestion.odm.direct.batch_context import DirectOdmTransition
from ingestion.odm.direct.orthophoto_quality_job import (
    ORTHOPHOTO_REVIEW_IMAGE_ENV,
    REVIEW_MODULE,
    build_orthophoto_quality_job,
    main,
    quality_review_location,
)
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import pod_spec_of

COG = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-07-17/m3m/DJI_MS/odm_orthophoto.cog.tif"
IMAGE = OUR_REGISTRY + "ihv-map-dagster@sha256:" + "0" * 64


def test_review_job_reads_an_s3_cog_and_writes_its_result_beside_it() -> None:
    """The Job runs the review module in the given image with 1 CPU and 2 GiB."""

    job = build_orthophoto_quality_job(
        dataset_id="drone-multispectral-20260717-h4-dji-ms",
        orthophoto=COG,
        image=IMAGE,
        batch_id="20260717-batch",
    )

    pod = pod_spec_of(job)
    [container] = pod["containers"]
    assert job["metadata"]["namespace"] == "ihv-cenic"
    assert job["metadata"]["name"].startswith("map-quality-drone-multispectral-20260717")
    assert len(job["metadata"]["name"]) <= 63
    assert job["metadata"]["labels"]["ihv.cenic/stage"] == "orthophoto-quality"
    assert job["spec"]["backoffLimit"] == 0
    assert container["image"] == IMAGE
    assert container["command"] == ["python", "-m", REVIEW_MODULE]
    assert container["args"] == [
        "--orthophoto",
        COG,
        "--output",
        COG.replace("odm_orthophoto.cog.tif", "odm_orthophoto.quality-review.json"),
    ]
    assert [source["secretRef"]["name"] for source in container["envFrom"]] == [
        "s3-credentials",
        "map-dagster-runtime-credentials",
    ]
    resources = {"cpu": "1", "memory": "2Gi"}
    assert {key: container["resources"]["requests"][key] for key in resources} == resources
    assert {key: container["resources"]["limits"][key] for key in resources} == resources
    assert pod["volumes"] == []
    assert "volumeMounts" not in container


def test_review_job_of_a_rerun_mounts_the_scratch_claim_read_only() -> None:
    """A map on the scratch claim mounts it read-only at /west, beside the reference map."""

    reference = "https://s3-west.example.test/ihv-cenic/IHV/PUBLISHED/x/odm_orthophoto.cog.tif"
    job = build_orthophoto_quality_job(
        dataset_id="rr01",
        orthophoto="/west/rr01/odm_orthophoto/odm_orthophoto.tif",
        image=IMAGE,
        batch_id="rerun-35",
        reference=reference,
        output="s3://ihv-cenic/_reviews/rr01.json",
    )

    pod = pod_spec_of(job)
    [container] = pod["containers"]
    assert container["args"][-2:] == ["--reference", reference]
    assert container["volumeMounts"] == [
        {"name": "workspace", "mountPath": "/west", "readOnly": True}
    ]
    assert pod["volumes"] == [
        {
            "name": "workspace",
            "persistentVolumeClaim": {"claimName": "map-direct-odm-scratch-west-v1"},
        }
    ]


@pytest.mark.parametrize(
    "orthophoto,output",
    [
        ("/tmp/map.tif", "s3://ihv-cenic/review.json"),
        ("/west/rr01/odm_orthophoto/odm_orthophoto.tif", None),
        (COG, "/west/review.json"),
    ],
)
def test_review_job_refuses_unmounted_paths_and_results_outside_s3(
    orthophoto: str, output: str | None
) -> None:
    """The Pod mounts only the scratch claim, read-only, so its result must go to S3."""

    with pytest.raises(ValueError):
        build_orthophoto_quality_job(
            dataset_id="x", orthophoto=orthophoto, image=IMAGE, batch_id="b", output=output
        )


def test_review_job_name_changes_with_the_batch_the_map_and_the_reference() -> None:
    """A new batch or reference gives a new Job, so an old finished Job never blocks it."""

    def name(**changes: str) -> str:
        """Return the Job name of the default review with some arguments changed."""

        arguments = {"dataset_id": "d", "orthophoto": COG, "image": IMAGE, "batch_id": "b"}
        return build_orthophoto_quality_job(**{**arguments, **changes})["metadata"]["name"]

    names = {name(), name(batch_id="c"), name(reference=COG.replace("H4", "H5"))}
    assert len(names) == 3
    assert name() == name(image="other:image")


def test_result_location_strips_the_cog_suffix() -> None:
    """The result goes beside the map, named after it."""

    assert quality_review_location("s3://b/x/map.tif") == "s3://b/x/map.quality-review.json"
    with pytest.raises(ValueError):
        quality_review_location("https://host/x/map.tif")


def test_render_command_uses_the_committed_dagster_image(tmp_path: Path, capsys) -> None:
    """The command writes job.json once, with the run launcher image of HEAD."""

    arguments = ["--dataset-id", "d", "--orthophoto", COG, "--out", str(tmp_path)]

    assert main(arguments) == 0
    with pytest.raises(FileExistsError):
        main(arguments)

    job = json.loads((tmp_path / "job.json").read_text(encoding="utf-8"))
    assert_pinned(pod_spec_of(job)["containers"][0]["image"], OUR_REGISTRY + "ihv-map-dagster")
    assert capsys.readouterr().out.strip() == job["metadata"]["name"]


def _cog_succeeded(api: BatchApiDouble, *, submit: bool = True) -> DirectOdmTransition:
    """Return a transition whose COG Job has succeeded."""

    api.states[("ihv-cenic", "map-cog-h4")] = "succeeded"
    return DirectOdmTransition(
        entry={"dataset_id": "drone-multispectral-20260717-h4-dji-ms"},
        execution={
            "state": "cog_submitted",
            "cog_job_name": "map-cog-h4",
            "cog_job_namespace": "ihv-cenic",
        },
        plan={},
        product={"storage_uri": COG},
        context=SimpleNamespace(batch_id="20260717-batch", submit=submit, batch_api=api),
    )


def test_a_finished_cog_submits_its_review_when_the_run_names_the_image(
    monkeypatch,
) -> None:
    """The review Job of the new COG starts, and publication goes on without waiting."""

    monkeypatch.setenv(ORTHOPHOTO_REVIEW_IMAGE_ENV, IMAGE)
    api = BatchApiDouble()
    transition = _cog_succeeded(api)

    result = batch_publication.advance_publication_state(transition)

    assert result["state"] == "awaiting_public_cog"
    [job] = api.created
    assert pod_spec_of(job)["containers"][0]["image"] == IMAGE
    assert pod_spec_of(job)["containers"][0]["args"][:2] == ["--orthophoto", COG]
    assert transition.execution["quality_review_job_name"] == job["metadata"]["name"]
    assert transition.execution["quality_review_job_namespace"] == "ihv-cenic"


@pytest.mark.parametrize("image,submit", [(None, True), ("", True), (IMAGE, False)])
def test_a_finished_cog_submits_no_review_without_the_image_or_in_a_dry_tick(
    monkeypatch, image: str | None, submit: bool
) -> None:
    """Without the image variable, or in a tick that may not submit, no review Job starts."""

    if image is None:
        monkeypatch.delenv(ORTHOPHOTO_REVIEW_IMAGE_ENV, raising=False)
    else:
        monkeypatch.setenv(ORTHOPHOTO_REVIEW_IMAGE_ENV, image)
    api = BatchApiDouble()
    transition = _cog_succeeded(api, submit=submit)

    result = batch_publication.advance_publication_state(transition)

    assert result["state"] == "awaiting_public_cog"
    assert api.created == []
    assert "quality_review_job_name" not in transition.execution
