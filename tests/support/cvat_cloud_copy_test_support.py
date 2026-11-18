"""Provide local anonymous denial, versioned stores, and fresh cloud-copy fixtures."""

import hashlib
from io import BytesIO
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
        """Deny anonymous HTTP locally with the required 403 response."""
        raise urllib.error.HTTPError(request.full_url, 403, "denied", {}, BytesIO())

    monkeypatch.setattr(cloud.urllib.request, "urlopen", deny)


class Store:
    """Keep object versions separate and record mutation requests."""

    def __init__(self, endpoint, objects=None):
        """Set endpoint, versioned bytes, request logs, and privacy fault controls."""
        self.meta = SimpleNamespace(endpoint_url="https://" + endpoint)
        self.objects = objects or {}
        self.puts = []
        self.reads = []
        self.versioning = "Enabled"
        self.public = False
        self.corrupt = False

    def get_bucket_versioning(self, **request):
        """Return the configured versioning state without a remote read."""
        return {"Status": self.versioning}

    def head_object(self, **request):
        """Find a stored version for the requested key or return NotFound."""
        for key, version in self.objects:
            if key == request["Key"]:
                return {"VersionId": version}
        raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def get_object(self, **request):
        """Record the selected version and optionally corrupt returned bytes."""
        self.reads.append(request)
        data = self.objects[request["Key"], request["VersionId"]]
        if self.corrupt:
            data = b"bad"
        return {"VersionId": request["VersionId"], "Body": BytesIO(data)}

    def put_object(self, **request):
        """Consume the complete supplied body and retain a destination version."""
        self.puts.append(request)
        body = request["Body"]
        data = body if isinstance(body, bytes) else body.read()
        self.objects[request["Key"], "dest-v1"] = data
        return {"VersionId": "dest-v1"}

    def get_object_acl(self, **request):
        """Return private ownership or an injected AllUsers grant for rejection."""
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
    """Build fresh West source and East destination stores with one exact source version."""
    return Store("west", {(ROW["key"], ROW["versionId"]): CONTENT}), Store("east")


__all__ = ["CONTENT", "ROW", "Store", "anonymous_denied", "stores"]
