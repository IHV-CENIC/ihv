"""Regression tests for the shared archive and receipt pair retention owner."""

from __future__ import annotations

import re
from typing import Any

import pytest

from storage.recovery.protection.archive_pair_retention import ArchivePairSeries


class _Redirect(RuntimeError):
    """Stand in for a series' Central delete-redirect error."""


SERIES = ArchivePairSeries(
    bucket="bucket",
    prefix="backups/",
    archive_name=re.compile(r"archive-\d\.age\Z"),
    label="test",
    delete_redirect_error=_Redirect,
)


def _pair(number: int) -> list[dict[str, Any]]:
    """Return the latest archive and receipt versions of one complete pair."""

    return [
        {
            "Key": f"backups/archive-{number}.age{suffix}",
            "VersionId": f"v{number}{suffix}",
            "IsLatest": True,
        }
        for suffix in ("", ".receipt.json")
    ]


@pytest.mark.parametrize("identity", ["", "null", None])
def test_plan_never_selects_an_unversioned_object(identity: str | None) -> None:
    """Spare objects without a real version ID, which an explicit delete cannot target."""

    unversioned = [{**row, "VersionId": identity} for row in _pair(1)]
    versions = _pair(3) + _pair(2) + unversioned

    assert SERIES.retention_plan(versions, "archive-3.age", keep=1) == [
        {"Key": "backups/archive-2.age", "VersionId": "v2"},
        {"Key": "backups/archive-2.age.receipt.json", "VersionId": "v2.receipt.json"},
    ]


def test_prune_deletes_directly_outside_central_and_counts_the_versions() -> None:
    """Delete each selected version once by explicit ID and report how many were removed."""

    deleted: list[dict[str, Any]] = []

    class Client:
        def get_paginator(self, name: str) -> Any:
            assert name == "list_object_versions"
            return self

        def paginate(self, **kwargs: Any) -> list[dict[str, Any]]:
            assert kwargs == {"Bucket": "bucket", "Prefix": "backups/"}
            return [{"Versions": _pair(2)}, {"Versions": _pair(1)}, {}]

        def delete_object(self, **kwargs: Any) -> None:
            deleted.append(kwargs)

    assert SERIES.prune(Client(), "archive-2.age", keep=1, region="east") == 2
    assert deleted == [
        {"Bucket": "bucket", "Key": "backups/archive-1.age", "VersionId": "v1"},
        {
            "Bucket": "bucket",
            "Key": "backups/archive-1.age.receipt.json",
            "VersionId": "v1.receipt.json",
        },
    ]


def test_prune_in_central_reads_each_deleted_version_back() -> None:
    """Confirm exact-version absence for each Central delete before it counts as done."""

    calls: list[tuple[str, str]] = []

    class Missing(Exception):
        response = {
            "ResponseMetadata": {"HTTPStatusCode": 404},
            "Error": {"Code": "NoSuchVersion"},
        }

    class Client:
        def get_paginator(self, _name: str) -> Any:
            return self

        def paginate(self, **_kwargs: Any) -> list[dict[str, Any]]:
            return [{"Versions": _pair(2) + _pair(1)}]

        def delete_object(self, **kwargs: Any) -> None:
            calls.append(("DELETE", kwargs["VersionId"]))

        def head_object(self, **kwargs: Any) -> None:
            calls.append(("HEAD", kwargs["VersionId"]))
            raise Missing

    assert SERIES.prune(Client(), "archive-2.age", keep=1, region="central") == 2
    assert calls == [
        ("DELETE", "v1"),
        ("HEAD", "v1"),
        ("DELETE", "v1.receipt.json"),
        ("HEAD", "v1.receipt.json"),
    ]


def test_central_readback_transport_error_keeps_its_own_type() -> None:
    """Re-raise a readback error without a response instead of masking it."""

    class ReadTimeout(Exception):
        response = None

    class Client:
        def delete_object(self, **_kwargs: Any) -> None:
            return None

        def head_object(self, **_kwargs: Any) -> None:
            raise ReadTimeout

    with pytest.raises(ReadTimeout):
        SERIES.delete_central_version(
            Client(), {"Key": "backups/archive-1.age", "VersionId": "v1"}
        )
