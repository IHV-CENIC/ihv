"""Submit review Jobs for published orthophotos without a review, a few at a time."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import json
from typing import Any

import pytest

from ingestion.kubernetes.kubernetes_job_identity import kubernetes_slug
from ingestion.odm.direct import orthophoto_quality_backfill as backfill
from ingestion.odm.direct.orthophoto_quality_catalog import CatalogMap
from ingestion.odm.direct.orthophoto_quality_job import build_orthophoto_quality_job
from tests.support.image_pin_support import OUR_REGISTRY
from tests.support.k8s_manifest_support import pod_spec_of

IMAGE = OUR_REGISTRY + "ihv-map-dagster@sha256:" + "0" * 64
PREFIX = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS"


def _maps(count: int) -> list[CatalogMap]:
    """Return published maps, newest first."""

    return [
        CatalogMap(f"derived-odm-{index}", f"{PREFIX}/{index}.cog.tif", "2026-07-17", "rgb")
        for index in range(count)
    ]


def _job(dataset_id: str, *, finished: bool) -> dict[str, Any]:
    """Return a review Job of a dataset as the Batch API lists it."""

    conditions = [{"type": "Complete", "status": "True"}] if finished else []
    return {
        "metadata": {"labels": {"ihv.cenic/dataset": kubernetes_slug(dataset_id)[:63]}},
        "status": {"conditions": conditions},
    }


class _Refusal(Exception):
    """A Kubernetes API error with a status."""

    def __init__(self, status: int) -> None:
        """Keep the HTTP status."""

        super().__init__(f"status {status}")
        self.status = status


class _BatchApi:
    """List review Jobs in pages, and record or refuse Job creates."""

    def __init__(
        self, jobs: list[dict[str, Any]], refuse: Mapping[str, int] | None = None
    ) -> None:
        """Keep the listed Jobs and the status each refused dataset gets."""

        self.jobs = jobs
        self.refuse = dict(refuse or {})
        self.created: list[dict[str, Any]] = []
        self.selectors: list[str] = []

    def list_namespaced_job(self, **query: Any) -> dict[str, Any]:
        """Return one Job a page, with a continue token until the last."""

        self.selectors.append(query["label_selector"])
        index = int(query["_continue"] or 0)
        more = index + 1 < len(self.jobs)
        return {
            "items": self.jobs[index : index + 1],
            "metadata": {"continue": str(index + 1) if more else None},
        }

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        """Record a Job, or refuse it when its dataset should be refused."""

        dataset = body["metadata"]["labels"]["ihv.cenic/dataset"]
        if dataset in self.refuse:
            raise _Refusal(self.refuse[dataset])
        assert namespace == "ihv-cenic"
        self.created.append(body)


def _reviews(**statuses: str) -> Any:
    """Return a review reader. A status of 'raise' fails the read, a missing map has none."""

    def review_of(orthophoto: str) -> Mapping[str, Any] | None:
        """Return the review of one map."""

        name = orthophoto.rsplit("/", 1)[1].removesuffix(".cog.tif")
        status = statuses.get(f"m{name}")
        if status == "raise":
            raise RuntimeError("S3 timeout")
        return None if status is None else {"status": status}

    return review_of


def test_a_pass_fills_the_free_slots_with_the_newest_maps_without_a_review() -> None:
    """Reviewed maps are counted, an active review waits, and the limit caps active Jobs."""

    maps = _maps(7)
    api = _BatchApi(
        [_job("derived-odm-2", finished=False), _job("derived-odm-0", finished=True)]
    )
    attempted: set[str] = set()

    summary = backfill.run_pass(
        maps=maps,
        review_of=_reviews(m0="clean", m1="flagged", m5="raise"),
        batch_api=api,
        image=IMAGE,
        batch_id="backfill",
        limit=3,
        attempted=attempted,
    )

    assert summary == {
        "published": 7,
        "clean": 1,
        "flagged": 1,
        "error": 0,
        "unreadable": 1,
        "pending": 3,
        "active": 1,
        "submitted": ["derived-odm-3", "derived-odm-4"],
        "existing": [],
        "refused": [],
    }
    assert attempted == {"derived-odm-3", "derived-odm-4"}
    assert (
        api.selectors
        == ["app.kubernetes.io/name=map-direct-odm-batch,ihv.cenic/stage=orthophoto-quality"]
        * 2
    )
    for job in api.created:
        [container] = pod_spec_of(job)["containers"]
        assert container["image"] == IMAGE
        assert container["args"][-6:-4] == [
            "--dataset-id",
            job["metadata"]["labels"]["ihv.cenic/dataset"],
        ]
        assert container["args"][-4:] == ["--capture-date", "2026-07-17", "--modality", "rgb"]
        assert container["resources"]["limits"]["cpu"] == "1"
        assert container["resources"]["limits"]["memory"] == "2Gi"


@pytest.mark.parametrize("retry_errors", [False, True])
def test_a_review_that_ended_in_error_is_pending_only_when_retried(retry_errors: bool) -> None:
    """An error result is no verdict. A retry run submits it again; the hourly pass does not.

    On December 28 two reviews ended in error after a broken S3 read of their COG.
    """

    api = _BatchApi([])

    summary = backfill.run_pass(
        maps=_maps(4),
        review_of=_reviews(m0="clean", m1="error", m2="flagged", m3="unknown"),
        batch_api=api,
        image=IMAGE,
        batch_id="backfill",
        limit=4,
        attempted=set(),
        retry_errors=retry_errors,
    )

    assert summary["error"] == 2
    assert summary["clean"] == summary["flagged"] == 1
    assert summary["submitted"] == (["derived-odm-1"] if retry_errors else [])
    assert summary["pending"] == int(retry_errors)


def test_a_retry_gets_a_job_name_beside_the_failed_job() -> None:
    """A failed review Job keeps its name for the 7 days of its TTL, so a retry needs another.

    On December 28 the first retry run met the failed Jobs of 03:28 and 03:35 UTC under the
    names of the batch ``backfill``, and created nothing.
    """

    api = _BatchApi([])

    summary = backfill.run_pass(
        maps=_maps(2),
        review_of=_reviews(m0="error"),
        batch_api=api,
        image=IMAGE,
        batch_id="backfill",
        limit=4,
        attempted=set(),
        retry_errors=True,
        retry_batch_id="backfill-retry-20261228-080000",
    )

    assert summary["submitted"] == ["derived-odm-0", "derived-odm-1"]
    batches = {
        job["metadata"]["labels"]["ihv.cenic/dataset"]: job["metadata"]["labels"][
            "ihv.cenic/batch"
        ]
        for job in api.created
    }
    assert batches == {
        "derived-odm-0": "backfill-retry-20261228-080000",
        "derived-odm-1": "backfill",
    }
    failed = build_orthophoto_quality_job(
        dataset_id="derived-odm-0",
        orthophoto=f"{PREFIX}/0.cog.tif",
        image=IMAGE,
        batch_id="backfill",
    )
    assert api.created[0]["metadata"]["name"] != failed["metadata"]["name"]


def test_each_retry_pass_names_its_batch_by_the_utc_second() -> None:
    """Two retry passes never share a Job name, so a map that fails again can be retried."""

    now = datetime(2026, 12, 27, 23, 58, 1, tzinfo=timezone(timedelta(hours=-8)))

    assert backfill.retry_batch("backfill", now) == "backfill-retry-20261228-075801"


def test_existing_jobs_are_not_retried_and_refused_creates_are() -> None:
    """A 409 means the Job exists already. Another refusal stays pending for a later pass."""

    api = _BatchApi([], refuse={"derived-odm-0": 409, "derived-odm-1": 403})
    attempted = {"derived-odm-3"}

    summary = backfill.run_pass(
        maps=_maps(4),
        review_of=_reviews(),
        batch_api=api,
        image=IMAGE,
        batch_id="backfill",
        limit=4,
        attempted=attempted,
    )

    assert summary["pending"] == 3
    assert summary["existing"] == ["derived-odm-0"]
    assert summary["refused"] == [
        {"dataset_id": "derived-odm-1", "reason": "_Refusal 403: status 403"}
    ]
    assert summary["submitted"] == ["derived-odm-2"]
    assert attempted == {"derived-odm-0", "derived-odm-2", "derived-odm-3"}


def test_a_dry_run_creates_nothing() -> None:
    """A dry run names the maps it would submit."""

    api = _BatchApi([])

    summary = backfill.run_pass(
        maps=_maps(2),
        review_of=_reviews(),
        batch_api=api,
        image=IMAGE,
        batch_id="backfill",
        limit=4,
        attempted=set(),
        dry_run=True,
    )

    assert summary["submitted"] == ["derived-odm-0", "derived-odm-1"]
    assert api.created == []


def test_follow_repeats_until_no_map_is_pending_and_no_review_is_active(
    monkeypatch, capsys
) -> None:
    """Each pass prints one line. The run ends once every map has a review."""

    maps = _maps(3)
    reviewed: set[str] = set()
    api = _BatchApi([])
    sleeps: list[float] = []

    def review_of(orthophoto: str, client: object) -> Mapping[str, Any] | None:
        """Return a clean review for each map whose Job was created."""

        return {"status": "clean"} if orthophoto in reviewed else None

    def sleep(seconds: float) -> None:
        """Finish every created Job while the command waits."""

        sleeps.append(seconds)
        for job in api.created:
            reviewed.add(pod_spec_of(job)["containers"][0]["args"][1])

    monkeypatch.setenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", IMAGE)
    monkeypatch.setattr(backfill, "_published_maps", lambda: maps)
    monkeypatch.setattr(backfill, "_batch_api", lambda: api)
    monkeypatch.setattr(backfill, "s3_client", lambda profile: object())
    monkeypatch.setattr(backfill, "read_review", review_of)
    monkeypatch.setattr(backfill.time, "sleep", sleep)

    assert backfill.main(["--follow", "--limit", "2", "--poll-seconds", "5"]) == 0

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["submitted"] for line in lines] == [
        ["derived-odm-0", "derived-odm-1"],
        ["derived-odm-2"],
        [],
    ]
    assert lines[-1]["clean"] == 3
    assert sleeps == [5.0, 5.0]


@pytest.mark.parametrize("arguments", [["--image", " "], ["--image", IMAGE, "--limit", "0"]])
def test_the_command_needs_an_image_and_a_positive_limit(monkeypatch, arguments) -> None:
    """Without an image there is nothing to run, and a limit below 1 submits nothing."""

    monkeypatch.delenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", raising=False)
    with pytest.raises(SystemExit) as stopped:
        backfill.main(arguments)
    assert stopped.value.code == 2
