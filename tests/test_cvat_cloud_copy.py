"""Falsify exact-version cloud copying, private publication, and receipt ordering."""

from io import BytesIO
import hashlib
from types import SimpleNamespace
import urllib.error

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
