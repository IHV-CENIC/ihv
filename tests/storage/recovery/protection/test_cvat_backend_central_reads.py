"""Bound Central read retries without forwarding signed requests to redirects."""

import io
from types import SimpleNamespace

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError

import pytest

from storage.recovery.protection import cvat_backend_publication as publication


@pytest.mark.parametrize("attempt, expected", [(1, 0.25), (2, 0.5)])
def test_backend_retries_exact_central_versioning_self_redirect(attempt, expected) -> None:
    """Use the configured short delays for the first two exact read redirects."""
    url = "https://s3-central.nrp-nautilus.io/ihv-cenic?versioning"
    request = {"url": url, "method": "GET"}
    response = (SimpleNamespace(status_code=302, headers={"location": url}), {})
    assert (
        publication._central_response_retry(
            response, attempt, SimpleNamespace(name="GetBucketVersioning"), request
        )
        == expected
    )
    assert request["context"]["s3_redirect"]["redirected"] is True


@pytest.mark.parametrize(
    "operation,method,location",
    [
        ("PutObject", "PUT", "https://s3-central.nrp-nautilus.io/ihv-cenic?versioning"),
        ("GetBucketVersioning", "GET", "https://other.example.test/ihv-cenic?versioning"),
        ("GetBucketVersioning", "GET", "https://s3-central.nrp-nautilus.io/other?versioning"),
    ],
)
def test_backend_retry_policy_preserves_other_operations(operation, method, location) -> None:
    """Leave PUT requests and different redirect targets outside the retry policy."""
    request = {
        "url": "https://s3-central.nrp-nautilus.io/ihv-cenic?versioning",
        "method": method,
    }
    response = (SimpleNamespace(status_code=302, headers={"location": location}), {})
    assert (
        publication._central_response_retry(
            response, 1, SimpleNamespace(name=operation), request
        )
        is None
    )
    assert "context" not in request


@pytest.mark.parametrize("recovers", [False, True])
def test_backend_sdk_performs_at_most_three_versioning_requests(monkeypatch, recovers) -> None:
    """Count actual SDK sends and stop a persistent redirect at the third response."""
    client = boto3.client(
        "s3",
        endpoint_url="https://s3-central.nrp-nautilus.io",
        region_name="us-east-1",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        config=Config(retries={"max_attempts": 2}, s3={"addressing_style": "path"}),
    )
    client.meta.events.register_first("needs-retry.s3", publication._central_response_retry)
    sent = []

    class Body(io.BytesIO):
        def stream(self, *_args, **_kwargs):
            yield self.read()

    def send(request):
        sent.append(request.url)
        assert len(sent) <= 3, "The SDK exceeded the Central read request bound"
        if recovers and len(sent) == 3:
            return AWSResponse(
                request.url,
                200,
                {},
                Body(
                    b"<VersioningConfiguration><Status>Enabled</Status></VersioningConfiguration>"
                ),
            )
        return AWSResponse(
            request.url,
            302,
            {"location": request.url},
            Body(b"<Error><Code>302</Code></Error>"),
        )

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    monkeypatch.setattr("botocore.endpoint.time.sleep", lambda _seconds: None)
    try:
        if recovers:
            assert client.get_bucket_versioning(Bucket="ihv-cenic")["Status"] == "Enabled"
        else:
            with pytest.raises(RuntimeError, match="self-redirect limit"):
                client.get_bucket_versioning(Bucket="ihv-cenic")
        assert len(sent) == 3
    finally:
        client.close()


def _retention_client(monkeypatch, replies):
    """Exercise the real SDK against a finite synthetic HTTP response sequence."""
    client = boto3.client(
        "s3",
        endpoint_url="https://s3-central.nrp-nautilus.io",
        region_name="us-east-1",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        config=Config(retries={"max_attempts": 2}, s3={"addressing_style": "path"}),
    )
    client.meta.events.register_first("needs-retry.s3", publication._central_response_retry)
    requests = []

    class Body(io.BytesIO):
        def stream(self, *_args, **_kwargs):
            yield self.read()

    def send(request):
        requests.append((request.method, request.url))
        status, headers = replies.pop(0)
        headers = dict(headers)
        if status == 302:
            headers.setdefault("location", request.url)
        return AWSResponse(request.url, status, headers, Body(b""))

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    monkeypatch.setattr("botocore.endpoint.time.sleep", lambda _seconds: None)
    return client, requests


def _old_version():
    """Return one owned, explicitly versioned archive selected by retention."""
    return {
        "Key": publication.PREFIX
        + "cvat-backend-20261101T000000Z-"
        + "a" * 64
        + ".tar.gz.age",
        "VersionId": "selected-version",
    }


@pytest.mark.parametrize("remains", [False, True])
def test_central_delete_redirect_requires_exact_version_readback(monkeypatch, remains) -> None:
    """Repeat a redirected delete only after its selected version is still present."""
    replies = (
        [(302, {}), (200, {"x-amz-version-id": "selected-version"})]
        if remains
        else [(302, {}), (404, {})]
    )
    if remains:
        replies += [(204, {}), (404, {})]
    client, requests = _retention_client(monkeypatch, replies)
    try:
        publication.SERIES.delete_central_version(client, _old_version())
        assert [method for method, _ in requests] == (
            ["DELETE", "HEAD", "DELETE", "HEAD"] if remains else ["DELETE", "HEAD"]
        )
        assert all("versionId=selected-version" in url for _, url in requests)
        assert not replies
    finally:
        client.close()


@pytest.mark.parametrize("readback", [403, 200])
def test_unknown_or_mismatched_delete_readback_never_repeats_a_write(
    monkeypatch, readback
) -> None:
    """Stop after a denied HEAD or a different version identity without another DELETE."""
    headers = {"x-amz-version-id": "another-version"} if readback == 200 else {}
    client, requests = _retention_client(monkeypatch, [(302, {}), (readback, headers)])
    try:
        with pytest.raises(ValueError if readback == 200 else ClientError):
            publication.SERIES.delete_central_version(client, _old_version())
        assert [method for method, _ in requests] == ["DELETE", "HEAD"]
    finally:
        client.close()


def test_central_delete_stops_after_three_verified_attempts(monkeypatch) -> None:
    """Bound writes at three even when every matching delete returns a self-redirect."""
    replies = [(302, {}), (200, {"x-amz-version-id": "selected-version"})] * 3
    client, requests = _retention_client(monkeypatch, replies)
    try:
        with pytest.raises(publication._CentralDeleteRedirect):
            publication.SERIES.delete_central_version(client, _old_version())
        assert [method for method, _ in requests] == ["DELETE", "HEAD"] * 3
        assert all("versionId=selected-version" in url for _, url in requests)
        assert not replies
    finally:
        client.close()


@pytest.mark.parametrize("identity", ["", "null"])
def test_backend_retention_rejects_unversioned_deletion(monkeypatch, identity) -> None:
    """Reject absent or unversioned identities before sending an HTTP request."""
    client, requests = _retention_client(monkeypatch, [])
    version = _old_version()
    version["VersionId"] = identity
    try:
        with pytest.raises(ValueError, match="retention version"):
            publication.SERIES.delete_central_version(client, version)
        assert requests == []
    finally:
        client.close()
