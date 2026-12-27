"""The Dagster scale run of published maps: states, Jobs, waits, and registration."""

from __future__ import annotations

from typing import Any

import pytest

from ingestion.kubernetes.kubernetes_job_identity import kubernetes_slug
from ingestion.odm.direct import reflectance_scale as scale
from ingestion.odm.direct import reflectance_scale_batch as batch

BUCKET = "ihv-cenic"


def _plan(dataset_id: str) -> dict[str, Any]:
    folder = f"IHV/PUBLISHED/{dataset_id}"
    return {
        "dataset_id": dataset_id,
        "bucket": BUCKET,
        "source_key": f"{folder}/odm_orthophoto.cog.tif",
        "scaled_key": f"{folder}/{scale.SCALED_NAME}",
        "receipt_key": f"{folder}/{scale.RECEIPT_NAME}",
        "storage_uri": f"s3://{BUCKET}/{folder}/{scale.SCALED_NAME}",
        "factors": {"G": 5.3, "R": 5.2, "RE": 4.7, "NIR": 4.1},
        "method": "median",
        "match": "none",
        "flight": "median",
    }


OLD_FACTORS = {"G": 5.31, "R": 5.24, "RE": 4.74, "NIR": 4.06}


class _Runtime:
    """A fake catalog and S3 where each map has a role by its name."""

    def __init__(self) -> None:
        self.objects: set[tuple[str, str]] = set()
        self.registered: list[str] = []

    def record(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "missing":
            raise FileNotFoundError(dataset_id)
        processing = (
            {scale.METADATA_KEY: {"factors": OLD_FACTORS}}
            if dataset_id in {"done", "stale"}
            else {}
        )
        return {
            "dataset_id": dataset_id,
            "storage_uri": "s3://x/y.tif",
            "processing_metadata": processing,
        }

    def plan(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "two-flights":
            raise scale.ScaleRefusal("several_flights", "the map holds 2 flights")
        if dataset_id == "odm":
            raise scale.ScaleRefusal("calibrated", "odm has reflectance factors already")
        if dataset_id == "done":
            raise scale.ScaleRefusal("current", "done has the factors of the survey already")
        if dataset_id == "stale":
            return {**_plan(dataset_id), "replaces": {"factors": OLD_FACTORS}}
        return _plan(dataset_id)

    def exists(self, bucket: str, key: str) -> bool:
        return (bucket, key) in self.objects

    def size(self, bucket: str, key: str) -> int:
        return 3 * 1024**3

    def register(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "bad-record":
            raise ValueError("the receipt belongs to another COG of the record")
        self.registered.append(dataset_id)
        return {"storage_uri": _plan(dataset_id)["storage_uri"]}

    def put(self, dataset_id: str, *names: str) -> None:
        plan = _plan(dataset_id)
        for name in names:
            self.objects.add((BUCKET, plan[name]))


class _Error(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"status {status}")
        self.status = status


class _BatchApi:
    """A fake BatchV1 API whose Jobs finish after some reads and write their receipt."""

    def __init__(self, runtime: _Runtime, *, fail: set[str] = frozenset(), reads: int = 2):
        self.runtime = runtime
        self.fail = fail
        self.reads = reads
        self.jobs: dict[str, dict[str, Any]] = {}
        self.listed: list[dict[str, Any]] = []
        self.refuse: dict[str, int] = {}
        self.most_active = 0

    def list_namespaced_job(self, **query: Any) -> dict[str, Any]:
        assert "map-reflectance-scale" in query["label_selector"]
        return {"items": self.listed, "metadata": {}}

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        dataset = body["metadata"]["labels"]["ihv.cenic/dataset"]
        if dataset in self.refuse:
            raise _Error(self.refuse[dataset])
        self.jobs[body["metadata"]["name"]] = {"dataset": dataset, "reads": 0, "body": body}
        active = sum(1 for job in self.jobs.values() if job["reads"] < self.reads)
        self.most_active = max(self.most_active, active)

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, Any]:
        job = self.jobs[name]
        job["reads"] += 1
        if job["reads"] < self.reads:
            return {"status": {}}
        if job["dataset"] in self.fail:
            return {"status": {"failed": 1}}
        self.runtime.put(job["dataset"], "scaled_key", "receipt_key")
        return {"status": {"succeeded": 1}}


def _settings(**extra: Any) -> batch.ScaleSettings:
    return batch.ScaleSettings(
        image="registry/ihv-map-dagster@sha256:abc",
        batch_id="dagster-run1",
        limit=extra.pop("limit", 10),
        dry_run=extra.pop("dry_run", False),
        poll_seconds=1,
        **extra,
    )


def _states(summary: dict[str, Any]) -> dict[str, str]:
    return {found["dataset_id"]: found["status"] for found in summary["maps"]}


def test_a_dry_run_sorts_each_map_and_writes_nothing() -> None:
    """Scaled, ODM-calibrated, refused, incomplete, receipt-only, new, and deferred maps."""
    runtime = _Runtime()
    runtime.put("half", "scaled_key")
    runtime.put("receipt", "scaled_key", "receipt_key")
    ids = ["done", "odm", "two-flights", "missing", "half", "receipt", "stale", "b", "stale"]
    summary = batch.scale_maps(runtime, None, ids, _settings(limit=1, dry_run=True))
    assert _states(summary) == {
        "done": "scaled",
        "odm": "calibrated",
        "two-flights": "refused",
        "missing": "refused",
        "half": "incomplete",
        "receipt": "would_register",
        "stale": "would_scale",
        "b": "deferred",
    }
    maps = {found["dataset_id"]: found for found in summary["maps"]}
    assert maps["done"]["factors"] == OLD_FACTORS
    assert maps["stale"]["replaced_factors"] == OLD_FACTORS
    assert maps["b"]["replaced_factors"] is None
    refused = {found["dataset_id"]: found for found in summary["maps"]}["two-flights"]
    assert refused["reason"] == "several_flights" and "2 flights" in refused["detail"]
    assert summary["counts"]["refused"] == 2
    assert runtime.registered == []


def test_a_run_scales_at_most_four_maps_at_once_and_registers_each() -> None:
    """Jobs run four at a time; each finished Job's COG is registered with its factors."""
    runtime = _Runtime()
    runtime.put("receipt", "scaled_key", "receipt_key")
    api = _BatchApi(runtime, fail={"m5"})
    ids = ["receipt", *(f"m{n}" for n in range(1, 7))]
    sleeps: list[float] = []
    summary = batch.scale_maps(runtime, api, ids, _settings(), sleep=sleeps.append)
    states = _states(summary)
    assert states.pop("m5") == "scale_failed"
    assert set(states.values()) == {"registered"}
    assert runtime.registered[0] == "receipt"
    assert sorted(runtime.registered[1:]) == ["m1", "m2", "m3", "m4", "m6"]
    assert api.most_active == batch.MAX_ACTIVE_JOBS
    assert len(api.jobs) == 6 and sleeps


def test_a_job_of_an_earlier_run_is_followed_not_submitted_again() -> None:
    """A still active Job of the same map comes from the listing, and the run waits for it."""
    runtime = _Runtime()
    api = _BatchApi(runtime)
    api.jobs["map-reflectance-a-old"] = {"dataset": "a", "reads": 0, "body": None}
    api.listed = [
        {
            "metadata": {
                "name": "map-reflectance-a-old",
                "labels": {"ihv.cenic/dataset": "a"},
            },
            "status": {},
        }
    ]
    summary = batch.scale_maps(runtime, api, ["a"], _settings(), sleep=lambda _: None)
    assert _states(summary) == {"a": "registered"}
    assert summary["maps"][0]["job"] == "map-reflectance-a-old"
    assert list(api.jobs) == ["map-reflectance-a-old"]


def test_refused_creates_and_failed_registrations_are_reported() -> None:
    """A refused create fails its map only; a conflict adopts the Job of the same name."""
    runtime = _Runtime()
    api = _BatchApi(runtime)
    api.refuse = {kubernetes_slug("quota")[:63]: 403}
    summary = batch.scale_maps(
        runtime, api, ["quota", "bad-record"], _settings(), sleep=lambda _: None
    )
    found = {entry["dataset_id"]: entry for entry in summary["maps"]}
    assert found["quota"]["status"] == "submit_failed"
    assert "403" in found["quota"]["detail"]
    assert found["bad-record"]["status"] == "register_failed"
    assert set(batch.FAILED_STATES) >= {"submit_failed", "register_failed"}


def test_jobs_still_active_at_the_wait_limit_stay_running() -> None:
    """At the wait limit the run stops; a later run follows the Jobs and registers the maps."""
    runtime = _Runtime()
    api = _BatchApi(runtime, reads=100)
    times = iter(range(0, 10_000, 30))
    summary = batch.scale_maps(
        runtime,
        api,
        ["a", "b", "c", "d", "e"],
        _settings(max_wait_seconds=60),
        sleep=lambda _: None,
        clock=lambda: float(next(times)),
    )
    assert _states(summary) == {
        "a": "running",
        "b": "running",
        "c": "running",
        "d": "running",
        "e": "deferred",
    }
    assert runtime.registered == []


def test_the_scale_job_sizes_its_disk_from_the_old_cog() -> None:
    """2 CPU and 2 GiB, three copies of the COG on an emptyDir, and the scale command."""
    job = batch.build_scale_job(
        dataset_id="derived-odm-big-3",
        source_key="IHV/PUBLISHED/X/odm_orthophoto.cog.tif",
        source_bytes=3 * 1024**3,
        image="registry/ihv-map-dagster@sha256:abc",
        batch_id="dagster-run1",
    )
    spec = job["spec"]["template"]["spec"]
    container = spec["containers"][0]
    assert container["args"] == ["scale", "derived-odm-big-3", "--workdir", "/scratch/work"]
    assert container["command"] == ["python", "-m", "ingestion.odm.direct.reflectance_scale"]
    resources = container["resources"]
    assert resources["requests"]["memory"] == resources["limits"]["memory"] == "2Gi"
    assert resources["requests"]["cpu"] == "2"
    assert resources["requests"]["ephemeral-storage"] == "12Gi"
    assert spec["volumes"] == [{"name": "scratch", "emptyDir": {"sizeLimit": "11Gi"}}]
    assert job["metadata"]["labels"]["app.kubernetes.io/name"] == batch.SCALE_APPLICATION
    assert job["spec"]["backoffLimit"] == 0
    assert batch.scratch_gib(1) == 3


class _Cursor:
    def __init__(self, rows: list[tuple[str]]) -> None:
        self.rows = rows
        self.query = ""
        self.params: Any = None

    def execute(self, query: str, params: Any = None) -> None:
        self.query, self.params = query, params

    def fetchall(self) -> list[tuple[str]]:
        return self.rows


@pytest.mark.parametrize(
    ("query", "words"),
    [
        (
            batch.single_flight_candidates,
            ("processing_state = 'published'", "stac_listed", "is null", "modality"),
        ),
        (batch.scaled_maps, ("post_odm_band_scale",)),
    ],
)
def test_the_catalog_queries(query, words) -> None:
    """All published multispectral maps without factors, and all scaled maps."""
    cursor = _Cursor([("a",), ("b",)])
    assert query(cursor, "map_catalog") == ["a", "b"]
    assert "map_catalog.map_catalog_datasets" in cursor.query
    assert "{processing_metadata,reflectance_calibration" in cursor.query
    for word in words:
        assert word in cursor.query


def test_a_map_that_another_run_registered_meanwhile_stays_scaled() -> None:
    """Two runs of the same map: the second one finds the factors and registers nothing."""

    class _Raced(_Runtime):
        def register(self, dataset_id: str) -> dict[str, Any]:
            raise scale.ScaleRefusal("current", f"{dataset_id} has the factors already")

    runtime = _Raced()
    api = _BatchApi(runtime)
    summary = batch.scale_maps(runtime, api, ["a"], _settings(), sleep=lambda _: None)
    assert _states(summary) == {"a": "scaled"}
    assert runtime.registered == []


PAIR = "IHV/PUBLISHED/pair"


class _SharedRuntime(_Runtime):
    """Maps named pair-* share one folder, and each plan takes the first slot it can own."""

    def __init__(self) -> None:
        super().__init__()
        self.owners: dict[str, str] = {}
        self.overwritten: list[str] = []

    def plan(self, dataset_id: str) -> dict[str, Any]:
        if not dataset_id.startswith("pair"):
            return super().plan(dataset_id)
        for slot in range(1, scale.MAX_SLOTS + 1):
            scaled, receipt = scale.scaled_names(slot)
            if self.owners.get(f"{PAIR}/{receipt}", dataset_id) == dataset_id:
                return {
                    **_plan(dataset_id),
                    "scaled_key": f"{PAIR}/{scaled}",
                    "receipt_key": f"{PAIR}/{receipt}",
                    "storage_uri": f"s3://{BUCKET}/{PAIR}/{scaled}",
                }
        raise AssertionError("no free slot")

    def write(self, dataset_id: str, plan: dict[str, Any]) -> None:
        for name in ("scaled_key", "receipt_key"):
            if (BUCKET, plan[name]) in self.objects:
                self.overwritten.append(plan[name])
            self.objects.add((BUCKET, plan[name]))
        self.owners[plan["receipt_key"]] = dataset_id

    def register(self, dataset_id: str) -> dict[str, Any]:
        if self.owners.get(self.plan(dataset_id)["receipt_key"], dataset_id) != dataset_id:
            raise ValueError("the receipt belongs to another COG of the record")
        return super().register(dataset_id)


class _PlanningBatchApi(_BatchApi):
    """Jobs plan their name slot when they start, as the scale command does."""

    runtime: _SharedRuntime

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        super().create_namespaced_job(namespace=namespace, body=body)
        job = self.jobs[body["metadata"]["name"]]
        job["plan"] = self.runtime.plan(job["dataset"])

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, Any]:
        job = self.jobs[name]
        job["reads"] += 1
        if job["reads"] < self.reads:
            return {"status": {}}
        if not job.get("written"):
            job["written"] = True
            self.runtime.write(job["dataset"], job["plan"])
        return {"status": {"succeeded": 1}}


def test_maps_of_one_folder_scale_one_at_a_time_into_their_own_slots() -> None:
    """The second map of a folder waits for the first, then plans the next free slot.

    On December 27 both Jobs of a folder planned the same free slot, and the later upload
    went over the scaled COG and the receipt of the other map.
    """
    runtime = _SharedRuntime()
    api = _PlanningBatchApi(runtime)
    summary = batch.scale_maps(
        runtime, api, ["pair-a", "pair-b", "c"], _settings(), sleep=lambda _: None
    )
    assert _states(summary) == {
        "pair-a": "registered",
        "pair-b": "registered",
        "c": "registered",
    }
    assert runtime.overwritten == []
    assert runtime.owners[f"{PAIR}/{scale.RECEIPT_NAME}"] == "pair-a"
    assert runtime.owners[f"{PAIR}/odm_orthophoto.reflectance-2.json"] == "pair-b"
    assert api.most_active == 2
