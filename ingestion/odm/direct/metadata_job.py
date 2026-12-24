"""Prepare ODM's own image database before reserving processor resources."""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from common.values.text_values import identifier_slug
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_scratch_workspace_volume,
    place_direct_odm_job,
)
from ingestion.odm.direct.batch_process_job import DIRECT_ODM_PROCESS_IMAGE, _odm_options
from ingestion.odm.direct.batch_process_scripts import exifread_patch_script
from ingestion.odm.sorted.rtk_summary import (
    RTK_SUMMARY_NAME,
    SOURCE_MANIFEST_NAME,
    rtk_summary_script,
)
from ingestion.kubernetes.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)
from ingestion.odm.direct.source_reads import parallel_map_script
from ingestion.odm.direct.source_selection import (
    native_selection_command,
    selection_preflight_script,
)

ORIENTATION_PREFLIGHT_VERSION = "full-image-family-orientation-rtk-v3"


def odm_metadata_job_name(dataset_id: str) -> str:
    """Return the versioned identity of the low-resource metadata Job."""

    return bounded_kubernetes_job_name(
        "map-odm-metadata", f"{dataset_id}-{ORIENTATION_PREFLIGHT_VERSION}"
    )


def odm_retry_metadata_job_name(dataset_id: str, retry_token: str) -> str:
    """Return the separate versioned metadata identity for an explicit processor retry."""

    return bounded_kubernetes_job_name(
        "map-odm-metadata",
        f"{dataset_id}-{ORIENTATION_PREFLIGHT_VERSION}-retry-{retry_token}",
    )


def _xmp_prefix_patch_script() -> str:
    """Avoid reading the image body when its complete XMP packet is in the prefix."""
    find_packet = (
        "        xmp_start = img_bytes.find(b'<x:xmpmeta')\n"
        "        xmp_end = img_bytes.find(b'</x:xmpmeta')\n"
    )
    original = "        img_bytes = file.read()\n" + find_packet
    replacement = (
        "        xmp_offset = file.tell()\n"
        "        img_bytes = file.read(65536)\n"
        + find_packet
        + "        if 0 <= xmp_start < xmp_end and xmp_end + 12 <= len(img_bytes):\n"
        "            file.seek(0, 2)\n"
        "        else:\n"
        "            file.seek(xmp_offset)\n"
        "            img_bytes = file.read()\n"
        "            xmp_start = img_bytes.find(b'<x:xmpmeta')\n"
        "            xmp_end = img_bytes.find(b'</x:xmpmeta')\n"
    )
    return (
        "python3 - <<'PY_ODM_XMP'\n"
        "from pathlib import Path\n"
        "path = Path('/code/opendm/photo.py')\n"
        "source = path.read_text(encoding='utf-8')\n"
        f"original = {original!r}\n"
        f"replacement = {replacement!r}\n"
        "if source.count(original) == 1:\n"
        "    path.write_text(source.replace(original, replacement, 1), encoding='utf-8')\n"
        "elif source.count(replacement) != 1:\n"
        "    raise SystemExit('expected ODM XMP reader not found')\n"
        "PY_ODM_XMP\n"
    )


def oblique_allowed(entry: Mapping[str, Any]) -> bool:
    """Return whether a reviewed entry admits photos more than 10 degrees from nadir.

    An entry admits oblique photos unless it sets ``allow_oblique: false``, our decision of
    December 24: the orthophoto review Job checks each published map instead. The
    orientation review still lists each oblique photo, and a photo with unknown pitch still
    holds the set.

    Raises:
        ValueError: If the field is not true or false.
    """
    value = entry.get("allow_oblique", True)
    if type(value) is not bool:
        raise ValueError(f"allow_oblique must be true or false: {value!r}")
    return value


def odm_metadata_script(entry: Mapping[str, Any]) -> str:
    """Produce raw dataset and input-review code before callers wrap or encode it."""
    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{identifier_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    odm_options = _odm_options(str(entry["asset_class"]))
    script = (
        "set -euo pipefail\n"
        + f'test -n "$(find {shlex.quote(workdir + "/images")} -type f -print -quit)"\n'
        + exifread_patch_script()
        + _xmp_prefix_patch_script()
        + f"python3 run.py {odm_options} --end-with dataset --max-concurrency 2 "
        + f"--project-path /workspace {shlex.quote(job_id)}\n"
        + metadata_manifest_script(
            workdir,
            asset_class=str(entry["asset_class"]),
            allow_oblique=oblique_allowed(entry),
        )
        + selection_preflight_script(entry, workdir)
    )
    if entry.get("workspace_mode") == "node_local":
        script += f"rm -rf -- {shlex.quote(workdir + '/images')}\n"
    return script


def build_odm_metadata_job(
    entry: Mapping[str, Any], *, batch_id: str, job_name: str | None = None
) -> dict[str, Any]:
    """Run pinned ODM through dataset on source images already downloaded to CephFS."""

    dataset_id = str(entry["dataset_id"])
    labels = kubernetes_stage_labels(
        "map-direct-odm-batch", batch_id, dataset_id, "odm-metadata"
    )
    command, args = native_selection_command(odm_metadata_script(entry))
    job = build_kubernetes_job_manifest(
        name=job_name or odm_metadata_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=labels,
        active_deadline_seconds=86400,
        containers=[
            {
                "name": "metadata",
                "image": DIRECT_ODM_PROCESS_IMAGE,
                "command": command,
                "args": args,
                "resources": kubernetes_job_resources(
                    cpu="1",
                    memory="2Gi",
                    ephemeral_request="512Mi",
                    ephemeral_limit="512Mi",
                ),
                "volumeMounts": volume_mounts("workspace", "/workspace"),
            }
        ],
        volumes=[direct_odm_scratch_workspace_volume()],
    )
    return place_direct_odm_job(job)


def metadata_manifest_script(
    workdir: str, *, asset_class: str, allow_oblique: bool = False
) -> str:
    """Hash the parsed source bytes and ODM's native cache after dataset completes."""

    return (
        "python3 - <<'PY'\n"
        "import hashlib\nimport json\nfrom pathlib import Path\n"
        f"root = Path({workdir!r})\n"
        "images = root / 'images'\n"
        "cache = root / 'images.json'\n"
        "photos = json.loads(cache.read_text())\n"
        "files = sorted(p for p in images.rglob('*') if p.is_file())\n"
        "if not files or not photos or not isinstance(photos, list):\n"
        "    raise SystemExit('ODM metadata has no source images or parsed photos')\n"
        + _source_hash_rows_script()
        + _image_inventory_script()
        + f"asset_class = {asset_class!r}\n"
        + rtk_summary_script()
        + "manifest = {'schema': 1, 'photos': len(photos), 'cache_sha256': hashlib.sha256(cache.read_bytes()).hexdigest(), 'rtk_summary_sha256': hashlib.sha256(rtk_path.read_bytes()).hexdigest(), 'files': rows}\n"
        f"(root / {SOURCE_MANIFEST_NAME!r}).write_text(json.dumps(manifest, separators=(',', ':')))\n"
        + _metadata_review_script(asset_class, allow_oblique=allow_oblique)
        + "PY\n"
    )


def verify_metadata_script(
    workdir: str, *, asset_class: str, allow_oblique: bool = False
) -> str:
    """Reject changed source bytes or cache before a costly processor starts."""

    return (
        "python3 - <<'PY'\n"
        "import hashlib\nimport json\nfrom pathlib import Path\n"
        f"root = Path({workdir!r})\n"
        "images = root / 'images'\n"
        "cache = root / 'images.json'\n"
        f"manifest = json.loads((root / {SOURCE_MANIFEST_NAME!r}).read_text())\n"
        "if manifest.get('schema') != 1 or hashlib.sha256(cache.read_bytes()).hexdigest() != manifest.get('cache_sha256'):\n"
        "    raise SystemExit('ODM metadata cache changed after preflight')\n"
        "photos = json.loads(cache.read_text())\n"
        "if not isinstance(photos, list) or len(photos) != manifest.get('photos'):\n"
        "    raise SystemExit('ODM metadata photo count changed after preflight')\n"
        + _source_hash_rows_script()
        + "if rows != manifest.get('files'):\n"
        "    raise SystemExit('ODM source bytes changed after metadata preflight')\n"
        + _image_inventory_script()
        + f"rtk_path = root / {RTK_SUMMARY_NAME!r}\n"
        "if not rtk_path.is_file() or hashlib.sha256(rtk_path.read_bytes()).hexdigest() != manifest.get('rtk_summary_sha256'):\n"
        "    raise SystemExit('ODM source RTK summary changed after metadata preflight')\n"
        + _metadata_review_script(asset_class, allow_oblique=allow_oblique)
        + "PY\n"
    )


def _image_inventory_script() -> str:
    """Require one parsed photo for each selected source image."""

    return (
        "from collections import Counter\n"
        "parsed_names = [photo.get('filename') for photo in photos]\n"
        "source_names = [Path(row[0]).name for row in rows]\n"
        "if len(set(source_names)) != len(source_names) or any(not isinstance(name, str) or not name for name in parsed_names) or Counter(parsed_names) != Counter(source_names):\n"
        "    raise SystemExit('ODM metadata image inventory does not match source images')\n"
    )


def _metadata_review_script(asset_class: str, *, allow_oblique: bool = False) -> str:
    """Write family and orientation reports before rejecting ineligible inputs.

    With ``allow_oblique`` the orientation report keeps its oblique photos and marks
    ``allow_oblique``, and only unknown pitch holds the set.
    """

    if asset_class not in {"drone_multispectral", "drone_rgb_image"}:
        raise ValueError(f"unsupported ODM input-family asset class: {asset_class}")
    return (
        f"asset_class = {asset_class!r}\n"
        "expected_bands = {'Green', 'Red', 'RedEdge', 'NIR'}\n"
        "families = {}\n"
        "unexpected = []\n"
        "for photo in photos if asset_class == 'drone_multispectral' else []:\n"
        "    name = photo['filename']\n"
        "    capture_uuid = photo.get('capture_uuid')\n"
        "    band = photo.get('band_name')\n"
        "    if not isinstance(capture_uuid, str) or not capture_uuid or band not in expected_bands | {'RGB'}:\n"
        "        unexpected.append(name)\n"
        "        continue\n"
        "    families.setdefault(capture_uuid, {}).setdefault(band, []).append(name)\n"
        "complete = []\n"
        "incomplete = []\n"
        "rgb_only = []\n"
        "paired_rgb = 0\n"
        "spectral_photos = 0\n"
        "for capture_uuid, bands in sorted(families.items()):\n"
        "    spectral = {band: names for band, names in bands.items() if band in expected_bands}\n"
        "    spectral_photos += sum(len(names) for names in spectral.values())\n"
        "    if not spectral:\n"
        "        rgb_only.extend(bands.get('RGB', []))\n"
        "    elif set(spectral) == expected_bands and all(len(names) == 1 for names in spectral.values()) and len(bands.get('RGB', [])) <= 1:\n"
        "        complete.append(capture_uuid)\n"
        "        paired_rgb += len(bands.get('RGB', []))\n"
        "    else:\n"
        "        incomplete.append({'capture_uuid': capture_uuid, 'bands': {band: len(names) for band, names in sorted(bands.items())}})\n"
        "family_ineligible = asset_class == 'drone_multispectral' and (not complete or bool(incomplete or paired_rgb or rgb_only or unexpected))\n"
        "multispectral_status = 'not_applicable' if asset_class != 'drone_multispectral' else 'held' if family_ineligible else 'eligible'\n"
        "family_review = {'schema': 1, 'asset_class': asset_class, 'photos': len(photos), 'complete_four_band_families': len(complete), 'spectral_photos': spectral_photos, 'paired_rgb_photos': paired_rgb, 'rgb_only_photos': sorted(rgb_only), 'rgb_only_processing_status': 'separate_rgb_review_required' if rgb_only else 'none', 'incomplete_families': incomplete, 'unexpected_photos': sorted(unexpected), 'multispectral_processing_status': multispectral_status}\n"
        "(root / 'odm-input-family-review.json').write_text(json.dumps(family_review, separators=(',', ':')))\n"
        "import math\n"
        "unknown_pitch = []\n"
        "non_nadir = []\n"
        "for photo in photos:\n"
        "    name = str(photo.get('filename') or '')\n"
        "    pitch = photo.get('pitch')\n"
        "    if type(pitch) not in (int, float) or not math.isfinite(pitch):\n"
        "        unknown_pitch.append(name)\n"
        "    elif abs(pitch) > 10:\n"
        "        non_nadir.append([name, pitch])\n"
        "review = {'schema': 1, 'photos': len(photos), 'max_nadir_pitch_degrees': 10, 'unknown_pitch': unknown_pitch, 'non_nadir': non_nadir}\n"
        + ("review['allow_oblique'] = True\n" if allow_oblique else "")
        + "(root / 'odm-orientation-review.json').write_text(json.dumps(review, separators=(',', ':')))\n"
        "if family_ineligible:\n"
        "    raise SystemExit(f'ODM input families ineligible: {len(incomplete)} incomplete, {paired_rgb} paired RGB, {len(rgb_only)} RGB-only, {len(unexpected)} unrecognized photos')\n"
        + f"if unknown_pitch or (non_nadir and not {allow_oblique!r}):\n"
        "    raise SystemExit(f'ODM orientation ineligible: {len(unknown_pitch)} unknown pitch, {len(non_nadir)} non-nadir photos')\n"
    )


def _source_hash_rows_script() -> str:
    """Return Python code that builds the byte digest rows for cache creation and admission.

    Returns:
        Python code that sets ``rows`` in sorted path order. Parallel readers and progress
        lines come from :func:`parallel_map_script`.
    """

    return (
        "def _source_hash_row(path):\n"
        "    digest = hashlib.sha256()\n"
        "    with path.open('rb') as stream:\n"
        "        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):\n"
        "            digest.update(chunk)\n"
        "    return [path.relative_to(images).as_posix(), path.stat().st_size,\n"
        "            digest.hexdigest()]\n"
        + parallel_map_script()
        + "rows = _parallel_map(_source_hash_row,\n"
        "                     sorted(p for p in images.rglob('*') if p.is_file()),\n"
        "                     'Source files hashed with SHA-256')\n"
    )


__all__ = [
    "ORIENTATION_PREFLIGHT_VERSION",
    "build_odm_metadata_job",
    "odm_metadata_job_name",
    "oblique_allowed",
    "odm_retry_metadata_job_name",
    "verify_metadata_script",
]
