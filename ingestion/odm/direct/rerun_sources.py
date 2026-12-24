"""Find the current sorted set and the published map that a rerun replaces.

A rerun of a published direct-ODM set starts from the set as it is now, not from the fields of
an old manifest entry. The path update moved sets out of the legacy
``IHV_UPLOAD/_sorted_data`` tree into ``IHV/SORTED``, and it left strays and home shots out of
some folders. So an old entry can name a folder that no longer holds the set, with old counts.

The catalog source record keeps the identity of the capture across a move. Its
``storage_uri`` names the folder that holds the set now, and ``relocation.original_folders``
names where it was. The sorted-media metadata report then gives the fields of that folder, as a
new approval builds them. The published map is the one ODM record of the catalog that is
derived from that source alone. A promotion later supersedes that record, so a map with an
older ID or layout, such as ``derived-odm-202605291431-007`` of Ca+Cb+Cc, keeps its ID.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from common.s3.uri import parse_s3_uri
from common.values.text_values import stripped_text as _stripped_text
from ingestion.catalog.source_folders import current_folder_uris, source_folder_uris
from ingestion.odm.direct.batch_approval import approval_entry_for_prefix
from ingestion.odm.sorted.contracts import SUPPORTED_ASSET_CLASSES

_BUCKET = "ihv-cenic"
_SORTED_ROOT = "IHV/SORTED/"
# Each direct or sorted ODM map has this ID prefix, in the old and the current naming.
_ODM_MAP_PREFIX = "derived-odm-"


@dataclass(frozen=True)
class RerunCatalog:
    """The catalog records that rerun requests check, read once for all of them.

    Attributes:
        records: The data of each catalog record, by dataset ID.
    """

    records: Mapping[str, Mapping[str, Any]]

    @classmethod
    def from_store(cls, store: Any) -> RerunCatalog:
        """Read each record of a catalog backend.

        Args:
            store: Catalog backend, live or local.

        Returns:
            The records, by dataset ID.
        """

        return cls.from_records(record.data for record in store.dataset_queries.list())

    @classmethod
    def from_records(cls, records: Iterable[Mapping[str, Any]]) -> RerunCatalog:
        """Index record data by dataset ID."""

        return cls({str(data["dataset_id"]): dict(data) for data in records})


@dataclass(frozen=True)
class RerunSource:
    """Where a rerun reads its set, and the published map that it replaces.

    Attributes:
        fields: Entry fields of the set in its current folder, as a new approval has them.
        published_map: ``dataset_id``, ``storage_uri``, and ``public_asset_uri`` of the map.
        source_record: Dataset ID of the catalog source record of the set.
    """

    fields: dict[str, Any]
    published_map: dict[str, str]
    source_record: str


def current_rerun_source(
    dataset_id: str,
    entry: Mapping[str, Any] | None,
    *,
    metadata_report: Mapping[str, Any],
    catalog: RerunCatalog,
    public_asset_probe: Callable[[str], bool],
) -> RerunSource:
    """Return the current set fields and the published map of one source dataset.

    Args:
        dataset_id: Source dataset ID that the rerun request names.
        entry: The manifest entry of that ID, or None when the set has none.
        metadata_report: Current sorted-media metadata report.
        catalog: Catalog records of this request batch.
        public_asset_probe: Returns whether a public COG URL answers.

    Returns:
        The fields, the published map, and the catalog source record.

    Raises:
        ValueError: If the catalog has no source record of the set, the set now spans more
            than one folder or is not in a sorted folder, the report has no ready set there,
            or the catalog has no single published ODM map of the set whose COG answers.
    """

    source = _source_record(catalog, dataset_id, entry)
    folder = _current_folder(source, dataset_id)
    fields = approval_entry_for_prefix(metadata_report, folder)
    published = _published_map(catalog, {dataset_id, str(source["dataset_id"])})
    if not public_asset_probe(published["public_asset_uri"]):
        raise ValueError(f"the published COG does not answer: {published['public_asset_uri']}")
    return RerunSource(fields, published, str(source["dataset_id"]))


def _source_record(
    catalog: RerunCatalog, dataset_id: str, entry: Mapping[str, Any] | None
) -> Mapping[str, Any]:
    """Return the catalog source record of the set: by its ID, else by the entry's folder."""

    record = catalog.records.get(dataset_id)
    if record is not None and record.get("asset_class") in SUPPORTED_ASSET_CLASSES:
        return record
    prefix = _stripped_text((entry or {}).get("set_prefix")).strip("/")
    if prefix:
        folder = f"s3://{_BUCKET}/{prefix}"
        matches = [
            data
            for data in catalog.records.values()
            if data.get("asset_class") in SUPPORTED_ASSET_CLASSES
            and folder in source_folder_uris(data)
        ]
        if len(matches) == 1:
            return matches[0]
    raise ValueError(f"the catalog has no source record of the set: {dataset_id}")


def _current_folder(source: Mapping[str, Any], dataset_id: str) -> str:
    """Return the key of the one sorted folder that holds the set now."""

    folders = current_folder_uris(source)
    if len(folders) != 1:
        raise ValueError(
            f"the set now spans {len(folders)} folders and a rerun reads one: {dataset_id}"
        )
    _, key = parse_s3_uri(folders[0])
    if not key.startswith(_SORTED_ROOT):
        raise ValueError(f"the set is not in a sorted folder now: {key}")
    return key


def _published_map(catalog: RerunCatalog, source_ids: set[str]) -> dict[str, str]:
    """Return the one ODM map that is derived from the source alone, and is not a rerun."""

    maps = sorted(
        (
            data
            for dataset_id, data in catalog.records.items()
            if dataset_id.startswith(_ODM_MAP_PREFIX)
            and data.get("asset_class") == "derived_raster"
            and any(data.get("derived_from") == [source] for source in source_ids)
            and not dict(data.get("processing_metadata") or {}).get("odm_run")
        ),
        key=lambda data: str(data["dataset_id"]),
    )
    names = ", ".join(sorted(source_ids))
    if len(maps) != 1:
        found = ", ".join(str(data["dataset_id"]) for data in maps) or "none"
        raise ValueError(f"the set needs one published ODM map of {names}; found {found}")
    data = maps[0]
    public = _stripped_text(data.get("public_asset_uri"))
    if not public:
        raise ValueError(f"the published map has no public COG URL: {data['dataset_id']}")
    return {
        "dataset_id": str(data["dataset_id"]),
        "public_asset_uri": public,
        "storage_uri": _stripped_text(data.get("storage_uri")),
    }


__all__ = ["RerunCatalog", "RerunSource", "current_rerun_source"]
