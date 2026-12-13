"""Exercise Central redirects through the installed SDK and the backup entrypoint."""

from io import BytesIO
from types import SimpleNamespace
import urllib.error
from unittest.mock import MagicMock

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError
import pytest

from storage.recovery.protection import alert_audit_backup as backup
from storage.recovery.protection import archive_pair_retention
from storage.recovery import s3_exact_version as exact


SLOW_DOWN = (
    503,
    {"x-amz-request-id": "tx503"},
    b"<Error><Code>SlowDown</Code><Message>Reduce your request rate.</Message></Error>",
)


class Raw(BytesIO):
    """Expose synthetic HTTP bytes through the SDK response stream."""

    def stream(self):
        """Yield the response body once."""
        yield self.read()


def sdk_client(monkeypatch, replies, *, install=True, region="central"):
    """Intercept actual signed requests without contacting an object store."""
    client = boto3.client(
        "s3",
        endpoint_url=f"https://s3-{region}.nrp-nautilus.io",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        config=Config(retries={"max_attempts": 2}, s3={"addressing_style": "path"}),
    )
    if install:
        client.meta.events.register_first("needs-retry.s3", backup._central_response_retry)
    requests, delays = [], []

    def send(request):
        requests.append((request.method, request.url))
        if request.method == "HEAD" and request.url.endswith("/ihv-cenic"):
            status, headers, data = 400, {}, b""
        else:
            status, headers, data = replies.pop(0)
        headers = {**headers}
        if status == 302:
            headers.setdefault("location", request.url)
        headers.setdefault("content-length", str(len(data)))
        return AWSResponse(request.url, status, headers, Raw(data))

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    monkeypatch.setattr("botocore.endpoint.time", SimpleNamespace(sleep=delays.append))
    return client, requests, delays


@pytest.mark.parametrize("region", ["central", "west", "east"])
def test_central_entrypoint_retries_verified_read_without_changing_sdk_budget(
    monkeypatch, region
):
    """The real entrypoint must tolerate two exact read redirects before success."""
    replies = [(302, {}, b""), (302, {}, b""), (200, {}, b"ciphertext")]
    client, requests, delays = sdk_client(monkeypatch, replies, install=False, region=region)
    for key, value in {
        "BACKUP_REGION": region,
        "PGHOST": "ihv-alert-audit-postgres"
        + ("-east" if region == "east" else "")
        + "-rw.ihv-cenic.svc",
        "PGSSLMODE": "verify-full",
        "PGDATABASE": "ihv_alert_audit",
        "PGUSER": "ihv_alert_audit",
    }.items():
        monkeypatch.setenv(key, value)
    connection = MagicMock()
    connection.cursor.return_value.__enter__.return_value.fetchone.side_effect = [
        (False, False, True),
        ("snapshot",),
    ]
    monkeypatch.setattr(backup.os, "umask", lambda _: 0o022)
    monkeypatch.setattr(backup.psycopg2, "connect", lambda **_: connection)
    monkeypatch.setattr(backup, "table_fingerprints", lambda _: {})
    monkeypatch.setattr(
        backup, "encrypt_dump", lambda _s, _r, destination: destination.write_bytes(b"age")
    )

    def create(*args, **kwargs):
        assert kwargs["config"].retries == {"max_attempts": 2}
        assert kwargs["config"].connect_timeout == 5
        assert kwargs["config"].read_timeout == 30
        assert kwargs["endpoint_url"] == f"https://s3-{region}.nrp-nautilus.io"
        return client

    monkeypatch.setattr(backup.boto3, "client", create)

    def publish(client, archive, receipt, region):
        exact.verify_version(
            client,
            backup.BUCKET,
            backup.PREFIX + archive.name,
            version=None,
            expected=b"ciphertext",
        )
        return receipt

    monkeypatch.setattr(backup, "publish", publish)
    try:
        if region == "central":
            backup.main()
            assert len(requests) == 3 and len(set(requests)) == 1
            assert requests[0][0] == "GET" and delays == [0.25, 0.5]
            assert replies == []
        else:
            with pytest.raises(ClientError, match="302"):
                backup.main()
            assert sum(method == "GET" for method, _ in requests) == 1
            assert delays == []
    finally:
        client.close()


def test_central_publish_reconciles_committed_delete_redirects(monkeypatch, tmp_path):
    """A committed exact-version delete must not fail the verified backup."""
    replies = [(302, {}, b""), (404, {}, b""), (302, {}, b""), (404, {}, b"")]
    transport, requests, _ = sdk_client(monkeypatch, replies)
    archive = tmp_path / "alert-audit-20261003T000000Z-12345678.dump.age"
    archive.write_bytes(b"ciphertext")
    old = backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age"
    stored = {}

    class Client:
        """Delegate retention requests to the actual SDK transport."""

        meta = transport.meta

        def get_object(self, **kwargs):
            assert kwargs["VersionId"] == "created-v1"
            return {"Body": BytesIO(stored[kwargs["Key"]]), "VersionId": "created-v1"}

        def get_object_acl(self, **kwargs):
            assert kwargs["VersionId"] == "created-v1"
            return {
                "Owner": {"ID": "owner"},
                "Grants": [
                    {
                        "Grantee": {"Type": "CanonicalUser", "ID": "owner"},
                        "Permission": "FULL_CONTROL",
                    }
                ],
            }

        def put_object(self, **kwargs):
            assert kwargs["ACL"] == "private" and kwargs["IfNoneMatch"] == "*"
            body = kwargs["Body"]
            stored[kwargs["Key"]] = body if isinstance(body, bytes) else body.read()
            return {"VersionId": "created-v1"}

        def get_paginator(self, name):
            assert name == "list_object_versions"
            return self

        def paginate(self, **kwargs):
            return [
                {
                    "Versions": [
                        {"Key": key + suffix, "VersionId": version + suffix, "IsLatest": True}
                        for key, version in [
                            (old, "older"),
                            (backup.PREFIX + archive.name, "new"),
                        ]
                        for suffix in ("", ".receipt.json")
                    ]
                }
            ]

        def delete_object(self, **kwargs):
            return transport.delete_object(**kwargs)

        def head_object(self, **kwargs):
            return transport.head_object(**kwargs)

    monkeypatch.setattr(backup, "RETAINED_BACKUPS", 1)

    def anonymous(*args, **kwargs):
        raise urllib.error.HTTPError("https://test", 403, "denied", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", anonymous)
    try:
        result = backup.publish(Client(), archive, {}, "central")
        assert result["remoteVerified"] is True and result["removedObjectVersions"] == 2
        assert [method for method, _ in requests] == ["DELETE", "HEAD", "DELETE", "HEAD"]
        assert all(old in url and "versionId=older" in url for _, url in requests)
        assert stored[backup.PREFIX + archive.name] == b"ciphertext"
        assert replies == []
    finally:
        transport.close()


@pytest.mark.parametrize("method", ["get_object", "head_object", "list_object_versions"])
def test_central_read_redirect_exhaustion_stops_after_three_requests(monkeypatch, method):
    """Permanent self-redirects must fail within the declared retry budget."""
    replies = [(302, {}, b"")] * 3
    client, requests, delays = sdk_client(monkeypatch, replies)
    arguments = {"Bucket": backup.BUCKET}
    if method == "list_object_versions":
        arguments.update(
            Prefix="archive/", KeyMarker="last key", VersionIdMarker="retained-v1"
        )
    else:
        arguments.update(Key="archive", VersionId="retained-v1")
    try:
        with pytest.raises(ClientError, match="302"):
            getattr(client, method)(**arguments)
        assert len(requests) == 3 and len(set(requests)) == 1
        assert delays == [0.25, 0.5] and replies == []
    finally:
        client.close()


def test_central_put_redirect_never_causes_an_implicit_repeat(monkeypatch):
    """An uncertain upload must stop before another signed write is sent."""
    replies = [(302, {}, b"")]
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        with pytest.raises(ClientError, match="302"):
            client.put_object(Bucket=backup.BUCKET, Key="archive", Body=b"ciphertext")
        assert len(requests) == 1 and requests[0][0] == "PUT"
        assert delays == [] and replies == []
    finally:
        client.close()


def test_central_conditional_put_reports_each_redirect_safely(monkeypatch, caplog):
    """Provide correlation IDs and the redirect class without exposing request data."""
    replies = [
        (302, {"x-amz-request-id": "tx001", "x-request-id": "edge-001"}, b""),
        (302, {"location": "", "x-request-id": "unsafe secret"}, b""),
        (
            302,
            {
                "location": "https://other.invalid/?credential=private-query",
                "x-amz-request-id": "oversized-" * 20,
                "x-request-id": "line-injection\nnext",
                "authorization": "private-header",
            },
            b"",
        ),
    ]
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        with pytest.raises(ClientError, match="302"):
            client.put_object(
                Bucket=backup.BUCKET,
                Key="private-key",
                Body=b"private-body",
                IfNoneMatch="*",
            )
        assert len(requests) == 3 and len(set(requests)) == 1
        assert delays == [0.25, 0.5] and replies == []
        assert [
            record.message for record in caplog.records if "Central S3" in record.message
        ] == [
            "Central S3 HTTP 302 operation=PutObject attempt=1 location=same "
            "s3_request_id=tx001 proxy_request_id=edge-001",
            "Central S3 HTTP 302 operation=PutObject attempt=2 location=absent "
            "s3_request_id=- proxy_request_id=-",
            "Central S3 HTTP 302 operation=PutObject attempt=3 location=different "
            "s3_request_id=- proxy_request_id=-",
        ]
        assert "private-" not in caplog.text
        assert "unsafe secret" not in caplog.text and "line-injection" not in caplog.text
    finally:
        client.close()


@pytest.mark.parametrize("location", [{}, {"location": ""}])
def test_central_conditional_put_retries_the_same_target(monkeypatch, location):
    """Repeat a create-only PUT without routing it to another target."""
    replies = [(302, location, b""), (200, {"x-amz-version-id": "created-v1"}, b"")]
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        result = client.put_object(
            Bucket=backup.BUCKET, Key="archive", Body=b"ciphertext", IfNoneMatch="*"
        )
        assert result["VersionId"] == "created-v1"
        assert len(requests) == 2 and requests[0] == requests[1]
        assert delays == [0.25] and replies == []
    finally:
        client.close()


@pytest.mark.parametrize(
    "location",
    ["https://other.invalid/archive", "https://s3-central.nrp-nautilus.io/elsewhere"],
)
def test_central_conditional_put_rejects_a_different_target(monkeypatch, location):
    """A create-only request must stay on its original host and object key."""
    client, requests, delays = sdk_client(monkeypatch, [(302, {"location": location}, b"")])
    try:
        with pytest.raises(ClientError, match="302"):
            client.put_object(
                Bucket=backup.BUCKET, Key="archive", Body=b"age", IfNoneMatch="*"
            )
        assert len(requests) == 1 and delays == []
    finally:
        client.close()


@pytest.mark.parametrize(
    ("first_reply", "delay"), [((302, {}, b""), 0.25), (SLOW_DOWN, 2)], ids=["302", "503"]
)
@pytest.mark.parametrize("public", [False, True])
def test_central_publish_confirms_exact_version_after_committed_put(
    monkeypatch, tmp_path, public, first_reply, delay
):
    """Reconcile a conditional conflict by reading the exact private stored version."""
    archive = tmp_path / "candidate"
    archive.write_bytes(b"ciphertext")
    version_headers = {"x-amz-version-id": "created-v1"}
    grant = (
        '<Grantee xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="Group">'
        "<URI>http://acs.amazonaws.com/groups/global/AllUsers</URI></Grantee>"
        if public
        else '<Grantee xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xsi:type="CanonicalUser"><ID>owner</ID></Grantee>'
    )
    acl = (
        "<AccessControlPolicy><Owner><ID>owner</ID></Owner><AccessControlList>"
        f"<Grant>{grant}<Permission>FULL_CONTROL</Permission></Grant>"
        "</AccessControlList></AccessControlPolicy>"
    ).encode()
    replies = [
        first_reply,
        (412, {}, b""),
        (200, version_headers, b""),
        (200, version_headers, b"ciphertext"),
        (200, version_headers, acl),
    ]
    transport, requests, delays = sdk_client(monkeypatch, replies)
    try:
        if public:
            with pytest.raises(ValueError, match="is not private"):
                backup._put_verified_central_object(transport, "archive", archive)
        else:
            backup._put_verified_central_object(transport, "archive", archive)
        assert [method for method, _ in requests] == ["PUT", "PUT", "HEAD", "GET", "GET"]
        assert requests[0] == requests[1]
        assert requests[-2][1].endswith("/archive?versionId=created-v1")
        assert "versionId=created-v1" in requests[-1][1] and "?acl" in requests[-1][1]
        assert delays == [delay] and replies == []
    finally:
        transport.close()


def test_delete_permission_failure_is_not_reconciled_or_repeated(monkeypatch):
    """A permission error must not enter the self-redirect recovery path."""
    replies = [(403, {}, b"")]
    client, requests, _ = sdk_client(monkeypatch, replies)
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": "retained-v1",
    }
    try:
        with pytest.raises(ClientError, match="403"):
            backup.SERIES.delete_central_version(client, version)
        assert len(requests) == 1 and requests[0][0] == "DELETE" and replies == []
    finally:
        client.close()


def test_retention_rejects_an_unowned_key_before_any_write(monkeypatch):
    """A valid version identity does not authorize another object namespace."""
    client, requests, _ = sdk_client(monkeypatch, [])
    try:
        with pytest.raises(ValueError, match="Invalid audit retention version"):
            backup.SERIES.delete_central_version(
                client, {"Key": "IHV/scientific-data", "VersionId": "retained-v1"}
            )
        assert requests == []
    finally:
        client.close()


@pytest.mark.parametrize("method", ["get_object", "delete_object"])
def test_central_foreign_redirect_is_not_followed(monkeypatch, method):
    """A different redirect target must not receive another signed request."""
    replies = [(302, {"location": "https://other.invalid/archive"}, b"")]
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        with pytest.raises(ClientError, match="302"):
            getattr(client, method)(
                Bucket=backup.BUCKET, Key="archive", VersionId="retained-v1"
            )
        assert len(requests) == 1 and delays == [] and replies == []
    finally:
        client.close()


@pytest.mark.parametrize("committed", [True, False])
def test_central_delete_repeats_only_after_exact_version_is_confirmed_present(
    monkeypatch, committed
):
    """The selected version's state must control every repeat deletion."""
    replies = [(302, {}, b"")]
    if not committed:
        replies.extend([(200, {"x-amz-version-id": "retained-v1"}, b""), (204, {}, b"")])
    replies.append((404, {}, b""))
    client, requests, _ = sdk_client(monkeypatch, replies)
    monkeypatch.setattr(archive_pair_retention.time, "sleep", lambda _: None)
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": "retained-v1",
    }
    try:
        backup.SERIES.delete_central_version(client, version)
        assert [method for method, _ in requests] == ["DELETE", "HEAD"] * (
            1 if committed else 2
        )
        assert all("versionId=retained-v1" in url for _, url in requests)
        assert replies == []
    finally:
        client.close()


@pytest.mark.parametrize(
    "readback,error",
    [
        ([(403, {}, b"")], ClientError),
        ([(302, {}, b"")] * 3, ClientError),
        ([(200, {"x-amz-version-id": "different-version"}, b"")], ValueError),
    ],
)
def test_unknown_delete_readback_never_repeats_the_write(monkeypatch, readback, error):
    """An unreadable or mismatched version must retain its failed qualification."""
    replies = [(302, {}, b""), *readback]
    client, requests, _ = sdk_client(monkeypatch, replies)
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": "retained-v1",
    }
    try:
        with pytest.raises(error):
            backup.SERIES.delete_central_version(client, version)
        assert sum(method == "DELETE" for method, _ in requests) == 1
        assert replies == []
    finally:
        client.close()


def test_permanent_delete_redirect_stops_after_three_verified_attempts(monkeypatch):
    """A retained target must not cause an unbounded deletion loop."""
    replies = [(302, {}, b""), (200, {"x-amz-version-id": "retained-v1"}, b"")] * 3
    client, requests, _ = sdk_client(monkeypatch, replies)
    monkeypatch.setattr(archive_pair_retention.time, "sleep", lambda _: None)
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": "retained-v1",
    }
    try:
        with pytest.raises(ClientError, match="302"):
            backup.SERIES.delete_central_version(client, version)
        assert [method for method, _ in requests] == ["DELETE", "HEAD"] * 3
        assert len({url for _, url in requests}) == 1 and replies == []
    finally:
        client.close()


def test_successful_delete_response_requires_absence_readback(monkeypatch):
    """A success response must not hide an existing selected version."""
    replies = [(204, {}, b""), (200, {"x-amz-version-id": "retained-v1"}, b"")]
    client, requests, _ = sdk_client(monkeypatch, replies)
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": "retained-v1",
    }
    try:
        with pytest.raises(ValueError, match="selected version present"):
            backup.SERIES.delete_central_version(client, version)
        assert [method for method, _ in requests] == ["DELETE", "HEAD"] and replies == []
    finally:
        client.close()


@pytest.mark.parametrize("identity", [None, "", "null", 1])
def test_invalid_retention_identity_is_rejected_before_any_write(monkeypatch, identity):
    """Retention must never issue an unversioned deletion."""
    client, requests, _ = sdk_client(monkeypatch, [])
    version = {
        "Key": backup.PREFIX + "alert-audit-20261001T000000Z-12345678.dump.age",
        "VersionId": identity,
    }
    try:
        with pytest.raises(ValueError, match="Invalid audit retention version"):
            backup.SERIES.delete_central_version(client, version)
        assert requests == []
    finally:
        client.close()


def test_central_conditional_put_waits_through_slow_down(monkeypatch, caplog):
    """A create-only PUT outlasts brief Central throttling on its original target."""
    replies = [SLOW_DOWN, SLOW_DOWN, SLOW_DOWN, (200, {"x-amz-version-id": "created-v1"}, b"")]
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        result = client.put_object(
            Bucket=backup.BUCKET, Key="archive", Body=b"ciphertext", IfNoneMatch="*"
        )
        assert result["VersionId"] == "created-v1"
        assert len(requests) == 4 and len(set(requests)) == 1
        assert delays == [2, 4, 8] and replies == []
        assert [
            record.message for record in caplog.records if "Central S3" in record.message
        ] == [
            f"Central S3 HTTP 503 operation=PutObject attempt={attempt} s3_request_id=tx503"
            for attempt in (1, 2, 3)
        ]
    finally:
        client.close()


@pytest.mark.parametrize("method", ["get_object", "put_object"])
def test_central_busy_retries_stop_after_five_requests(monkeypatch, method):
    """Throttling that outlasts about 30 seconds of waiting still fails the run."""
    replies = [SLOW_DOWN] * 5
    client, requests, delays = sdk_client(monkeypatch, replies)
    arguments = {"Bucket": backup.BUCKET, "Key": "archive"}
    if method == "put_object":
        arguments.update(Body=b"ciphertext", IfNoneMatch="*")
    try:
        with pytest.raises(ClientError, match="SlowDown"):
            getattr(client, method)(**arguments)
        assert len(requests) == 5 and len(set(requests)) == 1
        assert delays == [2, 4, 8, 16] and replies == []
    finally:
        client.close()


def test_central_busy_response_keeps_the_sdk_budget_for_an_unconditional_put(monkeypatch):
    """A write that cannot repeat safely gets no extra Central busy retries."""
    replies = [SLOW_DOWN] * 3
    client, requests, delays = sdk_client(monkeypatch, replies)
    try:
        with pytest.raises(ClientError, match="SlowDown"):
            client.put_object(Bucket=backup.BUCKET, Key="archive", Body=b"ciphertext")
        assert len(requests) == 3 and replies == []
        assert all(delay < 2 for delay in delays)
    finally:
        client.close()
