"""Bind reviewed whole image families to exact direct-ODM inputs.

Selections retain all five native images as evidence. Only the four spectral
images enter processing. Approval binds the canonical selection digest to loaded
native-header evidence. Native preflight then checks full bytes and parsed UUIDs.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import base64
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import PurePosixPath
import re
import zlib
from typing import Any

from common.io.json_helpers import canonical_json_bytes
from ingestion.odm.direct.source_reads import parallel_map_script

SOURCE_SELECTION_REPORT = "odm-selected-source-review.json"
_BANDS = frozenset({"RGB", "Green", "Red", "RedEdge", "NIR"})
# The names of the four single-band TIFFs of an M3M capture, which a four-band download takes.
M3M_SPECTRAL_SOURCE_PATTERNS = (
    "*_MS_*.tif",
    "*_MS_*.TIF",
    "*_MS_*.tiff",
    "*_MS_*.TIFF",
)


@dataclass(frozen=True)
class SelectedSourceInventory:
    """Carry a canonical review digest and the exact spectral object inventory."""

    digest: str
    images: tuple[dict[str, Any], ...]


def _valid_etag_layout(obj: Mapping[str, Any]) -> bool:
    """Require a simple content digest or a reconstructible multipart digest."""
    etag = str(obj.get("etag") or "")
    if re.fullmatch(r'"[0-9a-f]{32}"', etag):
        return "etag_part_size" not in obj
    match = re.fullmatch(r'"[0-9a-f]{32}-([1-9][0-9]{0,4})"', etag)
    size, total = obj.get("etag_part_size"), obj.get("size")
    return bool(
        match
        and type(size) is int
        and type(total) is int
        and 0 < size <= 5 * 1024**3
        and total > 0
        and int(match[1]) <= 2
        and (total + size - 1) // size == int(match[1])
        and (int(match[1]) == 1 or size >= 5 * 1024**2)
    )


def m3m_four_band_fields(
    set_record: Mapping[str, Any], files: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return the four-band download fields of one M3M multispectral set folder.

    Each capture of the M3M multispectral camera has four single-band TIFFs and one RGB JPG,
    and the ODM metadata step holds a multispectral set with an RGB photo. So the download
    takes the four bands only, and each RGB JPG stays at the source. The count of band TIFFs
    comes from the file rows of the sorted-media metadata report, the rows that give the set
    its ``file_count``. The download checks that count, and the metadata step then checks each
    family from the image headers.

    Args:
        set_record: Set record of the report.
        files: The report's file rows whose ``relative_parent`` is the set.

    Returns:
        ``source_image_selection``, ``source_image_scope``, and ``processing_file_count``.
        Nothing for another class, a joint set, a set with its own selection, or a set with
        no band TIFF.

    Raises:
        ValueError: If the rows do not list each file of the set.
    """

    if (
        set_record.get("asset_class") != "drone_multispectral"
        or set_record.get("source_inputs")
        or "source_image_selection" in set_record
    ):
        return {}
    names = [
        PurePosixPath(str(row.get("key") or row.get("relative_path") or "")).name
        for row in files
    ]
    if len(names) != set_record.get("file_count"):
        raise ValueError(
            f"the report lists {len(names)} of the {set_record.get('file_count')} files of "
            f"{set_record.get('relative_set_path')}"
        )
    bands = sum(
        any(fnmatchcase(name, pattern) for pattern in M3M_SPECTRAL_SOURCE_PATTERNS)
        for name in names
    )
    if not bands:
        return {}
    return {
        "source_image_selection": "m3m_four_band",
        "source_image_scope": "root_native_only",
        "processing_file_count": bands,
    }


def selected_source_inventory(entry: Mapping[str, Any]) -> SelectedSourceInventory | None:
    """Validate complete families, source bindings and counts for a reviewed selection.

    Legacy entries without ``source_family_selection`` retain their existing path.
    A supplied selection must bind every native image to one declared source and
    one complete five-image capture UUID. Invalid selections raise ``ValueError``.
    """
    if "source_family_selection" not in entry:
        return None
    selection = entry["source_family_selection"]
    if not isinstance(selection, Mapping) or selection.get("schema_version") != 1:
        raise ValueError("A version 1 source-family selection is required")
    if (
        entry.get("asset_class") != "drone_multispectral"
        or entry.get("source_image_scope") != "root_native_only"
        or entry.get("source_image_selection") != "m3m_four_band"
        or entry.get("excluded_native_image_names")
    ):
        raise ValueError(
            "Exact family selections require four-band root inputs without exclusions"
        )
    day = dict(entry.get("path_metadata") or {}).get("capture_date")
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise ValueError("The selection requires one capture date")
    if selection.get("capture_date") != day:
        raise ValueError("The selection date differs from the processing date")
    inputs = entry.get("source_inputs")
    members = selection.get("members")
    objects = selection.get("source_objects")
    families = selection.get("families")
    if (
        not isinstance(inputs, list)
        or not inputs
        or not isinstance(members, list)
        or not members
        or not isinstance(objects, list)
        or not objects
        or not isinstance(families, list)
        or not families
    ):
        raise ValueError("The selection requires sources, objects and families")
    sources: dict[str, Mapping[str, Any]] = {}
    for member in inputs:
        if not isinstance(member, Mapping):
            raise ValueError("A selected source must be an object")
        name = member.get("source")
        prefix = str(member.get("set_prefix") or "").rstrip("/") + "/"
        if (
            not isinstance(name, str)
            or name in sources
            or not name.startswith("DJI_" + day.replace("-", ""))
            or member.get("capture_date") != day
            or not re.fullmatch(
                r"[0-9a-f]{64}", str(member.get("source_manifest_sha256") or "")
            )
            or ".." in prefix.split("/")
            or not (
                prefix == f"IHV_UPLOAD/_unsorted/M3M/{name}/"
                or prefix.startswith("IHV/SORTED/")
                and prefix.endswith(f"/{day}/m3m/{name}/")
            )
        ):
            raise ValueError(
                "Selected sources must have unique same-day M3M inventory bindings"
            )
        sources[name] = member
    if len(members) != len(sources):
        raise ValueError("The selected member inventories differ from the source inputs")
    seen_members = set()
    for member in members:
        if not isinstance(member, Mapping) or member.get("source_id") not in sources:
            raise ValueError("A selected member has no declared source")
        name = member["source_id"]
        source = sources[name]
        if (
            name in seen_members
            or str(member.get("source_prefix") or "").rstrip("/")
            != str(source["set_prefix"]).rstrip("/")
            or member.get("source_inventory_sha256") != source["source_manifest_sha256"]
        ):
            raise ValueError("The selected source inventory binding differs from its review")
        seen_members.add(name)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    names: set[str] = set()
    keys: set[str] = set()
    uuid_sources: dict[str, str] = {}
    for obj in objects:
        if not isinstance(obj, dict) or obj.get("source_id") not in sources:
            raise ValueError("A selected image has no declared source")
        source = sources[obj["source_id"]]
        key, uid = obj.get("key"), obj.get("capture_uuid")
        name = PurePosixPath(str(key)).name
        if (
            not isinstance(key, str)
            or key != str(source["set_prefix"]).rstrip("/") + "/" + name
            or not re.fullmatch(
                r"DJI_" + day.replace("-", "") + r"[0-9A-Za-z_.-]+\.(?:JPG|TIF)", name
            )
            or key in keys
            or name in names
            or obj.get("band") not in _BANDS
            or not isinstance(uid, str)
            or not re.fullmatch(r"[0-9a-f]{32}", uid)
            or type(obj.get("size")) is not int
            or obj["size"] <= 0
            or not _valid_etag_layout(obj)
            or not re.fullmatch(r"[0-9a-f]{64}", str(obj.get("header_sha256") or ""))
            or uid in uuid_sources
            and uuid_sources[uid] != obj["source_id"]
        ):
            raise ValueError(
                "Selected image identity, key, content or header binding is invalid"
            )
        keys.add(key)
        names.add(name)
        uuid_sources[uid] = obj["source_id"]
        grouped[obj["source_id"], uid].append(obj)
    expected = {}
    for identity, rows in grouped.items():
        if Counter(row["band"] for row in rows) != Counter(_BANDS):
            raise ValueError(
                "A selected family must contain each of the five native bands once"
            )
        expected[identity] = {row["key"] for row in rows}
    declared = {}
    for family in families:
        if not isinstance(family, Mapping):
            raise ValueError("A selected family must be an object")
        source_id, uid = family.get("source_id"), family.get("capture_uuid")
        if not isinstance(source_id, str) or not isinstance(uid, str):
            raise ValueError("A selected family requires string source and capture identities")
        identity = (source_id, uid)
        image_keys = family.get("image_keys")
        if identity in declared or not isinstance(image_keys, list) or len(image_keys) != 5:
            raise ValueError("Selected family identities and image keys must be unique")
        declared[identity] = set(image_keys)
    counts = Counter(row["source_id"] for row in objects)
    if declared != expected or any(
        type(source.get("selected_native_images")) is not int
        or source["selected_native_images"] <= 0
        or source["selected_native_images"] != counts[name]
        or type(source.get("source_native_image_count")) is not int
        or source["source_native_image_count"] < counts[name]
        or source["source_native_image_count"] % 5 != 0
        for name, source in sources.items()
    ):
        raise ValueError("The selected families differ from their declared inventory")
    count = len(grouped)
    for container, field, expected_count in (
        (selection, "family_count", count),
        (selection, "native_image_count", count * 5),
        (selection, "spectral_image_count", count * 4),
        (entry, "file_count", count * 5),
        (entry, "processing_file_count", count * 4),
    ):
        if type(container.get(field)) is not int or container[field] != expected_count:
            raise ValueError("The selected image counts differ from the complete families")
    raw = canonical_json_bytes(selection)
    return SelectedSourceInventory(
        hashlib.sha256(raw).hexdigest(),
        tuple(
            sorted(
                (row for row in objects if row["band"] != "RGB"), key=lambda row: row["key"]
            )
        ),
    )


def selection_preflight_script(entry: Mapping[str, Any], workdir: str) -> str:
    """Check full selected bytes and native cache identities, then retain the review."""
    selected = selected_source_inventory(entry)
    if selected is None:
        return ""
    expected = [
        {
            "name": PurePosixPath(row["key"]).name,
            **{field: row[field] for field in ("size", "etag", "capture_uuid", "band")},
            **({"etag_part_size": row["etag_part_size"]} if "etag_part_size" in row else {}),
        }
        for row in selected.images
    ]
    encoded = base64.b64encode(zlib.compress(json.dumps(expected).encode())).decode()
    return (
        "python3 - <<'PY_SOURCE_SELECTION'\n"
        "import base64, hashlib, json, zlib\nfrom pathlib import Path\n"
        f"root = Path({workdir!r})\n"
        f"expected = json.loads(zlib.decompress(base64.b64decode({encoded!r})))\n"
        "photos = json.loads((root / 'images.json').read_text())\n"
        "by_name = {p['filename']: p for p in photos}\n"
        "wanted = {p['name'] for p in expected}\n"
        "actual = {p.relative_to(root / 'images').as_posix()\n"
        "          for p in (root / 'images').rglob('*') if p.is_file()}\n"
        "if actual != wanted or len(by_name) != len(photos) or set(by_name) != wanted:\n"
        "    raise SystemExit('Selected native image inventory differs')\n"
        "for item in expected:\n"
        "    path = root / 'images' / item['name']\n"
        "    photo = by_name[item['name']]\n"
        "    if (path.stat().st_size != item['size']\n"
        "        or photo.get('capture_uuid') != item['capture_uuid']\n"
        "        or photo.get('band_name') != item['band']):\n"
        "        raise SystemExit('Selected native family identity differs')\n"
        "def _check_source_etag(item):\n"
        "    digest = hashlib.md5()\n"
        "    multipart = item.get('etag_part_size')\n"
        "    parts = []\n"
        "    with (root / 'images' / item['name']).open('rb') as stream:\n"
        "        for chunk in iter(lambda: stream.read(multipart or 8 * 1024 * 1024), b''):\n"
        "            if multipart: parts.append(hashlib.md5(chunk).digest())\n"
        "            else: digest.update(chunk)\n"
        "    actual = (hashlib.md5(b''.join(parts)).hexdigest() + '-' + str(len(parts))\n"
        "              if multipart else digest.hexdigest())\n"
        "    if actual != item['etag'].strip(chr(34)):\n"
        "        raise SystemExit('Selected source content differs from its reviewed ETag')\n"
        + parallel_map_script()
        + "_parallel_map(_check_source_etag, expected,\n"
        "              'Selected source files checked against their ETags')\n"
        f"review = {{'selection_sha256': {selected.digest!r},\n"
        "          'images_verified': len(expected), 'source_objects': expected}\n"
        f"output = root / {SOURCE_SELECTION_REPORT!r}\n"
        "output.write_text(json.dumps(review, separators=(',', ':')))\n"
        "PY_SOURCE_SELECTION\n"
    )


def verify_selection_report_script(entry: Mapping[str, Any], workdir: str) -> str:
    """Bind a processor to its independently completed selection preflight."""
    selected = selected_source_inventory(entry)
    if selected is None:
        return ""
    return (
        "python3 - <<'PY_SELECTION_REPORT'\nimport json\nfrom pathlib import Path\n"
        f"report = json.loads(Path({workdir + '/' + SOURCE_SELECTION_REPORT!r}).read_text())\n"
        f"expected = {selected.digest!r}\n"
        "if (report.get('selection_sha256') != expected\n"
        f"    or report.get('images_verified') != {len(selected.images)}):\n"
        "    raise SystemExit('Native source selection changed after preflight')\n"
        "PY_SELECTION_REPORT\n"
    )


def native_selection_command(script: str) -> tuple[list[str], list[str]]:
    """Keep native ODM scripts within Linux's per-argument execution limit.

    Long scripts use bounded payload arguments and a private temporary script.
    The caller must use the pinned native ODM image, which provides Python 3 and Bash.
    """
    raw = script.encode()
    if len(raw) < 120000:
        return ["/bin/bash", "-c"], [script]
    payload = base64.b64encode(zlib.compress(raw)).decode()
    if len(payload) > 1024 * 1024:
        raise ValueError("The native selection script exceeds the payload bound")
    bootstrap = (
        "import base64,os,sys,tempfile,zlib;"
        "raw=zlib.decompress(base64.b64decode(''.join(sys.argv[1:]),validate=True));"
        "f=tempfile.NamedTemporaryFile(prefix='odm-selection-',delete=False);"
        "f.write(raw);f.close();os.execv('/bin/bash',['/bin/bash',f.name])"
    )
    return ["python3", "-c", bootstrap], [
        payload[start : start + 60000] for start in range(0, len(payload), 60000)
    ]
