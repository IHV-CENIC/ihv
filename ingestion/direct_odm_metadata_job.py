"""Prepare ODM's own image database before reserving processor resources."""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from common.text_values import identifier_slug
from ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_scratch_workspace_volume,
)
from ingestion.direct_odm_batch_process_job import DIRECT_ODM_PROCESS_IMAGE, _odm_options
from ingestion.direct_odm_batch_process_scripts import exifread_patch_script
from ingestion.kubernetes_job_identity import (
    bounded_kubernetes_job_name,
    kubernetes_stage_labels,
)
from ingestion.kubernetes_job_manifest import (
    build_kubernetes_job_manifest,
    kubernetes_job_resources,
    volume_mounts,
)

ORIENTATION_PREFLIGHT_VERSION = "full-image-orientation-v1"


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


def build_odm_metadata_job(
    entry: Mapping[str, Any], *, batch_id: str, job_name: str | None = None
) -> dict[str, Any]:
    """Run pinned ODM through dataset on source images already downloaded to CephFS."""

    dataset_id = str(entry["dataset_id"])
    job_id = f"odm-{identifier_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    odm_options = _odm_options(str(entry["asset_class"]))
    script = (
        "set -euo pipefail\n"
        + f'test -n "$(find {shlex.quote(workdir + "/images")} -type f -print -quit)"\n'
        + exifread_patch_script()
        + f"python3 run.py {odm_options} --end-with dataset --max-concurrency 2 "
        + f"--project-path /workspace {shlex.quote(job_id)}\n"
        + metadata_manifest_script(workdir)
    )
    if entry.get("workspace_mode") == "node_local":
        script += f"rm -rf -- {shlex.quote(workdir + '/images')}\n"
    labels = kubernetes_stage_labels(
        "map-direct-odm-batch", batch_id, dataset_id, "odm-metadata"
    )
    return build_kubernetes_job_manifest(
        name=job_name or odm_metadata_job_name(dataset_id),
        namespace=DIRECT_ODM_JOB_NAMESPACE,
        labels=labels,
        active_deadline_seconds=86400,
        containers=[
            {
                "name": "metadata",
                "image": DIRECT_ODM_PROCESS_IMAGE,
                "command": ["/bin/bash", "-c"],
                "args": [script],
                "resources": kubernetes_job_resources(
                    cpu="2",
                    memory="16Gi",
                    ephemeral_request="10Gi",
                    ephemeral_limit="40Gi",
                ),
                "volumeMounts": volume_mounts("workspace", "/workspace"),
            }
        ],
        volumes=[direct_odm_scratch_workspace_volume()],
    )


def metadata_manifest_script(workdir: str) -> str:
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
        + "manifest = {'schema': 1, 'photos': len(photos), 'cache_sha256': hashlib.sha256(cache.read_bytes()).hexdigest(), 'files': rows}\n"
        "(root / 'odm-metadata-source-sha256.json').write_text(json.dumps(manifest, separators=(',', ':')))\n"
        + _orientation_review_script()
        + "PY\n"
    )


def verify_metadata_script(workdir: str) -> str:
    """Reject changed source bytes or cache before a costly processor starts."""

    return (
        "python3 - <<'PY'\n"
        "import hashlib\nimport json\nfrom pathlib import Path\n"
        f"root = Path({workdir!r})\n"
        "images = root / 'images'\n"
        "cache = root / 'images.json'\n"
        "manifest = json.loads((root / 'odm-metadata-source-sha256.json').read_text())\n"
        "if manifest.get('schema') != 1 or hashlib.sha256(cache.read_bytes()).hexdigest() != manifest.get('cache_sha256'):\n"
        "    raise SystemExit('ODM metadata cache changed after preflight')\n"
        "photos = json.loads(cache.read_text())\n"
        "if not isinstance(photos, list) or len(photos) != manifest.get('photos'):\n"
        "    raise SystemExit('ODM metadata photo count changed after preflight')\n"
        + _source_hash_rows_script()
        + "if rows != manifest.get('files'):\n"
        "    raise SystemExit('ODM source bytes changed after metadata preflight')\n"
        + _image_inventory_script()
        + _orientation_review_script()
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


def _orientation_review_script() -> str:
    """Reject an entire set if ODM parsed an unknown or non-nadir camera pitch."""

    return (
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
        "(root / 'odm-orientation-review.json').write_text(json.dumps(review, separators=(',', ':')))\n"
        "if unknown_pitch or non_nadir:\n"
        "    raise SystemExit(f'ODM orientation ineligible: {len(unknown_pitch)} unknown pitch, {len(non_nadir)} non-nadir photos')\n"
    )


def _source_hash_rows_script() -> str:
    """Build the same ordered byte digest rows for cache creation and admission."""

    return (
        "rows = []\n"
        "for path in sorted(p for p in images.rglob('*') if p.is_file()):\n"
        "    digest = hashlib.sha256()\n"
        "    with path.open('rb') as stream:\n"
        "        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):\n"
        "            digest.update(chunk)\n"
        "    rows.append([path.relative_to(images).as_posix(), path.stat().st_size, digest.hexdigest()])\n"
    )


__all__ = [
    "ORIENTATION_PREFLIGHT_VERSION",
    "build_odm_metadata_job",
    "odm_metadata_job_name",
    "odm_retry_metadata_job_name",
    "verify_metadata_script",
]
