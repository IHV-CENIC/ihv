"""Protect exact-version streams, range retries, deadlines, and complete hashes."""

from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    ConnectionClosedError,
    EndpointConnectionError,
    IncompleteReadError,
    ReadTimeoutError,
    ResponseStreamingError,
)
import hashlib
from io import BytesIO
import json
from types import SimpleNamespace

import pytest

from storage.recovery import report_readback as reader

from tests.report_readback_test_support import (
    row,
)


@pytest.mark.parametrize("change", ["version", "size", "etag", "truncated", "corrupt"])
def test_full_version_read_rejects_false_identity_and_false_body(change):
    """Reject changed identity, length, ETag, truncated bodies, and corrupt bytes."""
    expected = row()
    response = {
        "VersionId": "current",
        "ContentLength": 6,
        "ETag": expected["etag"],
        "Body": BytesIO(b"sample"),
    }
    if change == "version":
        response["VersionId"] = "wrong"
    elif change == "size":
        response["ContentLength"] = 7
    elif change == "etag":
        response["ETag"] = '"wrong"'
    elif change == "truncated":
        response["Body"] = BytesIO(b"sampl")
    else:
        response["Body"] = BytesIO(b"broken")
    client = SimpleNamespace(get_object=lambda **kw: response)
    with pytest.raises(reader.ReadbackGuard):
        reader.read_version(client, expected, lambda: None)
    assert response["Body"].closed


def test_full_version_read_keeps_multipart_sha_without_inventing_etag_md5():
    """Keep complete SHA-256 evidence without treating a multipart ETag as MD5."""
    expected = {**row(), "etag": '"0123456789abcdef0123456789abcdef-2"'}
    calls = []

    def get_object(**kwargs):
        """Record the pinned request and return the complete selected bytes."""
        calls.append(kwargs)
        return {
            "VersionId": "current",
            "ContentLength": 6,
            "ETag": expected["etag"],
            "Body": BytesIO(b"sample"),
        }

    result = reader.read_version(
        SimpleNamespace(get_object=get_object), expected, lambda: None
    )
    assert result["sha256"] == hashlib.sha256(b"sample").hexdigest()
    assert calls == [
        {
            "Bucket": "ihv-cenic",
            "Key": reader.REPORT_PREFIX + "report.json",
            "VersionId": "current",
        }
    ]


def range_response(expected, payload, start, end):
    """Build a response bound to one requested range and selected version."""
    return {
        "VersionId": expected["versionId"],
        "ETag": expected["etag"],
        "ContentLength": end - start + 1,
        "ContentRange": f"bytes {start}-{end}/{len(payload)}",
        "ResponseMetadata": {"HTTPStatusCode": 206},
        "Body": BytesIO(payload[start : end + 1]),
    }


@pytest.mark.parametrize("multipart", [False, True])
def test_range_retry_discards_partial_bytes_and_preserves_ordered_whole_hash(
    monkeypatch, multipart
):
    """A second-range interruption must not repeat prior ranges or double-hash bytes."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    monkeypatch.setattr(reader, "BLOCK_SIZE", 2)
    payload = b"0123456789a"
    expected = row(payload=payload)
    if multipart:
        expected["etag"] = '"0123456789abcdef0123456789abcdef-2"'
    calls, bodies, charged = [], [], []

    class Interrupted(BytesIO):
        """Interrupt one body after its first two bytes."""

        def read(self, size):
            """Raise the injected stream fault after partial consumption."""
            if self.tell() == 2:
                raise ResponseStreamingError(error="connection broke")
            return super().read(size)

    def get_object(**kwargs):
        """Return exact ranges and interrupt the second range once."""
        calls.append(kwargs)
        start, end = map(int, kwargs["Range"].removeprefix("bytes=").split("-"))
        response = range_response(expected, payload, start, end)
        if len(calls) == 2:
            response["Body"] = Interrupted(payload[start : end + 1])
        bodies.append(response["Body"])
        return response

    result = reader.read_version(
        SimpleNamespace(get_object=get_object), expected, lambda: None, charged.append
    )
    assert result == {
        **expected,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "md5": hashlib.md5(payload).hexdigest(),
    }
    assert [c["Range"] for c in calls] == ["bytes=0-3", "bytes=4-7", "bytes=4-7", "bytes=8-10"]
    assert all(c["VersionId"] == "current" and c["IfMatch"] == expected["etag"] for c in calls)
    assert sum(charged) == len(payload) + 2
    assert all(body.closed for body in bodies)


@pytest.mark.parametrize(
    "change", ["status", "range", "version", "etag", "size", "truncated", "excess", "corrupt"]
)
def test_range_guards_fail_without_retry_or_complete_proof(monkeypatch, change):
    """Identity and body mismatches must stay failures, including ignored Range headers."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    payload = b"012345"
    expected = row(payload=payload)
    calls, bodies = [], []

    def get_object(**kwargs):
        """Return a range with the selected identity or body fault."""
        calls.append(kwargs)
        start, end = map(int, kwargs["Range"].removeprefix("bytes=").split("-"))
        response = range_response(expected, payload, start, end)
        if change == "status":
            response["ResponseMetadata"]["HTTPStatusCode"] = 200
        elif change == "range":
            response["ContentRange"] = "bytes 1-4/6"
        elif change == "version":
            response["VersionId"] = "wrong"
        elif change == "etag":
            response["ETag"] = '"wrong"'
        elif change == "size":
            response["ContentLength"] += 1
        elif change == "truncated":
            response["Body"] = BytesIO(b"012")
        elif change == "excess":
            response["Body"] = BytesIO(b"01234")
        else:
            response["Body"] = BytesIO(b"x" * (end - start + 1))
        bodies.append(response["Body"])
        return response

    with pytest.raises(reader.ReadbackGuard):
        reader.read_version(SimpleNamespace(get_object=get_object), expected, lambda: None)
    assert len(calls) == (2 if change == "corrupt" else 1)
    assert all(body.closed for body in bodies)


@pytest.mark.parametrize(
    "error",
    [
        ResponseStreamingError(error="broken"),
        IncompleteReadError(actual_bytes=2, expected_bytes=4),
        ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout"),
        ConnectTimeoutError(endpoint_url="https://example.invalid"),
        EndpointConnectionError(endpoint_url="https://example.invalid"),
        ConnectionClosedError(endpoint_url="https://example.invalid"),
    ],
)
def test_range_transport_retries_have_a_fixed_bound(monkeypatch, error):
    """Transport faults cannot become an unbounded scan or advance the range."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        """Record each attempt and raise the selected transport exception."""
        calls.append(kwargs)
        raise error

    with pytest.raises(type(error)):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == reader.BODY_READ_ATTEMPTS == 3
    assert all(c["Range"] == "bytes=0-3" for c in calls)


@pytest.mark.parametrize("status", [403, 404, 412, 503])
def test_range_service_errors_do_not_retry(monkeypatch, status):
    """Authentication, missing versions, conditions and service errors need a new decision."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        """Record each attempt and raise the selected service status."""
        calls.append(kwargs)
        raise ClientError(
            {"Error": {"Code": str(status)}, "ResponseMetadata": {"HTTPStatusCode": status}},
            "GetObject",
        )

    with pytest.raises(ClientError):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 1


def test_range_retry_respects_the_original_deadline(monkeypatch):
    """A connection fault cannot extend a deadline or bypass a concurrent abort."""
    monkeypatch.setattr(reader, "RANGE_BYTES", 4)
    calls = []

    def get_object(**kwargs):
        """Record an attempt and fail its response stream."""
        calls.append(kwargs)
        raise ResponseStreamingError(error="broken")

    def deadline():
        """Expire the original deadline after the first attempted read."""
        if calls:
            raise reader.ReadbackGuard("Readback deadline reached")

    with pytest.raises(reader.ReadbackGuard, match="deadline"):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), deadline)
    assert len(calls) == 1


def test_small_reports_use_bounded_parallel_reads(tmp_path):
    """Keep sixteen slow requests in flight while retaining all complete body proofs."""
    import threading

    names = [f"small-{i}.json" for i in range(32)]
    current = {name: row(name) for name in names}
    barrier = threading.Barrier(16, timeout=2)
    lock = threading.Lock()
    active = peak = 0

    def get_object(**kwargs):
        """Track simultaneous pinned reads and return the selected report."""
        nonlocal active, peak
        name = kwargs["Key"].removeprefix(reader.REPORT_PREFIX)
        assert kwargs["VersionId"] == current[name]["versionId"]
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            barrier.wait()
            return {
                "VersionId": "current",
                "ContentLength": 6,
                "ETag": current[name]["etag"],
                "Body": BytesIO(b"sample"),
            }
        finally:
            with lock:
                active -= 1

    proof = tmp_path / "proof.jsonl"
    total = reader.read_current_set(
        SimpleNamespace(get_object=get_object),
        names,
        current,
        proof,
        lambda: None,
        lambda _size: None,
        lambda: None,
    )
    retained = [json.loads(line) for line in proof.read_text().splitlines()]
    assert total == 32 * 6 and peak == 16
    assert {r["name"] for r in retained} == set(names)
    assert all(r["sha256"] == hashlib.sha256(b"sample").hexdigest() for r in retained)


@pytest.mark.parametrize("fault", ["request", "partial-body"])
def test_small_transport_fault_retries_without_hashing_partial_bytes(fault):
    """A short exact version uses bounded retries and discards an interrupted prefix."""
    calls = []

    class BrokenBody(BytesIO):
        """Interrupt a small body after its first chunk."""

        def read(self, size=-1):
            """Return the first chunk and fail any later read."""
            if self.tell():
                raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")
            return super().read(3)

    def get_object(**kwargs):
        """Inject one request or partial-body timeout before a complete retry."""
        calls.append(kwargs)
        if len(calls) == 1 and fault == "request":
            raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")
        return {
            "VersionId": "current",
            "ContentLength": 6,
            "ETag": row()["etag"],
            "Body": BrokenBody(b"sample") if len(calls) == 1 else BytesIO(b"sample"),
        }

    result = reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 2
    assert result["bytes"] == 6 and result["sha256"] == hashlib.sha256(b"sample").hexdigest()


def test_small_transport_fault_has_a_fixed_retry_bound():
    """Stop small-object transport retries at the fixed attempt limit."""
    calls = []

    def get_object(**kwargs):
        """Record every attempt and keep returning a request timeout."""
        calls.append(kwargs)
        raise ReadTimeoutError(endpoint_url="https://example.invalid", error="timeout")

    with pytest.raises(ReadTimeoutError):
        reader.read_version(SimpleNamespace(get_object=get_object), row(), lambda: None)
    assert len(calls) == 3
