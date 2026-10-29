"""Exercise approved recovery queue admission, automatic retry and final map gates."""

from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from ingestion.direct_odm_recovery_publication import advance_recovery_publications


def admitted(tmp_path, monkeypatch):
    root = tmp_path / "recovery-publications"
    root.mkdir()
    inputs = root / "inputs"
    inputs.mkdir()
    product = {
        "dataset_id": "derived-area",
        "source_set_id": "virtual-area",
        "derived_from": ["physical-a", "physical-b"],
        "ihv_storage_prefix": "IHV/PUBLISHED/UGCS/Big-1/2026-09-25/m3m/area/",
        "storage_uri": "s3://b/IHV/PUBLISHED/UGCS/Big-1/2026-09-25/m3m/area/cog.tif",
        "public_asset_uri": "https://example.test/cog.tif",
        "asset_class": "derived_raster",
        "modality": "multispectral_orthomosaic",
    }
    plan = {"sets": [], "orthomosaic_products": [product]}
    raw = json.dumps(plan).encode()
    (inputs / "area.json").write_bytes(raw)
    source = {"uri": "s3://b/private/cog", "etag": '"pinned"', "bytes": 5, "sha256": "a" * 64}
    item = {
        "dataset_id": "derived-area",
        "plan_path": "inputs/area.json",
        "plan_sha256": sha256(raw).hexdigest(),
        "sources": {"cog": source, "stats": {**source, "uri": "s3://b/private/stats"}},
        "qualification": {
            "status": "passed",
            "native_bytes_bound": True,
            "geometry_passed": True,
            "coverage_passed": True,
        },
    }
    path = root / "approved.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "kind": "verified_odm_recovery_publications",
                "approved_by": "operator",
                "products": [item],
                "executions": {},
            }
        )
    )
    calls = []
    monkeypatch.setattr(
        "ingestion.direct_odm_recovery_publication._s3_client", lambda _: object()
    )

    def promote(client, source, target, progress, save):
        calls.append(target)
        progress["result"] = {"etag": '"published"'}
        save()
        return progress["result"]

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._promote", promote)

    def register(t):
        calls.append("register")
        t.execution["state"] = "completed"
        return t.result()

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._register", register)
    monkeypatch.setattr(
        "ingestion.direct_odm_recovery_publication._map_readback",
        lambda *args: {"status": "passed"},
    )
    context = SimpleNamespace(
        report_directory=tmp_path,
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        titiler_url="http://tile",
    )
    return path, item, context, calls


def test_discovered_approved_recovery_finishes_through_registration(tmp_path, monkeypatch):
    """Discovered approved recovery finishes through registration."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    result = advance_recovery_publications(context)
    assert result[0]["state"] == "completed" and calls[-1] == "register"
    assert len(calls) == 3
    assert (
        advance_recovery_publications(context)[0]["state"] == "completed" and len(calls) == 3
    )


def test_no_mutations_when_submission_is_disabled(tmp_path, monkeypatch):
    """No mutations when submission is disabled."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    context.submit = False
    assert advance_recovery_publications(context) == [] and not calls


def test_plan_drift_blocks_before_promotion(tmp_path, monkeypatch):
    """Plan drift blocks before promotion."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    (path.parent / item["plan_path"]).write_text("{}")
    result = advance_recovery_publications(context)
    assert result[0]["state"] == "failed" and not calls


def test_unqualified_checkpoint_is_not_published(tmp_path, monkeypatch):
    """Unqualified checkpoint is not published."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    manifest = json.loads(path.read_text())
    manifest["products"][0]["qualification"]["coverage_passed"] = False
    path.write_text(json.dumps(manifest))
    assert advance_recovery_publications(context)[0]["state"] == "failed" and not calls


def test_unavailable_map_does_not_complete_or_repeat_copy(tmp_path, monkeypatch):
    """Unavailable map does not complete or repeat copy."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)

    def unavailable(*args):
        raise TimeoutError("temporary tile timeout")

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._map_readback", unavailable)
    assert advance_recovery_publications(context)[0]["state"] == "awaiting_map"
    assert len(calls) == 3
    monkeypatch.setattr(
        "ingestion.direct_odm_recovery_publication._map_readback",
        lambda *args: {"status": "passed"},
    )
    manifest = json.loads(path.read_text())
    manifest["executions"]["derived-area"].pop("retry_after", None)
    path.write_text(json.dumps(manifest))
    assert (
        advance_recovery_publications(context)[0]["state"] == "completed" and len(calls) == 3
    )


def test_transient_copy_failure_is_durable_and_bounded(tmp_path, monkeypatch):
    """Transient copy failure is durable and bounded."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)

    def unavailable(*args):
        raise TimeoutError("temporary copy timeout")

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._promote", unavailable)
    for attempt in range(5):
        result = advance_recovery_publications(context)
        manifest = json.loads(path.read_text())
        manifest["executions"]["derived-area"].pop("retry_after", None)
        path.write_text(json.dumps(manifest))
    assert result[0]["state"] == "failed"
    assert manifest["executions"]["derived-area"]["attempts"] == 5
    assert not calls


def test_unapproved_manifest_is_not_consumed(tmp_path, monkeypatch):
    """Unapproved manifest is not consumed."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    manifest = json.loads(path.read_text())
    manifest["approved_by"] = ""
    path.write_text(json.dumps(manifest))
    assert advance_recovery_publications(context) == [] and not calls


def test_existing_scheduled_batch_automatically_consumes_the_handoff(tmp_path, monkeypatch):
    """A terminal ordinary backlog stays unchanged while its tick publishes an area."""
    from direct_odm_batch_runner_test_support import (
        BatchApiDouble,
        ready_sorted_metadata_report,
    )
    from ingestion.direct_odm_batch_runner import advance_direct_odm_batch

    monkeypatch.setattr(
        "ingestion.sorted_odm_publication.urlopen",
        lambda *args, **kwargs: pytest.fail("Offline scheduler control attempted HTTP"),
    )
    monkeypatch.setattr(
        "ingestion.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    metadata = tmp_path / "metadata.json"
    metadata.write_text(json.dumps(ready_sorted_metadata_report()))
    approval = tmp_path / "approval.json"
    api = BatchApiDouble()
    args = dict(
        metadata_report_path=metadata,
        approval_manifest_path=approval,
        report_root=tmp_path,
        approved_by="operator",
        create_approval=True,
        submit=False,
        store_kind="local",
        store_root=tmp_path / "catalog",
        batch_api=api,
    )
    advance_direct_odm_batch(**args)
    manifest = json.loads(approval.read_text())
    for index, entry in enumerate(manifest["candidates"]):
        entry["execution"]["state"] = "failed" if index else "completed"
    approval.write_text(json.dumps(manifest))
    args["create_approval"] = False
    advance_direct_odm_batch(**args)
    frozen = approval.read_bytes()
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    args["submit"] = True
    result = advance_direct_odm_batch(**args)
    assert result["recovery_publications"][0]["state"] == "completed"
    assert approval.read_bytes() == frozen and not api.created


def test_one_transient_product_does_not_stop_other_areas(tmp_path, monkeypatch):
    """An independent area finishes while the first retains its retry checkpoint."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    raw = json.loads((path.parent / item["plan_path"]).read_text())
    raw["orthomosaic_products"][0]["dataset_id"] = "derived-area-two"
    second_bytes = json.dumps(raw).encode()
    (path.parent / "inputs/two.json").write_bytes(second_bytes)
    second = {
        **item,
        "dataset_id": "derived-area-two",
        "plan_path": "inputs/two.json",
        "plan_sha256": sha256(second_bytes).hexdigest(),
    }
    second["sources"] = {
        k: {**v, "uri": v["uri"] + "-two"} for k, v in item["sources"].items()
    }
    manifest = json.loads(path.read_text())
    manifest["products"].append(second)
    path.write_text(json.dumps(manifest))

    def promote(client, source, target, progress, save):
        if not source["uri"].endswith("-two"):
            raise TimeoutError("temporary first-area failure")
        return {"etag": '"published"'}

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._promote", promote)
    result = advance_recovery_publications(context)
    assert [x["state"] for x in result] == ["queued", "completed"]


def test_map_readback_requires_catalog_asset_and_visible_tile(monkeypatch):
    """A successful HTTP response with a transparent image cannot close publication."""
    from io import BytesIO
    from PIL import Image
    import pytest
    from ingestion.direct_odm_recovery_publication import _map_readback

    product = {
        "dataset_id": "area",
        "public_asset_uri": "https://s3/cog.tif",
        "modality": "multispectral_orthomosaic",
    }
    catalog = {
        "features": [
            {
                "id": "area",
                "bbox": [-123, 38, -122, 39],
                "assets": {"image": {"href": "https://s3/cog.tif"}},
            }
        ]
    }

    def check(alpha, features):
        buffer = BytesIO()
        Image.new("RGBA", (2, 2), (100, 100, 100, alpha)).save(buffer, format="PNG")
        replies = iter([json.dumps({"features": features}).encode(), buffer.getvalue()])
        monkeypatch.setattr(
            "ingestion.direct_odm_recovery_publication.urlopen",
            lambda *a, **k: BytesIO(next(replies)),
        )
        return _map_readback(product, "http://tiles")

    with pytest.raises(RuntimeError):
        check(255, [])
    with pytest.raises(RuntimeError):
        check(0, catalog["features"])
    assert check(255, catalog["features"])["status"] == "passed"


def test_malformed_journal_does_not_hide_an_independent_publication(tmp_path, monkeypatch):
    """Report an unreadable journal and continue the approved queue."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    (path.parent / "00-broken.json").write_text("{")
    result = advance_recovery_publications(context)
    assert [r["state"] for r in result] == ["failed", "completed"]


def test_normal_copy_yields_do_not_exhaust_failure_retries(tmp_path, monkeypatch):
    """Normal copy yields do not exhaust failure retries."""
    from storage.verified_s3_promotion import PromotionPending

    path, item, context, calls = admitted(tmp_path, monkeypatch)

    def pending(*args):
        raise PromotionPending("Copy budget reached; remaining parts resume next tick")

    monkeypatch.setattr("ingestion.direct_odm_recovery_publication._promote", pending)
    for _ in range(7):
        assert advance_recovery_publications(context)[0]["state"] == "queued"
    execution = json.loads(path.read_text())["executions"]["derived-area"]
    assert "attempts" not in execution and "retry_after" not in execution


def test_malformed_product_does_not_stop_valid_area(tmp_path, monkeypatch):
    """Malformed product does not stop valid area."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    journal = json.loads(path.read_text())
    journal["products"].insert(0, {})
    path.write_text(json.dumps(journal))
    results = advance_recovery_publications(context)
    assert [r["state"] for r in results] == ["failed", "completed"]
    assert calls[-1] == "register"


@pytest.mark.parametrize(
    "field,value",
    [("retry_after", "later"), ("retry_after", float("nan")), ("attempts", "many")],
)
def test_malformed_retry_checkpoint_does_not_stop_later_journal(
    tmp_path, monkeypatch, field, value
):
    """A corrupt checkpoint fails in isolation before retry arithmetic or handlers."""
    path, item, context, calls = admitted(tmp_path, monkeypatch)
    malformed = json.loads(path.read_text())
    malformed["executions"] = {"derived-area": {"state": "queued", field: value}}
    (path.parent / "a-malformed.json").write_text(json.dumps(malformed))
    results = advance_recovery_publications(context)
    assert [r["state"] for r in results] == ["failed", "completed"]
    assert calls[-1] == "register"
