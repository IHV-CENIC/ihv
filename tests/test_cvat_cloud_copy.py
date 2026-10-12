"""Falsify exact-version cloud copying, private publication, and receipt ordering."""

from io import BytesIO
import hashlib
import json
from types import SimpleNamespace
import urllib.error

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError
import pytest

from storage.recovery import cvat_cloud_copy as cloud


CONTENT = b"original frame"
ROW = {
    "key": "_cvat/task/frame.png",
    "versionId": "source-v1",
    "bytes": len(CONTENT),
    "sha256": hashlib.sha256(CONTENT).hexdigest(),
}


@pytest.mark.parametrize(
    "change",
    [
        {"status": 403},
        {"status": 500},
        {"operation": "PutObject"},
        {"operation": "DeleteObject"},
        {"method": "PUT"},
        {"url": "https://s3-east.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "https://s3-west.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "http://s3-central.nrp-nautilus.io/ihv-cenic?versioning"},
        {"url": "https://s3-central.nrp-nautilus.io:444/ihv-cenic?versioning"},
        {"url": "https://name@s3-central.nrp-nautilus.io/ihv-cenic?versioning"},
        {"location": "https://other.example/ihv-cenic?versioning"},
        {"location": "https://s3-central.nrp-nautilus.io/ihv-cenic/other"},
        {"location": None},
    ],
)
def test_central_retry_rejects_other_failures_and_targets(change):
    """A retry must retain the exact secure Central read and its finite budget."""
    url = "https://s3-central.nrp-nautilus.io/ihv-cenic?versioning"
    values = {
        "status": 302,
        "attempt": 1,
        "operation": "GetBucketVersioning",
        "method": "GET",
        "url": url,
        "location": url,
        **change,
    }
    assert (
        cloud._central_read_retry(
            (
                SimpleNamespace(
                    status_code=values["status"], headers={"location": values["location"]}
                ),
                {},
            ),
            values["attempt"],
            SimpleNamespace(name=values["operation"]),
            {"url": values["url"], "method": values["method"]},
        )
        is None
    )


def test_central_retry_ignores_transport_exceptions():
    assert cloud._central_read_retry(None, 1, SimpleNamespace(), {}) is None


@pytest.mark.parametrize("statuses", [[302, 302, 200], [302, 302, 302]])
@pytest.mark.parametrize(
    "operation",
    [
        "get_bucket_versioning",
        "head_object",
        "get_object",
        "get_object_acl",
        "list_object_versions",
    ],
)
def test_actual_sdk_retries_same_central_read_then_stops(monkeypatch, statuses, operation):
    """The installed SDK must retry the same URL twice, then succeed or fail."""
    requests, delays = [], []
    client = boto3.client(
        "s3",
        endpoint_url="https://s3-central.nrp-nautilus.io",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        config=Config(retries={"total_max_attempts": 1}, s3={"addressing_style": "path"}),
    )
    client.meta.events.register_first("needs-retry.s3", cloud._central_read_retry)

    class Raw:
        def __init__(self, data):
            self.body = BytesIO(data)

        def stream(self):
            yield self.body.read()

        def read(self, amount=None):
            return self.body.read(amount)

        def close(self):
            self.body.close()

    def send(request):
        requests.append((request.method, request.url))
        status = statuses[len(requests) - 1]
        xml = (
            b"<VersioningConfiguration>"
            + b"<Status>Enabled</Status>"
            + b"</VersioningConfiguration>"
        )
        if operation == "list_object_versions":
            xml = b"<ListVersionsResult><IsTruncated>false</IsTruncated></ListVersionsResult>"
        data = b"" if status == 302 else xml
        headers = {"content-length": str(len(data))}
        if status == 302:
            headers["location"] = request.url
        return AWSResponse(request.url, status, headers, Raw(data))

    monkeypatch.setattr(client._endpoint.http_session, "send", send)
    monkeypatch.setattr("botocore.endpoint.time", SimpleNamespace(sleep=delays.append))
    try:
        arguments = {"Bucket": cloud.BUCKET}
        if operation == "list_object_versions":
            arguments.update(
                Prefix="reports/", KeyMarker="last key", VersionIdMarker="last-version"
            )
        elif operation != "get_bucket_versioning":
            arguments.update(
                Key="_backups/cvat_cloud/v1/objects/hash", VersionId="retained-v1"
            )
        if statuses[-1] == 200:
            result = getattr(client, operation)(**arguments)
            assert result["ResponseMetadata"]["HTTPStatusCode"] == 200
            if "Body" in result:
                result["Body"].close()
        else:
            with pytest.raises(ClientError) as failure:
                getattr(client, operation)(**arguments)
            assert failure.value.response["Error"]["Code"] == "302"
        assert len(requests) == 3 and len(set(requests)) == 1
        assert requests[0][0] == ("HEAD" if operation == "head_object" else "GET")
        assert requests[0][1].startswith("https://s3-central.nrp-nautilus.io/ihv-cenic")
        if operation == "list_object_versions":
            assert "key-marker=last%20key" in requests[0][1]
            assert "version-id-marker=last-version" in requests[0][1]
            if statuses[-1] == 200:
                assert result["IsTruncated"] is False
        elif operation != "get_bucket_versioning":
            assert "versionId=retained-v1" in requests[0][1]
        assert delays == [0.25, 0.5]
    finally:
        client.close()


@pytest.mark.parametrize("region", ["central", "east"])
def test_cli_installs_redirect_retry_only_on_central_destination(
    monkeypatch, tmp_path, region
):
    """The CLI must leave West and East policies unchanged."""
    clients = []

    class Client:
        def __init__(self, endpoint):
            self.registrations = []
            self.meta = SimpleNamespace(
                endpoint_url=endpoint,
                events=SimpleNamespace(
                    register_first=lambda *args, **kwargs: self.registrations.append(
                        (args, kwargs)
                    )
                ),
            )

        def close(self):
            pass

    def create(_service, endpoint_url, config):
        client = Client(endpoint_url)
        clients.append(client)
        return client

    inventory, receipt = tmp_path / "inventory.json", tmp_path / "receipt.json"
    inventory.write_text("[]")
    monkeypatch.setattr(boto3, "client", create)
    monkeypatch.setattr(cloud, "copy_inventory", lambda *args: {"objects": [], "bytes": 0})
    monkeypatch.setattr("sys.argv", ["copy", str(inventory), region, str(receipt)])
    cloud.main()
    assert clients[0].registrations == []
    expected = [
        (("needs-retry.s3", cloud._central_read_retry), {"unique_id": "cvat-central-read-302"})
    ]
    assert clients[1].registrations == (expected if region == "central" else [])


@pytest.fixture(autouse=True)
def anonymous_denied(monkeypatch):
    """Keep anonymous HTTP requests local while simulating the required denial."""

    def deny(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, BytesIO())

    monkeypatch.setattr(cloud.urllib.request, "urlopen", deny)


@pytest.mark.parametrize("status", [200, 404])
def test_acl_alone_cannot_accept_anonymous_access(monkeypatch, status):
    source, destination = stores()

    def answer(request, timeout):
        if status == 404:
            raise urllib.error.HTTPError(request.full_url, 404, "missing", {}, BytesIO())
        return BytesIO()

    monkeypatch.setattr(cloud.urllib.request, "urlopen", answer)
    with pytest.raises(ValueError, match="anonymous"):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)


def test_private_version_cannot_hide_a_public_live_key(monkeypatch):
    """A live read and a version read can have different policy permissions."""
    source, destination = stores()

    def answer(request, timeout):
        if "versionId=" in request.full_url:
            raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, BytesIO())
        return BytesIO()

    monkeypatch.setattr(cloud.urllib.request, "urlopen", answer)
    with pytest.raises(ValueError, match="anonymous"):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)


class Store:
    """Keep object versions separate and record mutation requests."""

    def __init__(self, endpoint, objects=None):
        self.meta = SimpleNamespace(endpoint_url="https://" + endpoint)
        self.objects = objects or {}
        self.puts = []
        self.reads = []
        self.versioning = "Enabled"
        self.public = False
        self.corrupt = False

    def get_bucket_versioning(self, **request):
        return {"Status": self.versioning}

    def head_object(self, **request):
        for key, version in self.objects:
            if key == request["Key"]:
                return {"VersionId": version}
        raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def get_object(self, **request):
        self.reads.append(request)
        data = self.objects[request["Key"], request["VersionId"]]
        if self.corrupt:
            data = b"bad"
        return {"VersionId": request["VersionId"], "Body": BytesIO(data)}

    def put_object(self, **request):
        self.puts.append(request)
        body = request["Body"]
        data = body if isinstance(body, bytes) else body.read()
        self.objects[request["Key"], "dest-v1"] = data
        return {"VersionId": "dest-v1"}

    def get_object_acl(self, **request):
        grant = (
            {"Type": "Group", "URI": "AllUsers"}
            if self.public
            else {"Type": "CanonicalUser", "ID": "owner"}
        )
        return {
            "Owner": {"ID": "owner"},
            "Grants": [{"Grantee": grant, "Permission": "FULL_CONTROL"}],
        }


def stores():
    return Store("west", {(ROW["key"], ROW["versionId"]): CONTENT}), Store("east")


def bundle_inputs(tmp_path, region="east"):
    source, destination = stores()
    source.meta.endpoint_url = "https://s3-west.nrp-nautilus.io"
    destination.meta.endpoint_url = f"https://s3-{region}.nrp-nautilus.io"
    receipt = cloud.copy_inventory(source, destination, [ROW], region)
    import json

    capture = {
        "sourceUnchanged": True,
        "applicationRestoreQualified": False,
        "cloudObjects": 1,
        "cloudBytes": len(CONTENT),
        "cloudInventorySha256": hashlib.sha256(
            json.dumps([ROW], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    archive = tmp_path / "bundle.age"
    archive.write_bytes(b"age-encryption.org/v1\nsynthetic ciphertext")
    return destination, archive, capture, receipt


@pytest.mark.parametrize("region", ["east", "central"])
def test_bundle_receipt_follows_private_cloud_and_ciphertext_readback(tmp_path, region):
    destination, archive, capture, receipt = bundle_inputs(tmp_path, region)
    result = cloud.publish_bundle(destination, archive, capture, receipt)
    assert result["kind"] == "coordinated-cvat-recovery"
    assert result["region"] == region
    assert not result["applicationRestoreQualified"]
    assert result["cloudReceiptVersionId"] == receipt["receiptVersionId"]
    assert result["bundleSha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert destination.puts[-1]["Key"] == result["receiptKey"]


@pytest.mark.parametrize(
    ("region", "endpoint_region"),
    [
        ("east", "central"),
        ("central", "east"),
        ("east", "west"),
        ("central", "west"),
        ("west", "west"),
        ("pacific", "pacific"),
    ],
)
def test_bundle_rejects_valid_receipt_with_unqualified_region_pair(
    tmp_path, region, endpoint_region
):
    destination, archive, capture, receipt = bundle_inputs(tmp_path)
    destination.meta.endpoint_url = f"https://s3-{endpoint_region}.nrp-nautilus.io"
    payload = {
        k: v
        for k, v in receipt.items()
        if k not in {"receiptKey", "receiptVersionId", "receiptSha256"}
    }
    payload.update(region=region, destinationEndpoint=destination.meta.endpoint_url)
    body = json.dumps(payload, sort_keys=True).encode()
    checksum = hashlib.sha256(body).hexdigest()
    key = cloud.PREFIX + "receipts/" + checksum + ".json"
    receipt = {
        **payload,
        "receiptKey": key,
        "receiptVersionId": "dest-v1",
        "receiptSha256": checksum,
    }
    destination.objects[key, "dest-v1"] = body
    before = len(destination.puts)
    with pytest.raises(ValueError, match="Unexpected coordinated recovery"):
        cloud.publish_bundle(destination, archive, capture, receipt)
    assert len(destination.puts) == before


@pytest.mark.parametrize("region", ["east", "central"])
@pytest.mark.parametrize(
    "fault", ["plaintext", "versions", "public", "receipt", "region", "endpoint"]
)
def test_bad_bundle_cannot_publish_a_completion_receipt(tmp_path, fault, region):
    destination, archive, capture, receipt = bundle_inputs(tmp_path, region)
    before = len(destination.puts)
    if fault == "plaintext":
        archive.write_bytes(b"plaintext database")
    elif fault == "versions":
        capture["cloudInventorySha256"] = "b" * 64
    elif fault == "public":
        destination.public = True
    elif fault == "receipt":
        receipt["receiptVersionId"] = "wrong"
    elif fault == "region":
        receipt["region"] = "west"
    else:
        destination.meta.endpoint_url = "https://s3-west.nrp-nautilus.io"
    with pytest.raises((ValueError, KeyError)):
        cloud.publish_bundle(destination, archive, capture, receipt)
    assert len(destination.puts) == before


def test_complete_copy_keeps_source_version_and_private_receipt():
    source, destination = stores()
    receipt = cloud.copy_inventory(source, destination, [ROW], "east")
    assert source.puts == []
    assert source.reads[0]["VersionId"] == "source-v1"
    assert receipt["objects"][0]["destinationVersionId"] == "dest-v1"
    assert receipt["bytes"] == len(CONTENT)
    assert receipt["applicationRestoreQualified"] is False
    assert all(p["ACL"] == "private" and p["IfNoneMatch"] == "*" for p in destination.puts)
    assert destination.puts[-1]["Key"] == receipt["receiptKey"]
    assert destination.reads[-1]["VersionId"] == receipt["receiptVersionId"]


def test_existing_object_is_fully_read_without_object_upload():
    source, destination = stores()
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    destination.objects[key, "retained"] = CONTENT
    result = cloud.copy_inventory(source, destination, [ROW], "east")
    assert result["objects"][0]["destinationVersionId"] == "retained"
    assert len(destination.puts) == 1
    assert destination.reads[0] == {
        "Bucket": cloud.BUCKET,
        "Key": key,
        "VersionId": "retained",
    }


class UncertainStore(Store):
    """Consume a PUT body, optionally commit it, then lose its response."""

    def __init__(self, *, commit=True, failures=1, code="302", operation="PutObject"):
        super().__init__("s3-central.nrp-nautilus.io")
        self.commit = commit
        self.failures = failures
        self.code = code
        self.operation = operation
        self.attempts = {}
        self.bodies = []
        self.heads = 0

    def head_object(self, **request):
        self.heads += 1
        return super().head_object(**request)

    def put_object(self, **request):
        key, body = request["Key"], request["Body"]
        self.puts.append(request)
        data = body if isinstance(body, bytes) else body.read()
        self.bodies.append(data)
        self.attempts[key] = self.attempts.get(key, 0) + 1
        if self.attempts[key] <= self.failures:
            if self.commit:
                self.objects[key, "committed-v1"] = data
            raise ClientError(
                {
                    "Error": {"Code": self.code},
                    "ResponseMetadata": {"HTTPStatusCode": int(self.code)},
                },
                self.operation,
            )
        self.objects[key, "returned-v1"] = data
        return {"VersionId": "returned-v1"}


def test_lost_object_and_receipt_responses_are_fully_reconciled(monkeypatch):
    """A committed body needs full proof rather than a second PUT."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    source, _ = stores()
    destination = UncertainStore()
    result = cloud.copy_inventory(source, destination, [ROW], "central")
    assert len(destination.puts) == 2
    assert result["objects"][0]["destinationVersionId"] == "committed-v1"
    assert result["receiptVersionId"] == "committed-v1"
    assert destination.bodies[0] == CONTENT
    assert destination.reads[-1]["Key"] == result["receiptKey"]
    assert all(request["VersionId"] == "committed-v1" for request in destination.reads)
    assert source.puts == []
    assert all(request["ACL"] == "private" for request in destination.puts)
    assert all(request["IfNoneMatch"] == "*" for request in destination.puts)


@pytest.mark.parametrize("streaming", [False, True])
def test_uncertain_absent_object_retries_same_complete_body(monkeypatch, streaming):
    """Every new PUT must rewind its verified body after a consumed failed request."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    destination = UncertainStore(commit=False, failures=2)
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    body = BytesIO(CONTENT) if streaming else CONTENT
    assert (
        cloud._publish_private(destination, key, body, len(CONTENT), ROW["sha256"])
        == "returned-v1"
    )
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 3
    assert delays == [0.25, 0.5]
    assert len(destination.reads) == 1


def test_persistent_uncertain_absence_stops_after_three_put_calls(monkeypatch):
    """The final HEAD may reconcile a commit, but it cannot start a fourth PUT."""
    delays = []
    monkeypatch.setattr(cloud.time, "sleep", delays.append)
    source, _ = stores()
    destination = UncertainStore(commit=False, failures=100)
    with pytest.raises(ClientError) as failure:
        cloud.copy_inventory(source, destination, [ROW], "central")
    assert failure.value.operation_name == "PutObject"
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 4
    assert delays == [0.25, 0.5]
    assert not any("/receipts/" in request["Key"] for request in destination.puts)


def test_final_metadata_check_can_qualify_the_third_unconfirmed_put(monkeypatch):
    """A final committed version needs full proof without a fourth write."""
    monkeypatch.setattr(cloud.time, "sleep", lambda _: None)

    class FinalCommitStore(UncertainStore):
        def put_object(self, **request):
            self.commit = self.attempts.get(request["Key"], 0) == 2
            return super().put_object(**request)

    destination = FinalCommitStore(failures=100)
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    version = cloud._publish_private(
        destination, key, BytesIO(CONTENT), len(CONTENT), ROW["sha256"]
    )
    assert version == "committed-v1"
    assert destination.bodies == [CONTENT] * 3
    assert destination.heads == 4
    assert destination.reads == [{"Bucket": cloud.BUCKET, "Key": key, "VersionId": version}]


@pytest.mark.parametrize(
    "code,operation", [("403", "PutObject"), ("500", "PutObject"), ("302", "HeadBucket")]
)
def test_other_write_failures_are_not_reconciled(monkeypatch, code, operation):
    destination = UncertainStore(commit=False, code=code, operation=operation)
    monkeypatch.setattr(
        cloud.time, "sleep", lambda _: pytest.fail("Unexpected application retry")
    )
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    with pytest.raises(ClientError):
        cloud._publish_private(destination, key, CONTENT, len(CONTENT), ROW["sha256"])
    assert len(destination.puts) == 1 and destination.heads == 1


def test_uncertain_write_in_another_region_keeps_existing_failure(monkeypatch):
    destination = UncertainStore(commit=False)
    destination.meta.endpoint_url = "https://s3-east.nrp-nautilus.io"
    monkeypatch.setattr(
        cloud.time, "sleep", lambda _: pytest.fail("Unexpected application retry")
    )
    key = cloud.PREFIX + "objects/" + ROW["sha256"]
    with pytest.raises(ClientError):
        cloud._publish_private(destination, key, CONTENT, len(CONTENT), ROW["sha256"])
    assert len(destination.puts) == 1 and destination.heads == 1


@pytest.mark.parametrize(
    "fault", ["corrupt", "public", "unversioned", "wrong-version", "anonymous"]
)
def test_uncertain_committed_object_still_requires_full_private_proof(monkeypatch, fault):
    destination = UncertainStore()
    monkeypatch.setattr(cloud.time, "sleep", lambda _: None)
    if fault == "corrupt":
        destination.corrupt = True
    elif fault == "public":
        destination.public = True
    elif fault == "unversioned":
        monkeypatch.setattr(
            destination,
            "head_object",
            lambda **_: {"VersionId": "null"} if destination.puts else None,
        )
    elif fault == "wrong-version":
        original = destination.get_object
        monkeypatch.setattr(
            destination,
            "get_object",
            lambda **args: {**original(**args), "VersionId": "wrong"},
        )
    else:
        monkeypatch.setattr(cloud.urllib.request, "urlopen", lambda *args, **kwargs: BytesIO())
    source, _ = stores()
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [ROW], "central")
    assert len(destination.puts) == 1
    assert not any("/receipts/" in request["Key"] for request in destination.puts)


def test_publication_rejects_non_content_addressed_key():
    destination = UncertainStore()
    with pytest.raises(ValueError, match="content-addressed"):
        cloud._publish_private(
            destination, "_cvat/production", CONTENT, len(CONTENT), ROW["sha256"]
        )
    assert destination.puts == [] and destination.heads == 0


def test_existing_receipt_is_reused_only_after_every_object_is_verified():
    source, destination = stores()
    first = cloud.copy_inventory(source, destination, [ROW], "east")
    destination.puts.clear()
    destination.reads.clear()
    second = cloud.copy_inventory(source, destination, [ROW], "east")
    assert second == first and destination.puts == []
    assert destination.reads[0]["Key"] == first["objects"][0]["destinationKey"]
    assert destination.reads[-1]["Key"] == first["receiptKey"]


@pytest.mark.parametrize(
    "failure",
    ["source-corrupt", "destination-corrupt", "public", "unversioned", "same-endpoint"],
)
def test_failure_cannot_publish_a_receipt(failure):
    source, destination = stores()
    if failure == "source-corrupt":
        source.corrupt = True
    elif failure == "destination-corrupt":
        destination.corrupt = True
    elif failure == "public":
        destination.public = True
    elif failure == "unversioned":
        destination.versioning = "Suspended"
    else:
        destination.meta.endpoint_url = source.meta.endpoint_url
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [ROW], "east")
    assert not any("/receipts/" in p["Key"] for p in destination.puts)
    assert source.puts == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("key", "_cvat/../secret"),
        ("versionId", "null"),
        ("bytes", cloud.MAX_OBJECT_BYTES + 1),
        ("sha256", "not-a-hash"),
    ],
)
def test_invalid_inventory_fails_before_any_request(field, value):
    source, destination = stores()
    with pytest.raises(ValueError):
        cloud.copy_inventory(source, destination, [{**ROW, field: value}], "east")
    assert source.reads == destination.reads == destination.puts == []


def test_wrong_read_version_closes_stream():
    body = BytesIO(CONTENT)
    client = SimpleNamespace(get_object=lambda **kwargs: {"VersionId": "wrong", "Body": body})
    with pytest.raises(ValueError, match="another version"):
        cloud.read_verified(client, ROW["key"], "source-v1", len(CONTENT), ROW["sha256"])
    assert body.closed
