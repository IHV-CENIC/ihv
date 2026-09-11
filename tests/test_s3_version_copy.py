"""Check version identity, multipart cleanup, and byte verification without S3 access."""

from contextlib import closing
from io import BytesIO
from types import SimpleNamespace

import boto3
from botocore.exceptions import ClientError
from botocore.stub import Stubber
import pytest

from storage.recovery import s3_version_copy as copy


@pytest.fixture
def s3_client():
    """Provide a local-only S3 client whose requests each test must stub."""

    with closing(
        boto3.client(
            "s3",
            endpoint_url="http://127.0.0.1:9",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",
        )
    ) as client:
        yield client


@pytest.mark.parametrize("code", ["404", "NoSuchKey", "NoSuchVersion", "NotFound"])
def test_head_missing_version_returns_none(s3_client, code: str) -> None:
    """Recognized missing-object errors preserve the explicit version request."""

    with Stubber(s3_client) as stub:
        stub.add_client_error(
            "head_object",
            service_error_code=code,
            expected_params={
                "Bucket": "bucket",
                "Key": "key",
                "VersionId": "old",
            },
        )
        assert copy.head_object(s3_client, "bucket", "key", "old") is None
        stub.assert_no_pending_responses()


def test_head_other_errors_propagate(s3_client) -> None:
    """An authorization failure cannot be mistaken for an empty restore destination."""

    with Stubber(s3_client) as stub:
        stub.add_client_error(
            "head_object",
            service_error_code="AccessDenied",
            expected_params={"Bucket": "bucket", "Key": "key"},
        )
        with pytest.raises(ClientError, match="AccessDenied"):
            copy.head_object(s3_client, "bucket", "key")
        stub.assert_no_pending_responses()


def test_multipart_copy_preserves_metadata_tags_parts_and_source_identity(s3_client) -> None:
    """Consecutive inclusive parts copy the audited version and complete in part order."""

    size = 2 * copy.MULTIPART_COPY_PART_BYTES + 7
    prior = {"version_id": "old", "size": size}
    prior_head = {"ContentType": "image/tiff", "Metadata": {"capture": "original"}}
    with Stubber(s3_client) as stub:
        stub.add_response(
            "get_object_tagging",
            {"TagSet": [{"Key": "team", "Value": "a b"}]},
            {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        stub.add_response(
            "create_multipart_upload",
            {"UploadId": "upload"},
            {
                "Bucket": "bucket",
                "Key": "key",
                "ContentType": "image/tiff",
                "Metadata": {"capture": "original"},
                "Tagging": "team=a+b",
            },
        )
        parts = []
        for number, byte_range in enumerate(
            [
                "bytes=0-1073741823",
                "bytes=1073741824-2147483647",
                "bytes=2147483648-2147483654",
            ],
            1,
        ):
            etag = f'"part-{number}"'
            stub.add_response(
                "upload_part_copy",
                {"CopyPartResult": {"ETag": etag}},
                {
                    "Bucket": "bucket",
                    "Key": "key",
                    "UploadId": "upload",
                    "PartNumber": number,
                    "CopySource": {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
                    "CopySourceRange": byte_range,
                },
            )
            parts.append({"ETag": etag, "PartNumber": number})
        completed = {"VersionId": "new", "ETag": '"complete-3"'}
        stub.add_response(
            "complete_multipart_upload",
            completed,
            {
                "Bucket": "bucket",
                "Key": "key",
                "UploadId": "upload",
                "MultipartUpload": {"Parts": parts},
            },
        )
        assert copy.copy_large_version(s3_client, "bucket", "key", prior, prior_head) == (
            completed,
            [],
        )
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("abort_fails", [False, True])
def test_multipart_failure_aborts_without_hiding_original_error(
    s3_client, abort_fails
) -> None:
    """A missing part ETag triggers cleanup, and abort errors preserve the copy failure."""

    with Stubber(s3_client) as stub:
        stub.add_client_error(
            "get_object_tagging",
            service_error_code="AccessDenied",
            expected_params={"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        stub.add_response(
            "create_multipart_upload",
            {"UploadId": "upload"},
            {"Bucket": "bucket", "Key": "key"},
        )
        stub.add_response(
            "upload_part_copy",
            {"CopyPartResult": {}},
            {
                "Bucket": "bucket",
                "Key": "key",
                "UploadId": "upload",
                "PartNumber": 1,
                "CopySource": {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
                "CopySourceRange": "bytes=0-6",
            },
        )
        abort_args = {"Bucket": "bucket", "Key": "key", "UploadId": "upload"}
        if abort_fails:
            stub.add_client_error(
                "abort_multipart_upload",
                service_error_code="AccessDenied",
                expected_params=abort_args,
            )
        else:
            stub.add_response("abort_multipart_upload", {}, abort_args)
        with pytest.raises(RuntimeError, match="multipart copy part 1 returned no ETag"):
            copy.copy_large_version(
                s3_client, "bucket", "key", {"version_id": "old", "size": 7}, {}
            )
        stub.assert_no_pending_responses()


def test_tag_failure_is_returned_as_a_warning(s3_client) -> None:
    """Optional source tags cannot block metadata-preserving multipart creation."""

    metadata = {"capture": "original"}
    with Stubber(s3_client) as stub:
        stub.add_client_error(
            "get_object_tagging",
            service_error_code="AccessDenied",
            expected_params={"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        request, warnings = copy.multipart_create_args(
            s3_client, "bucket", "key", "old", {"Metadata": metadata, "ContentType": None}
        )
    assert request == {"Bucket": "bucket", "Key": "key", "Metadata": metadata}
    assert request["Metadata"] is not metadata
    assert warnings == ["source tags could not be read: AccessDenied"]


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, [(0, 0)]),
        (1, [(0, 0)]),
        (65536, [(0, 65535)]),
        (100000, [(0, 65535), (17232, 82767), (34464, 99999)]),
    ],
)
def test_sample_ranges_preserve_small_and_overlapping_windows(size, expected) -> None:
    """The maintained sample algorithm retains inclusive endpoints and overlapping windows."""

    assert copy.sampled_ranges(size) == expected


def test_sample_comparison_closes_bodies_and_checks_exact_versions() -> None:
    """Source and destination sample requests retain separate version IDs and close streams."""

    calls = []
    bodies = []

    def get_object(**request):
        """Record each request and return a fresh matching stream."""

        calls.append(request)
        body = BytesIO(b"same")
        bodies.append(body)
        return {"Body": body}

    client = SimpleNamespace(get_object=get_object)
    assert copy.compare_samples(client, "bucket", "key", "old", "new", 4) == ["0-3"]
    assert calls == [
        {"Bucket": "bucket", "Key": "key", "Range": "bytes=0-3", "VersionId": version}
        for version in ("old", "new")
    ]
    assert all(body.closed for body in bodies)


def test_sample_mismatch_rejects_copy() -> None:
    """A differing destination sample cannot be accepted as restored content."""

    bodies = [BytesIO(b"old"), BytesIO(b"new")]
    pending = iter(bodies)
    client = SimpleNamespace(get_object=lambda **request: {"Body": next(pending)})
    with pytest.raises(RuntimeError, match="byte sample mismatch at 0-2"):
        copy.compare_samples(client, "bucket", "key", "old", "new", 3)
    assert all(body.closed for body in bodies)


def test_range_read_closes_body_when_read_fails() -> None:
    """Stream cleanup still runs when the client body cannot be read."""

    class BrokenBody(BytesIO):
        """Expose the usual close state but fail every read."""

        def read(self, size: int = -1) -> bytes:
            """Simulate a failed streaming response."""
            raise OSError("stream failed")

    body = BrokenBody()
    client = SimpleNamespace(get_object=lambda **request: {"Body": body})
    with pytest.raises(OSError, match="stream failed"):
        copy.read_range(client, "bucket", "key", 0, 3, None)
    assert body.closed


def test_live_head_polling_rejects_wrong_identity_and_keeps_backoff(monkeypatch) -> None:
    """Size alone cannot accept the wrong version, and exhaustion uses the same eight waits."""

    calls = []
    waits = []
    client = SimpleNamespace(
        head_object=lambda **request: (
            calls.append(request)
            or {
                "ContentLength": 4,
                "VersionId": "wrong",
            }
        )
    )
    monkeypatch.setattr(copy.time, "sleep", waits.append)
    with pytest.raises(RuntimeError, match="post-copy live head did not expose"):
        copy.wait_for_live_head(client, "bucket", "key", 4, "new")
    assert calls == [{"Bucket": "bucket", "Key": "key"}] * 8
    assert waits == [0.25, 0.5, 1.0, 2.0, 2.0, 2.0, 2.0, 2.0]
    assert copy.wait_for_live_head(client, "bucket", "key", 4, "") == {
        "ContentLength": 4,
        "VersionId": "wrong",
    }
    assert len(waits) == 8


def test_restore_preflight_checks_source_and_live_object_without_copying(s3_client) -> None:
    """The command still checks both source identity and an empty destination before ready."""

    from storage.recovery.restore_selected_s3_versions import process_restore

    candidate = {
        "key": "key",
        "prior_version": {"version_id": "old", "size": 3, "etag": '"abc"'},
    }
    with Stubber(s3_client) as stub:
        stub.add_response(
            "head_object",
            {"ContentLength": 3, "ETag": '"abc"'},
            {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        stub.add_client_error(
            "head_object",
            service_error_code="NoSuchKey",
            expected_params={"Bucket": "bucket", "Key": "key"},
        )
        assert process_restore(s3_client, "bucket", candidate, False, None) == {
            "key": "key",
            "prior_version_id": "old",
            "size": 3,
            "prior_etag": "abc",
            "status": "ready",
            "copy_mode": "copy-object",
        }
        stub.assert_no_pending_responses()


def test_restore_refuses_a_differing_live_object(s3_client) -> None:
    """An approved restore cannot overwrite a live object with a different fingerprint."""

    from storage.recovery.restore_selected_s3_versions import process_restore

    candidate = {
        "key": "key",
        "prior_version": {"version_id": "old", "size": 3, "etag": "abc"},
    }
    with Stubber(s3_client) as stub:
        stub.add_response(
            "head_object",
            {"ContentLength": 3, "ETag": '"abc"'},
            {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        stub.add_response(
            "head_object",
            {"ContentLength": 3, "ETag": '"different"'},
            {"Bucket": "bucket", "Key": "key"},
        )
        result = process_restore(s3_client, "bucket", candidate, True, None)
        assert result["status"] == "failed"
        assert result["error"] == "a differing live object occupies the restore key"
        stub.assert_no_pending_responses()


def test_restore_copy_checks_returned_version_etag_and_size(s3_client) -> None:
    """The direct command accepts a copy only after live metadata matches its response."""

    from storage.recovery.restore_selected_s3_versions import process_restore

    candidate = {
        "key": "key",
        "prior_version": {"version_id": "old", "size": 3, "etag": "abc"},
    }
    with Stubber(s3_client) as stub:
        stub.add_response(
            "head_object",
            {"ContentLength": 3, "ETag": '"abc"'},
            {"Bucket": "bucket", "Key": "key", "VersionId": "old"},
        )
        stub.add_client_error(
            "head_object",
            service_error_code="NoSuchKey",
            expected_params={"Bucket": "bucket", "Key": "key"},
        )
        stub.add_response(
            "copy_object",
            {"VersionId": "new", "CopyObjectResult": {"ETag": '"abc"'}},
            {
                "Bucket": "bucket",
                "Key": "key",
                "CopySource": {
                    "Bucket": "bucket",
                    "Key": "key",
                    "VersionId": "old",
                },
            },
        )
        stub.add_response(
            "head_object",
            {"ContentLength": 3, "ETag": '"abc"', "VersionId": "new"},
            {"Bucket": "bucket", "Key": "key"},
        )
        assert process_restore(s3_client, "bucket", candidate, True, None) == {
            "key": "key",
            "prior_version_id": "old",
            "size": 3,
            "prior_etag": "abc",
            "status": "restored",
            "copy_mode": "copy-object",
            "new_version_id": "new",
            "verified_etag": "abc",
            "verification": "copy-response ETag, destination VersionId, and exact size",
        }
        stub.assert_no_pending_responses()
