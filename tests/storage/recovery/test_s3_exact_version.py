"""Tests for the shared exact-version readback and private-version checks."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import pytest

from storage.recovery import s3_exact_version as exact


EXPECTED = b"expected content"
# The failure record of the coordinated backup copies each ValueError text, so no message may
# name the key or the version.
KEY, VERSION = "_cvat/data/private-frame.png", "version-v1"


class Client:
    """Serve one body and record each request."""

    def __init__(self, body: Any, version: str | None = None) -> None:
        self.body, self.version, self.requests = body, version, []

    def get_object(self, **request: Any) -> dict[str, Any]:
        self.requests.append(request)
        response = {"Body": self.body}
        if self.version is not None:
            response["VersionId"] = self.version
        return response


@pytest.mark.parametrize(
    ("version", "stored"),
    [(VERSION, True), ("null", False), ("", False), (None, False), (1, False)],
)
def test_stored_version_excludes_empty_and_null(version: object, stored: bool) -> None:
    """S3 gives "null" to an object written while versioning was off."""

    assert exact.is_stored_version(version) is stored


@pytest.mark.parametrize(
    ("actual", "message"),
    [
        (b"expected contenX", "differs from the expected bytes"),
        (b"truncated", "has 9 of 16 bytes"),
        (EXPECTED + b"!", "exceeds 16 bytes"),
    ],
    ids=["content", "short", "long"],
)
def test_corrupt_readback_closes_stream_and_rejects_success(
    actual: bytes, message: str
) -> None:
    """A completed upload cannot qualify a backup when full remote bytes differ."""
    client = Client(io.BytesIO(actual))
    with pytest.raises(ValueError, match="S3 readback " + message) as error:
        exact.verify_version(client, "bucket", KEY, version=None, expected=EXPECTED)
    assert KEY not in str(error.value)
    assert client.requests == [{"Bucket": "bucket", "Key": KEY}]
    assert client.body.closed


def test_verified_readback_accepts_file_content(tmp_path: Path) -> None:
    """Compare full file content and close the remote response after a matching download."""
    archive = tmp_path / "ciphertext"
    archive.write_bytes(b"age-encryption.org/v1\nexample")
    client = Client(io.BytesIO(archive.read_bytes()), version="v1")
    exact.verify_version(client, "bucket", "key", "v1", archive)
    assert client.requests == [{"Bucket": "bucket", "Key": "key", "VersionId": "v1"}]
    assert client.body.closed


@pytest.mark.parametrize("returned", [None, "v2"])
def test_exact_readback_rejects_a_response_for_another_version(returned: str | None) -> None:
    """A named version must come back with the same version identity."""
    client = Client(io.BytesIO(EXPECTED), version=returned)
    with pytest.raises(ValueError, match="returned another version") as error:
        exact.read_version(client, "bucket", KEY, VERSION, len(EXPECTED))
    assert KEY not in str(error.value) and VERSION not in str(error.value)
    assert client.body.closed


def test_readback_stops_at_the_first_chunk_past_its_size() -> None:
    """An oversized body must not be read to its end before the readback fails."""

    class EndlessBody(io.RawIOBase):
        reads = 0

        def read(self, size: int = -1) -> bytes:
            self.reads += 1
            return b"x" * size

    body = EndlessBody()
    with pytest.raises(ValueError, match="exceeds 3 bytes"):
        exact.read_version(Client(body), "bucket", "key", None, 3)
    assert body.reads == 1 and body.closed


def test_readback_stages_each_chunk_and_returns_its_digest() -> None:
    """A staged readback writes the verified bytes and returns their SHA-256."""
    output = io.BytesIO()
    checksum = exact.read_version(
        Client(io.BytesIO(EXPECTED), version="v1"),
        "bucket",
        "key",
        "v1",
        len(EXPECTED),
        output,
    )
    assert checksum == hashlib.sha256(EXPECTED).hexdigest()
    assert output.getvalue() == EXPECTED


class AclClient:
    """Serve one ACL and record each request."""

    def __init__(self, acl: dict[str, Any]) -> None:
        self.acl, self.requests = acl, []

    def get_object_acl(self, **request: Any) -> dict[str, Any]:
        self.requests.append(request)
        return self.acl


OWNER_GRANT = {
    "Grantee": {"Type": "CanonicalUser", "ID": "owner"},
    "Permission": "FULL_CONTROL",
}


@pytest.mark.parametrize(
    "acl",
    [
        {"Grants": [OWNER_GRANT]},
        {"Owner": {"ID": "owner"}, "Grants": []},
        {"Owner": {"ID": "owner"}, "Grants": [OWNER_GRANT, {**OWNER_GRANT, "Grantee": {}}]},
        {
            "Owner": {"ID": "owner"},
            "Grants": [{**OWNER_GRANT, "Grantee": {"Type": "CanonicalUser", "ID": "other"}}],
        },
        {
            "Owner": {"ID": "owner"},
            "Grants": [
                {"Grantee": {"Type": "Group", "URI": "AllUsers"}, "Permission": "READ"}
            ],
        },
        {"Owner": {"ID": "owner"}, "Grants": [{**OWNER_GRANT, "Permission": "READ"}]},
    ],
    ids=["no-owner", "no-grant", "no-grantee", "other-user", "public", "owner-read"],
)
def test_private_version_rejects_each_grant_beyond_owner_full_control(
    acl: dict[str, Any],
) -> None:
    """Only one owner FULL_CONTROL grant proves that a stored version is private."""
    with pytest.raises(ValueError, match="S3 object version is not private") as error:
        exact.require_private_version(AclClient(acl), "bucket", KEY, VERSION)
    assert KEY not in str(error.value) and VERSION not in str(error.value)


def test_private_version_reads_the_exact_version_acl() -> None:
    """The check reads the ACL of the named version, not the current one."""
    client = AclClient({"Owner": {"ID": "owner"}, "Grants": [OWNER_GRANT]})
    exact.require_private_version(client, "bucket", "key", "v1")
    assert client.requests == [{"Bucket": "bucket", "Key": "key", "VersionId": "v1"}]
