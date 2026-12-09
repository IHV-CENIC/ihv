"""Keep the newest complete archive and receipt pairs under one private S3 prefix.

The alert-audit and CVAT backend backups publish each encrypted archive with a
``.receipt.json`` object. A pair is complete when the latest version of both keys exists.
Retention keeps the current pair and the newest other complete pairs. It deletes each version
of an older complete pair by its explicit version ID. Partial pairs, unversioned objects, and
keys outside the naming rule stay. Central can answer a delete with a redirect to the same
URL, so a Central delete reads the exact version back before it accepts or repeats the delete.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re
import time
from typing import Any


RECEIPT_SUFFIX = ".receipt.json"
CENTRAL_DELETE_ATTEMPTS = 3
_ABSENT_CODES = frozenset({"404", "NoSuchKey", "NoSuchVersion", "NotFound"})
_UNVERSIONED = frozenset({"", "null"})
_REGIONS = frozenset({"west", "central", "east"})


def _is_absent(response: object) -> bool:
    """Return whether an S3 error response says the exact version does not exist.

    Args:
        response: ``response`` attribute of the readback error, which can be absent.

    Returns:
        ``True`` only for an HTTP 404 response with a not-found error code.
    """

    if not isinstance(response, dict):
        return False
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return status == 404 and response.get("Error", {}).get("Code") in _ABSENT_CODES


@dataclass(frozen=True)
class ArchivePairSeries:
    """Name one prefix of archive and receipt pairs and how its retention deletes them.

    Attributes:
        bucket: S3 bucket that holds the series.
        prefix: Key prefix that holds this series.
        archive_name: Full-match pattern for an archive name under the prefix.
        label: Short series name for errors, such as ``"audit"`` or ``"backend"``.
        delete_redirect_error: Error that the series' Central retry hook raises when a
            delete returns a redirect to the same URL.
    """

    bucket: str
    prefix: str
    archive_name: re.Pattern[str]
    label: str
    delete_redirect_error: type[Exception]

    def retention_plan(
        self,
        versions: Iterable[dict[str, Any]],
        current: str,
        keep: int,
    ) -> list[dict[str, str]]:
        """Select each version of the complete pairs that fall outside the newest ``keep``.

        Args:
            versions: ``Versions`` rows from ``ListObjectVersions`` for the prefix.
            current: Archive name of the pair that this run published and verified.
            keep: Number of complete pairs to keep, including the current pair.

        Returns:
            ``Key`` and ``VersionId`` pairs to delete, oldest archive name first.

        Raises:
            ValueError: If ``keep`` or ``current`` is invalid, or the current pair is not
                complete.
        """

        if keep < 1 or not self.archive_name.fullmatch(current):
            raise ValueError(f"Invalid {self.label} retention request")
        groups: dict[str, list[dict[str, str]]] = {}
        latest: dict[str, set[str]] = {}
        for version in versions:
            key, identity = version["Key"], version.get("VersionId")
            if not key.startswith(self.prefix) or not identity or identity in _UNVERSIONED:
                continue
            name = key.removeprefix(self.prefix)
            archive = name.removesuffix(RECEIPT_SUFFIX)
            if not self.archive_name.fullmatch(archive):
                continue
            groups.setdefault(archive, []).append({"Key": key, "VersionId": identity})
            if version.get("IsLatest"):
                latest.setdefault(archive, set()).add(name.removeprefix(archive))
        complete = {
            archive for archive, suffixes in latest.items() if suffixes == {"", RECEIPT_SUFFIX}
        }
        if current not in complete:
            raise ValueError(f"Current verified {self.label} backup pair is missing")
        kept = {current, *sorted(complete - {current}, reverse=True)[: keep - 1]}
        return [item for archive in sorted(complete - kept) for item in groups[archive]]

    def prune(self, client: Any, current: str, *, keep: int, region: str) -> int:
        """Delete the versions that the retention plan selects in one region.

        Args:
            client: S3 client for the region.
            current: Archive name of the pair that this run published and verified.
            keep: Number of complete pairs to keep, including the current pair.
            region: ``"west"``, ``"central"``, or ``"east"``.

        Returns:
            Number of deleted object versions.

        Raises:
            ValueError: If ``region`` is not a known region.
        """

        if region not in _REGIONS:
            raise ValueError(f"Invalid {self.label} retention region")
        versions = [
            version
            for page in client.get_paginator("list_object_versions").paginate(
                Bucket=self.bucket, Prefix=self.prefix
            )
            for version in page.get("Versions", [])
        ]
        removals = self.retention_plan(versions, current, keep)
        for version in removals:
            if region == "central":
                self.delete_central_version(client, version)
            else:
                client.delete_object(Bucket=self.bucket, **version)
        return len(removals)

    def delete_central_version(self, client: Any, version: dict[str, str]) -> None:
        """Delete one selected Central version and confirm that the exact version is gone.

        A delete that returns a redirect to the same URL may or may not have run. The exact
        version is read back after each delete. The delete repeats only while that version is
        still present, at most ``CENTRAL_DELETE_ATTEMPTS`` times.

        Args:
            client: Central S3 client whose retry hook raises ``delete_redirect_error``.
            version: ``Key`` and ``VersionId`` from the retention plan.

        Raises:
            ValueError: If the version is not a versioned key of this series, or the readback
                shows another version or a present version after a plain delete.
            Exception: The last ``delete_redirect_error`` when every attempt leaves the
                version.
        """

        key, identity = version.get("Key"), version.get("VersionId")
        if (
            set(version) != {"Key", "VersionId"}
            or not isinstance(key, str)
            or not key.startswith(self.prefix)
            or not self.archive_name.fullmatch(
                key.removeprefix(self.prefix).removesuffix(RECEIPT_SUFFIX)
            )
            or not isinstance(identity, str)
            or identity in _UNVERSIONED
        ):
            raise ValueError(f"Invalid {self.label} retention version")
        name = self.label.capitalize()
        for attempt in range(CENTRAL_DELETE_ATTEMPTS):
            redirect = None
            try:
                client.delete_object(Bucket=self.bucket, **version)
            except self.delete_redirect_error as error:
                redirect = error
            try:
                head = client.head_object(Bucket=self.bucket, **version)
            except Exception as error:
                # A transport error such as a read timeout carries ``response=None``.
                if _is_absent(getattr(error, "response", None)):
                    return
                raise
            if head.get("VersionId") != identity:
                raise ValueError(f"{name} retention readback returned another version")
            if redirect is None:
                raise ValueError(
                    f"{name} retention deletion left the selected version present"
                )
            if attempt == CENTRAL_DELETE_ATTEMPTS - 1:
                raise redirect
            time.sleep(0.25 * (attempt + 1))


__all__ = ["RECEIPT_SUFFIX", "ArchivePairSeries"]
