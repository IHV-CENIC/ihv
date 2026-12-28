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

Some sources also have an alternate map, ``<map ID>-alternate``, such as the map of
E 2025-12-13 ``_001`` in the folder that ends in " E". Maps with the same sources share one
run, our decision of December 23. So the rerun replaces the map and its alternate, and the
promotion supersedes both. Any other second map of the source stops the rerun.

A map of several sets, such as the Cd 2025-12-17 map of four flights, reruns as one
processing group (:func:`current_group_rerun_source`). Each member set is read in the sorted
folder that holds it now. No report has a set record of the group, so the entry keeps one in
``group_set_record``, and the batch tick plans the group from it. The group writes below the
published folder of the map. Each other map of the same sets, such as the two Big 2 maps of
2026-05-27, is an alternate map that the rerun also replaces.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from common.s3.uri import parse_s3_uri
from common.values.text_values import stripped_text as _stripped_text
from ingestion.catalog.source_folders import current_folder_uris, source_folder_uris
from ingestion.odm.direct.batch_approval import approval_entry_for_prefix, ready_set_record
from ingestion.odm.direct.processor_stages import default_workspace_mode
from ingestion.odm.sorted.contracts import SUPPORTED_ASSET_CLASSES

_BUCKET = "ihv-cenic"
_SORTED_ROOT = "IHV/SORTED/"
_PUBLISHED_ROOT = "IHV/PUBLISHED/"
_GROUP_CLASS = "drone_multispectral"
_FOUR_BAND = "m3m_four_band"
# Each direct or sorted ODM map has this ID prefix, in the old and the current naming.
_ODM_MAP_PREFIX = "derived-odm-"
# An alternate map of the same source has the ID of the primary map with this suffix.
_ALTERNATE_SUFFIX = "-alternate"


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
        published_map: ``dataset_id``, ``storage_uri``, and ``public_asset_uri`` of the map,
            and ``alternate_maps``, the IDs of its alternate maps that the rerun also replaces.
        source_record: Dataset ID of the catalog source record of the set. For a processing
            group, the source set ID that its map names.
    """

    fields: dict[str, Any]
    published_map: dict[str, Any]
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
            or the catalog has no single published ODM map of the set whose COG answers, apart
            from its alternate.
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


def _published_map(catalog: RerunCatalog, source_ids: set[str]) -> dict[str, Any]:
    """Return the one ODM map of the source alone that is not a rerun, with its alternates."""

    maps = sorted(
        dataset_id
        for dataset_id, data in catalog.records.items()
        if _is_first_odm_map(dataset_id, data)
        and any(data.get("derived_from") == [source] for source in source_ids)
    )
    primaries = [
        dataset_id for dataset_id in maps if not dataset_id.endswith(_ALTERNATE_SUFFIX)
    ]
    alternates = [dataset_id for dataset_id in maps if dataset_id not in primaries]
    if len(primaries) != 1 or any(
        dataset_id != primaries[0] + _ALTERNATE_SUFFIX for dataset_id in alternates
    ):
        names = ", ".join(sorted(source_ids))
        raise ValueError(
            f"the set needs one published ODM map of {names}, and at most its alternate; "
            f"found {', '.join(maps) or 'none'}"
        )
    return _map_fields(catalog, primaries[0], alternates)


def _map_fields(catalog: RerunCatalog, map_id: str, alternates: list[str]) -> dict[str, Any]:
    """Return the ``published_map`` fields of an entry: the map and the alternates it replaces.

    Raises:
        ValueError: If the map has no public COG URL.
    """

    data = catalog.records[map_id]
    public = _stripped_text(data.get("public_asset_uri"))
    if not public:
        raise ValueError(f"the published map has no public COG URL: {map_id}")
    return {
        "dataset_id": map_id,
        "public_asset_uri": public,
        "storage_uri": _stripped_text(data.get("storage_uri")),
        "alternate_maps": alternates,
    }


def _is_first_odm_map(dataset_id: str, data: Mapping[str, Any]) -> bool:
    """Return whether a record is an ODM map that no rerun made."""

    return (
        dataset_id.startswith(_ODM_MAP_PREFIX)
        and data.get("asset_class") == "derived_raster"
        and not dict(data.get("processing_metadata") or {}).get("odm_run")
    )


def current_group_rerun_source(
    map_id: str,
    *,
    metadata_report: Mapping[str, Any],
    catalog: RerunCatalog,
    public_asset_probe: Callable[[str], bool],
) -> RerunSource:
    """Return the processing group of a map of several sets, and the maps that it replaces.

    Args:
        map_id: Dataset ID of the published map of several multispectral sets.
        metadata_report: Current sorted-media metadata report.
        catalog: Catalog records of this request batch.
        public_asset_probe: Returns whether a public COG URL answers.

    Returns:
        The entry fields of the group with its ``group_set_record``, the map with the other
        maps of the same sets as its alternates, and the source set ID of the map.

    Raises:
        ValueError: If the catalog has no ODM map of that ID that is not a rerun, the map
            derives from one set or names no source set or published folder, a member is not
            one ready four-band M3M set in a sorted folder, the members have different capture
            dates, or the published COG does not answer.
    """

    data = catalog.records.get(map_id)
    if data is None or not _is_first_odm_map(map_id, data):
        raise ValueError(
            f"the catalog has no ODM map of that ID that is not a rerun: {map_id}"
        )
    members = [str(item) for item in data.get("derived_from") or []]
    group_id = _stripped_text(data.get("source_set_id"))
    published = _stripped_text(data.get("ihv_storage_prefix")).strip("/")
    if len(set(members)) < 2 or not group_id or not published.startswith(_PUBLISHED_ROOT):
        raise ValueError(
            f"a group rerun needs a map of several sets in a published folder: {map_id}"
        )
    folders = [
        _current_folder(_source_record(catalog, member, None), member) for member in members
    ]
    entries = [approval_entry_for_prefix(metadata_report, folder) for folder in folders]
    dates = {str(entry["path_metadata"].get("capture_date")) for entry in entries}
    if len(dates) != 1 or any(
        entry["asset_class"] != _GROUP_CLASS
        or entry.get("source_image_selection") != _FOUR_BAND
        for entry in entries
    ):
        raise ValueError(
            f"a group rerun needs four-band multispectral sets of one capture date: {map_id}"
        )
    record = _group_set_record(
        published.removeprefix(_PUBLISHED_ROOT),
        data,
        [
            (member, folder, ready_set_record(metadata_report, folder))
            for member, folder in zip(members, folders, strict=True)
        ],
        date=dates.pop(),
    )
    fields = {
        "asset_class": _GROUP_CLASS,
        "dataset_id": group_id,
        "file_count": record["file_count"],
        "modality": record["modality"],
        "path_metadata": copy.deepcopy(record["path_metadata"]),
        "processing_file_count": sum(int(entry["processing_file_count"]) for entry in entries),
        "relative_set_path": record["relative_set_path"],
        "set_prefix": record["set_prefix"],
        "source_image_scope": "root_native_only",
        "source_image_selection": _FOUR_BAND,
        "source_inputs": copy.deepcopy(record["source_inputs"]),
        "total_size": record["total_size"],
        "workspace_mode": default_workspace_mode(_GROUP_CLASS),
        "group_set_record": record,
    }
    alternates = sorted(
        dataset_id
        for dataset_id, other in catalog.records.items()
        if dataset_id != map_id
        and _is_first_odm_map(dataset_id, other)
        and sorted(other.get("derived_from") or []) == sorted(members)
    )
    published_map = _map_fields(catalog, map_id, alternates)
    if not public_asset_probe(published_map["public_asset_uri"]):
        raise ValueError(
            f"the published COG does not answer: {published_map['public_asset_uri']}"
        )
    return RerunSource(fields, published_map, group_id)


def _group_set_record(
    relative: str,
    map_data: Mapping[str, Any],
    members: list[tuple[str, str, Mapping[str, Any]]],
    *,
    date: str,
) -> dict[str, Any]:
    """Return a ready set record of the group, from its map and the set records of its members.

    The group takes the block or route of its map, the capture times and the box of its
    members, and the coverage evidence that the map keeps.

    Args:
        relative: Path of the published map folder below ``IHV/PUBLISHED/``.
        map_data: Catalog record of the map.
        members: Dataset ID, current sorted folder, and set record of each member.
        date: Capture date of the members.
    """

    path = {"capture_date": date, "set_name": relative.rsplit("/", 1)[-1], "source": "m3m"}
    for name in ("block_id", "route_boundary_id"):
        if _stripped_text(map_data.get(name)):
            path[name] = _stripped_text(map_data.get(name))
    found = [dict(record.get("extracted_metadata") or {}) for _, _, record in members]
    extracted: dict[str, Any] = {}
    starts = [str(item["capture_start"]) for item in found if item.get("capture_start")]
    ends = [str(item["capture_end"]) for item in found if item.get("capture_end")]
    found_boxes = [dict(item.get("capture_geometry") or {}).get("bbox") for item in found]
    boxes = [box for box in found_boxes if isinstance(box, list) and len(box) == 4]
    if starts:
        extracted["capture_start"] = min(starts)
    if ends:
        extracted["capture_end"] = max(ends)
    if len(boxes) == len(found):
        extracted["capture_geometry"] = {
            "bbox": [min(box[i] for box in boxes) for i in (0, 1)]
            + [max(box[i] for box in boxes) for i in (2, 3)]
        }
    coverage = dict(map_data.get("source_metadata") or {}).get("coverage_evidence")
    if coverage:
        extracted["coverage_evidence"] = copy.deepcopy(coverage)
    return {
        "asset_class": _GROUP_CLASS,
        "extracted_metadata": extracted,
        "file_count": sum(int(record.get("file_count") or 0) for _, _, record in members),
        "modality": _stripped_text(members[0][2].get("modality")),
        "path_metadata": path,
        "relative_set_path": relative,
        "set_prefix": _SORTED_ROOT + relative,
        "source_inputs": [
            {
                "capture_date": date,
                "dataset_id": member,
                "set_prefix": folder,
                "source": folder.rsplit("/", 1)[-1],
            }
            for member, folder, _ in members
        ],
        "status": "ready",
        "total_size": sum(int(record.get("total_size") or 0) for _, _, record in members),
    }


__all__ = [
    "RerunCatalog",
    "RerunSource",
    "current_group_rerun_source",
    "current_rerun_source",
]
