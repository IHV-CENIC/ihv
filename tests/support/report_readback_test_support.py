"""Provide fresh version rows, response bodies, and checkpoint stores for readback tests."""

from datetime import datetime, timezone
import hashlib
from io import BytesIO

from storage.recovery.mirror import report_readback_core as core


def row(name="report.json", payload=b"sample", version="current"):
    """Build one fresh selected version row with an exact byte count and ETag."""
    return {
        "name": name,
        "versionId": version,
        "bytes": len(payload),
        "etag": '"' + hashlib.md5(payload).hexdigest() + '"',
        "modified": "2026-10-10T00:00:00+00:00",
    }


def version(name, *, latest=True, version_id="current"):
    """Build one listed current or historical object version for inventory tests."""
    r = row(name, version=version_id)
    return {
        "Key": core.REPORT_PREFIX + name,
        "VersionId": version_id,
        "Size": r["bytes"],
        "ETag": r["etag"],
        "LastModified": datetime.now(timezone.utc),
        "IsLatest": latest,
    }


class CheckpointStore:
    """Keep immutable fake object versions while exercising the real checkpoint owner."""

    def __init__(self):
        """Start an empty version store, request log, and readback fault switch."""
        self.objects = {}
        self.calls = []
        self.wrong_readback = False

    def put_object(self, **request):
        """Require private ACL and retain the body under a fresh version."""
        assert request["ACL"] == "private"
        version_id = str(len(self.objects) + 1)
        self.objects[(request["Key"], version_id)] = request["Body"]
        return {"VersionId": version_id}

    def get_object(self, **request):
        """Log the selected read and optionally return a wrong version identity."""
        self.calls.append(request)
        data = self.objects[(request["Key"], request["VersionId"])]
        return {
            "VersionId": "wrong" if self.wrong_readback else request["VersionId"],
            "ContentLength": len(data),
            "Body": BytesIO(data),
        }


__all__ = ["CheckpointStore", "row", "version"]
