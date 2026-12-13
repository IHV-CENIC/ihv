"""Protect sorted Splat publication and approval boundaries."""

from dataclasses import asdict, replace
from io import BytesIO
import json
from unittest.mock import Mock

from botocore.exceptions import ClientError
import pytest

from ingestion.workflows import splat_publication as publication


APPROVAL = publication.ApprovedSplat(
    block="B North",
    capture_date="2026-07-13",
    set_name="drone-parallel",
    splat_date="2026-11-19",
    sha256="a" * 64,
    bytes=1024,
    gaussians=20,
    patch_count=2,
    source_key="IHV/DERIVED/SPLAT/test/splat.ply",
    source_etag='"source-etag"',
)


def test_approved_splat_copies_to_sorted_capture_and_writes_readback_receipt(monkeypatch):
    """Publish only the approved export, then verify its public receipt."""
    key = (
        "IHV/SORTED/BLOCKS/B-North/2026-07-13/splat/drone-parallel/" + "a" * 64 + "/splat.ply"
    )
    obj = {
        "ContentLength": 1024,
        "ETag": APPROVAL.source_etag,
        "Metadata": {"sha256": "a" * 64},
    }
    missing = ClientError({"Error": {"Code": "404"}}, "HeadObject")
    client = Mock()
    client.head_object.side_effect = [missing, obj, obj]
    calls = []

    def open_public(request, *, timeout):
        calls.append(request)
        if isinstance(request, str):
            return BytesIO(client.put_object.call_args.kwargs["Body"])
        response = BytesIO(b"ply\n")
        response.status = 206
        response.headers = {"Content-Range": "bytes 0-3/1024"}
        return response

    monkeypatch.setattr(publication, "urlopen", open_public)
    receipt = publication.publish_approved_splat(
        client,
        bucket="ihv-cenic",
        public_endpoint="https://example.invalid",
        approval=APPROVAL,
    )
    client.copy_object.assert_called_once_with(
        Bucket="ihv-cenic",
        Key=key,
        CopySource={"Bucket": "ihv-cenic", "Key": APPROVAL.source_key},
        CopySourceIfMatch=APPROVAL.source_etag,
        IfNoneMatch="*",
    )
    assert calls[0].get_header("Range") == "bytes=0-3"
    assert calls[1].endswith("/publication.json")
    assert receipt["object_key"] == key
    assert json.loads(client.put_object.call_args.kwargs["Body"]) == receipt


@pytest.mark.parametrize(
    "field,value", [("block", "../P"), ("set_name", "drone/variant"), ("sha256", "bad")]
)
def test_invalid_identity_cannot_start_publication(field, value):
    """Reject a path or digest that cannot identify a sorted splat."""
    client = Mock()
    with pytest.raises(ValueError):
        publication.publish_approved_splat(
            client,
            bucket="ihv-cenic",
            public_endpoint="https://example.invalid",
            approval=replace(APPROVAL, **{field: value}),
        )
    assert not client.mock_calls


def _record(**changes):
    """Return one reviewed registry record for ``APPROVAL``."""
    record = {**asdict(APPROVAL), "reason": "We approved this composition after review."}
    record.update(changes)
    return record


def _without(name):
    """Return one registry record that lacks ``name``."""
    record = _record()
    del record[name]
    return record


def test_registry_reads_reviewed_approvals():
    """Return each reviewed record as an approval without its reason."""
    registry = {"schema_version": 1, "approvals": [_record()]}
    assert publication.read_approved_splats(registry) == [APPROVAL]


def test_repository_registry_is_valid():
    """Keep the tracked registry readable by the publication asset."""
    registry = json.loads(publication.APPROVED_SPLATS_REGISTRY.read_text())
    assert isinstance(publication.read_approved_splats(registry), list)


@pytest.mark.parametrize(
    "registry",
    [
        {"schema_version": 2, "approvals": []},
        {"schema_version": 1},
        {"schema_version": 1, "approvals": [_record(reason="")]},
        {"schema_version": 1, "approvals": [_record(bytes=True)]},
        {"schema_version": 1, "approvals": [_record(gaussians="20")]},
        {"schema_version": 1, "approvals": [_record(source_key=7)]},
        {"schema_version": 1, "approvals": [_record(extra="value")]},
        {"schema_version": 1, "approvals": [_without("sha256")]},
        {"schema_version": 1, "approvals": [_record(), _record(source_key="other/splat.ply")]},
    ],
)
def test_registry_rejects_records_that_cannot_bind_one_approval(registry):
    """Refuse unknown schemas, untyped fields, missing reasons, and duplicate targets."""
    with pytest.raises(ValueError):
        publication.read_approved_splats(registry)


def test_batch_lists_a_splat_only_after_its_receipt_verifies():
    """Keep a failed approval out of the list and report its error."""
    second = replace(APPROVAL, set_name="drone-cross", sha256="b" * 64)
    clients = []

    def client_factory():
        clients.append(Mock())
        return clients[-1]

    def publish(client, *, bucket, public_endpoint, approval):
        assert (client, bucket, public_endpoint) == (clients[0], "ihv-cenic", "https://p")
        if approval is second:
            raise ValueError("The unsigned range read does not match the approved PLY")
        return {"object_key": "published-key", "sha256": approval.sha256}

    report = publication.publish_approved_splats(
        client_factory,
        bucket="ihv-cenic",
        public_endpoint="https://p",
        approvals=[APPROVAL, second],
        publish=publish,
    )
    assert len(clients) == 1
    assert report["published"] == [{"object_key": "published-key", "sha256": "a" * 64}]
    assert report["failed"] == [
        {
            "block": "B North",
            "capture_date": "2026-07-13",
            "set_name": "drone-cross",
            "sha256": "b" * 64,
            "error": "ValueError: The unsigned range read does not match the approved PLY",
        }
    ]
    assert report["summary"] == {"approval_count": 2, "published_count": 1, "failed_count": 1}
    assert report["execution_status"] == "publication_failed"


def test_batch_without_approvals_builds_no_client():
    """Leave S3 untouched when the registry has no approval."""
    factory = Mock()
    report = publication.publish_approved_splats(
        factory, bucket="ihv-cenic", public_endpoint="https://p", approvals=[]
    )
    factory.assert_not_called()
    assert report["published"] == [] and report["failed"] == []
    assert report["execution_status"] == "no_approvals"


def test_batch_lets_unexpected_errors_stop_the_run():
    """Report only the errors of one approval. A programming error stops the batch."""

    def publish(client, **_):
        raise KeyError("ETag")

    with pytest.raises(KeyError):
        publication.publish_approved_splats(
            Mock,
            bucket="ihv-cenic",
            public_endpoint="https://p",
            approvals=[APPROVAL],
            publish=publish,
        )
