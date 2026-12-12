"""Protect sorted Splat publication and approval boundaries."""

from dataclasses import replace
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
