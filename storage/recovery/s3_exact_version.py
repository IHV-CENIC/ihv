"""Identify, read in full, and check the privacy of one S3 object version.

The backup modules check each object that they read or publish. A stored version ID is a
non-empty string other than ``"null"``. S3 gives ``"null"`` to an object written while
versioning was off. A readback names the exact version when one is known and rejects a response
for another version. It streams the body in 1 MiB chunks and stops as soon as the body passes
its expected size. The private check accepts only owner grants with ``FULL_CONTROL``. Error
messages name no key or version, because the coordinated backup copies the text of each
``ValueError`` into its failure record.
"""

from __future__ import annotations

from contextlib import closing
import hashlib
from pathlib import Path
from typing import Any, BinaryIO, TypeIs


_CHUNK_BYTES = 1024 * 1024


def is_stored_version(version: object) -> TypeIs[str]:
    """Return whether a version ID names one stored S3 object version.

    Args:
        version: ``VersionId`` from an S3 response, or ``versionId`` from a receipt or
            inventory row. S3 can leave it out, leave it empty, or give ``"null"``.

    Returns:
        ``True`` for a non-empty string other than ``"null"``.
    """

    return isinstance(version, str) and version not in {"", "null"}


def read_version(
    client: Any,
    bucket: str,
    key: str,
    version: str | None,
    size: int,
    output: BinaryIO | None = None,
) -> str:
    """Read one complete object of a known size and return its SHA-256.

    Args:
        client: S3 client for the region that holds the object.
        bucket: Bucket that holds the object.
        key: Object key.
        version: Exact version ID, or ``None`` to read the current version.
        size: Expected byte count of the body.
        output: Stream that receives each chunk after its byte count passes, if given.

    Returns:
        Hex SHA-256 of the body.

    Raises:
        ValueError: If the response is for another version, or the body is longer or
            shorter than ``size``.
    """

    request = {"Bucket": bucket, "Key": key}
    if version is not None:
        request["VersionId"] = version
    response = client.get_object(**request)
    count, digest = 0, hashlib.sha256()
    with closing(response["Body"]) as body:
        if version is not None and response.get("VersionId") != version:
            raise ValueError("S3 readback returned another version")
        for chunk in iter(lambda: body.read(_CHUNK_BYTES), b""):
            count += len(chunk)
            if count > size:
                raise ValueError(f"S3 readback exceeds {size} bytes")
            digest.update(chunk)
            if output is not None:
                output.write(chunk)
    if count != size:
        raise ValueError(f"S3 readback has {count} of {size} bytes")
    return digest.hexdigest()


def verify_version(
    client: Any, bucket: str, key: str, version: str | None, expected: bytes | Path
) -> None:
    """Require that one complete readback holds the expected bytes or file content.

    Args:
        client: S3 client for the region that holds the object.
        bucket: Bucket that holds the object.
        key: Object key.
        version: Exact version ID, or ``None`` to read the current version.
        expected: Bytes that were written, or the local file that was uploaded.

    Raises:
        ValueError: If ``read_version`` rejects the readback, or its SHA-256 differs.
    """

    if isinstance(expected, Path):
        with expected.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        size = expected.stat().st_size
    else:
        checksum, size = hashlib.sha256(expected).hexdigest(), len(expected)
    if read_version(client, bucket, key, version, size) != checksum:
        raise ValueError("S3 readback differs from the expected bytes")


def require_private_version(client: Any, bucket: str, key: str, version: str) -> None:
    """Require that only the owner holds a grant, with ``FULL_CONTROL``, on one version.

    Args:
        client: S3 client for the region that holds the object.
        bucket: Bucket that holds the object.
        key: Object key.
        version: Exact version ID.

    Raises:
        ValueError: If the ACL has no owner or no grant, or any grant goes to another
            grantee or gives another permission.
    """

    acl = client.get_object_acl(Bucket=bucket, Key=key, VersionId=version)
    owner, grants = acl.get("Owner", {}).get("ID"), acl.get("Grants", [])
    if (
        not owner
        or not grants
        or any(
            grant.get("Grantee", {}).get("Type") != "CanonicalUser"
            or grant["Grantee"].get("ID") != owner
            or grant.get("Permission") != "FULL_CONTROL"
            for grant in grants
        )
    ):
        raise ValueError("S3 object version is not private")


__all__ = ["is_stored_version", "read_version", "require_private_version", "verify_version"]
