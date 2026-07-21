"""Render direct ODM and full-resolution COG Kubernetes Jobs for one batch entry."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

DIRECT_ODM_JOB_NAMESPACE = "ihv-cenic"
DIRECT_ODM_SCRATCH_CLAIM = "map-direct-odm-scratch"
DIRECT_ODM_PROCESS_IMAGE = "docker.io/opendronemap/odm:3.5.6"
_GIBIBYTE = 1024**3


@dataclass(frozen=True)
class _DirectOdmResourceProfile:
    """A conservative CPU and memory tier for one known source inventory."""

    name: str
    cpu: str
    memory: str
    ephemeral_request: str
    ephemeral_limit: str
    download_cpu: str
    download_memory: str
    download_ephemeral_request: str
    download_ephemeral_limit: str
    gdal_cache_max_mib: str


_COMPACT_DIRECT_ODM_PROFILE = _DirectOdmResourceProfile(
    name="compact",
    cpu="8",
    memory="48Gi",
    ephemeral_request="40Gi",
    ephemeral_limit="120Gi",
    download_cpu="1",
    download_memory="4Gi",
    download_ephemeral_request="10Gi",
    download_ephemeral_limit="50Gi",
    gdal_cache_max_mib="4096",
)
_BALANCED_DIRECT_ODM_PROFILE = _DirectOdmResourceProfile(
    name="balanced",
    cpu="16",
    memory="96Gi",
    ephemeral_request="75Gi",
    ephemeral_limit="225Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_HIGH_MEMORY_DIRECT_ODM_PROFILE = _DirectOdmResourceProfile(
    name="high-memory",
    cpu="16",
    memory="192Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_MAXIMUM_MEMORY_DIRECT_ODM_PROFILE = _DirectOdmResourceProfile(
    # This is NRP's 1-TiB per-Pod ceiling, selected only after measuring a raster whose
    # four-band uncompressed lower bound exceeds one tebibyte.
    name="maximum-memory",
    cpu="16",
    memory="1Ti",
    ephemeral_request="300Gi",
    ephemeral_limit="600Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_FULL_DIRECT_ODM_PROFILE = _DirectOdmResourceProfile(
    name="full",
    cpu="32",
    memory="160Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="16384",
)


def direct_odm_job_name(dataset_id: str) -> str:
    """Return a bounded, deterministic direct-ODM Job name."""

    return _job_name("map-odm", dataset_id)


def direct_odm_retry_job_name(dataset_id: str, retry_token: str) -> str:
    """Return a distinct, auditable Job name for one operator-selected retry."""

    return _job_name("map-odm-retry", f"{dataset_id}-{retry_token}")


def direct_odm_download_job_name(dataset_id: str) -> str:
    """Return a bounded name for the low-resource source-copy Job."""

    return _job_name("map-download", dataset_id)


def fullres_cog_job_name(dataset_id: str) -> str:
    """Return a bounded, deterministic full-resolution COG Job name."""

    return _job_name("map-cog", dataset_id)


def direct_odm_workspace_upload_job_name(dataset_id: str) -> str:
    """Return a bounded name for the low-resource ODM workspace upload Job."""

    return _job_name("map-upload", dataset_id)


def build_direct_odm_job(entry: Mapping[str, Any], *, batch_id: str) -> dict[str, Any]:
    """Build the processor-only direct ODM Job from an already copied source set."""

    dataset_id = str(entry["dataset_id"])
    job_name = direct_odm_job_name(dataset_id)
    job_id = f"odm-{_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    odm_options = _odm_options(str(entry["asset_class"]))
    profile = _direct_odm_resource_profile(entry)
    labels = _labels(batch_id, dataset_id, "direct-odm")
    labels["ihv.cenic/resource-profile"] = profile.name
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": job_name, "namespace": DIRECT_ODM_JOB_NAMESPACE, "labels": labels},
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 43200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "nodeSelector": {"kubernetes.io/os": "linux"},
                    "containers": [
                        _process_container(job_id, workdir, odm_options, profile, entry),
                    ],
                    "volumes": [_scratch_workspace_volume()],
                },
            },
        },
    }


def build_direct_odm_download_job(
    entry: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build the low-resource source-copy Job before the ODM processor is scheduled."""

    dataset_id = str(entry["dataset_id"])
    source_prefix = str(entry["set_prefix"]).strip("/")
    job_id = f"odm-{_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    profile = _direct_odm_resource_profile(entry)
    labels = _labels(batch_id, dataset_id, "source-download")
    labels["ihv.cenic/resource-profile"] = profile.name
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": direct_odm_download_job_name(dataset_id),
            "namespace": DIRECT_ODM_JOB_NAMESPACE,
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 43200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "nodeSelector": {"kubernetes.io/os": "linux"},
                    "containers": [_download_container(source_prefix, workdir, profile)],
                    "volumes": [
                        _scratch_workspace_volume(),
                        {"name": "rclone-config", "emptyDir": {}},
                    ],
                },
            },
        },
    }


def build_direct_odm_workspace_upload_job(
    entry: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build the low-resource Job that publishes and removes one CephFS workspace."""

    dataset_id = str(entry["dataset_id"])
    source_prefix = str(entry["set_prefix"]).strip("/")
    job_id = f"odm-{_slug(dataset_id)}"
    workdir = f"/workspace/{job_id}"
    labels = _labels(batch_id, dataset_id, "workspace-upload")
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": direct_odm_workspace_upload_job_name(dataset_id),
            "namespace": DIRECT_ODM_JOB_NAMESPACE,
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 43200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "nodeSelector": {"kubernetes.io/os": "linux"},
                    "containers": [_workspace_upload_container(source_prefix, workdir)],
                    "volumes": [
                        _scratch_workspace_volume(),
                        {"name": "rclone-config", "emptyDir": {}},
                    ],
                },
            },
        },
    }


def build_fullres_cog_job(
    entry: Mapping[str, Any], product: Mapping[str, Any], *, batch_id: str
) -> dict[str, Any]:
    """Build a COG publication Job for a completed direct ODM workspace."""

    dataset_id = str(entry["dataset_id"])
    source_uri = str(product["odm_orthophoto_uri"])
    destination_uri = str(product["storage_uri"])
    labels = _labels(batch_id, dataset_id, "fullres-cog")
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": fullres_cog_job_name(dataset_id),
            "namespace": DIRECT_ODM_JOB_NAMESPACE,
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": 7200,
            "ttlSecondsAfterFinished": 604800,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    # COG creation is an init stage so an OOM or conversion failure terminates
                    # the Pod. An upload sidecar cannot otherwise observe SIGKILL and would wait
                    # forever for a status marker that the killed converter never writes.
                    "initContainers": [
                        _cog_download_container(source_uri),
                        _cog_container(),
                    ],
                    "containers": [_cog_upload_container(destination_uri)],
                    "volumes": [
                        {"name": "work", "emptyDir": {}},
                        {"name": "rclone-config", "emptyDir": {}},
                    ],
                },
            },
        },
    }


def _download_container(
    source_prefix: str,
    workdir: str,
    profile: _DirectOdmResourceProfile,
) -> dict[str, Any]:
    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"rm -rf '{workdir}'\n"
            + f"mkdir -p '{workdir}/images'\n"
            + f"rclone copy 's3:ihv-cenic/{source_prefix}/' '{workdir}/images' \\\n  --config /config/rclone/rclone.conf \\\n  --filter '- derivatives/**' \\\n  --filter '- output/**' \\\n  --filter '- **/output/**' \\\n  --filter '+ *.jpg' \\\n  --filter '+ *.jpeg' \\\n  --filter '+ *.JPG' \\\n  --filter '+ *.JPEG' \\\n  --filter '+ *.tiff' \\\n  --filter '+ *.tif' \\\n  --filter '+ *.TIFF' \\\n  --filter '+ *.TIF' \\\n  --filter '- *'\n"
            + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu=profile.download_cpu,
            memory=profile.download_memory,
            ephemeral_request=profile.download_ephemeral_request,
            ephemeral_limit=profile.download_ephemeral_limit,
        ),
        "volumeMounts": _mounts("workspace", "/workspace") + _mounts("rclone-config", "/config/rclone"),
    }


def _process_container(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: _DirectOdmResourceProfile,
    entry: Mapping[str, Any],
) -> dict[str, Any]:
    strategy = entry.get("odm_orthophoto_strategy")
    if strategy is None:
        script = _standard_process_script(job_id, workdir, odm_options, profile)
    elif strategy == "sequential-bands":
        script = _sequential_band_orthophoto_process_script(
            workdir,
            profile,
            _recovery_orthophoto_settings(entry),
        )
    elif strategy == "spatially-tiled-bands":
        script = _spatially_tiled_band_orthophoto_process_script(
            workdir,
            profile,
            _recovery_orthophoto_settings(entry),
        )
    else:
        raise ValueError(f"unsupported direct ODM orthophoto strategy: {strategy}")
    return {
        "name": "process",
        # CPU-only Jobs must use the CPU image. The GPU image links dense-reconstruction
        # binaries against libcuda and fails once it reaches those stages without a GPU mount.
        "image": DIRECT_ODM_PROCESS_IMAGE,
        "command": ["/bin/bash", "-c"],
        "args": [script],
        "env": [
            {"name": "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION", "value": "0.1"},
            {"name": "MAP_ODM_GDAL_CACHE_MAX_MIB", "value": profile.gdal_cache_max_mib},
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(
            cpu=profile.cpu,
            memory=profile.memory,
            ephemeral_request=profile.ephemeral_request,
            ephemeral_limit=profile.ephemeral_limit,
        ),
        "volumeMounts": _mounts("workspace", "/workspace"),
    }


def _standard_process_script(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: _DirectOdmResourceProfile,
) -> str:
    return (
        "set -euo pipefail\n"
        + _gdal_tool_preflight()
        + f"test -n \"$(find '{workdir}/images' -type f -print -quit)\"\n"
            + "python3 - <<'PY'\n"
            + "from pathlib import Path\n"
            + "path = Path('/code/venv/lib/python3.12/site-packages/exifread/core/exif_header.py')\n"
            + "source = path.read_text()\n"
            + "old = 'printable = str(values[0])'\n"
            + "new = 'printable = str(values[0]) if values else \"\"'\n"
            + "if old in source: path.write_text(source.replace(old, new, 1))\n"
            + "elif new not in source: raise SystemExit('expected exifread expression not found')\n"
            + "PY\n"
            + "python3 - <<'PY'\n"
            + "from pathlib import Path\n"
            + "path = Path('/code/opendm/concurrency.py')\n"
            + "source = path.read_text()\n"
            + "old = 'return max(minimum, (virtual_memory().available / 1024 / 1024) * use_at_most)'\n"
            + "new = \"return max(minimum, min(int(os.environ.get('MAP_ODM_GDAL_CACHE_MAX_MIB', '8192')), (virtual_memory().available / 1024 / 1024) * use_at_most))\"\n"
            + "if old in source: path.write_text(source.replace(old, new, 1))\n"
            + "elif new not in source: raise SystemExit('expected ODM memory expression not found')\n"
            + "PY\n"
            + f"python3 run.py {odm_options} --feature-type sift --max-concurrency {profile.cpu} \\\n  --orthophoto-resolution \"$MAP_SCALEODM_ORTHOPHOTO_RESOLUTION\" \\\n  --project-path /workspace '{job_id}'\n"
    )


def _recovery_orthophoto_settings(entry: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return an explicit measured render specification for an oversized four-band raster."""

    settings = entry.get("odm_orthophoto_settings")
    if not isinstance(settings, Mapping):
        raise ValueError("sequential-bands ODM recovery requires odm_orthophoto_settings")
    required = ("pixels_per_meter", "utm_north_offset", "utm_east_offset", "a_srs")
    missing = [name for name in required if not settings.get(name)]
    if missing:
        raise ValueError(f"sequential-bands ODM recovery missing settings: {', '.join(missing)}")
    if float(settings["pixels_per_meter"]) <= 0:
        raise ValueError("sequential-bands ODM pixels_per_meter must be positive")
    return settings


def _sequential_band_orthophoto_process_script(
    workdir: str,
    profile: _DirectOdmResourceProfile,
    settings: Mapping[str, Any],
) -> str:
    """Render aligned multispectral meshes one at a time, then stream them into one GeoTIFF."""

    quoted_workdir = shlex.quote(workdir)
    pixels_per_meter = shlex.quote(str(settings["pixels_per_meter"]))
    north_offset = shlex.quote(str(settings["utm_north_offset"]))
    east_offset = shlex.quote(str(settings["utm_east_offset"]))
    srs = shlex.quote(str(settings["a_srs"]))
    output_dir = f"{quoted_workdir}/odm_orthophoto"
    model_dir = f"{quoted_workdir}/odm_texturing_25d"
    return (
        "set -euo pipefail\n"
        + _gdal_tool_preflight()
        + f"test -n \"$(find {quoted_workdir}/images -type f -print -quit)\"\n"
        + f"mkdir -p {output_dir}\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "render_band() {\n"
        + "  band=$1\n  model=$2\n  output=$3\n"
        + "  /code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + "    -inputFiles \"$model\" -logFile \"$output.log\" -outputFile \"$output\" \\\n"
        + f"    -resolution {pixels_per_meter} -verbose -outputCornerFile \"$output.corners\" \\\n"
        + "    -bands \"$band\" \\\n"
        + f"    -utm_north_offset {north_offset} -utm_east_offset {east_offset} -a_srs {srs} \\\n"
        + "    -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n"
        + f"    -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu}\n"
        + "}\n"
        + f"render_band Red {model_dir}/red/odm_textured_model_geo.obj {output_dir}/band-red.tif\n"
        + f"render_band Green {model_dir}/odm_textured_model_geo.obj {output_dir}/band-green.tif\n"
        + f"render_band NIR {model_dir}/nir/odm_textured_model_geo.obj {output_dir}/band-nir.tif\n"
        + f"render_band RedEdge {model_dir}/rededge/odm_textured_model_geo.obj {output_dir}/band-rededge.tif\n"
        + f"gdalbuildvrt -separate {output_dir}/odm_orthophoto.vrt \\\n"
        + f"  {output_dir}/band-red.tif {output_dir}/band-green.tif {output_dir}/band-nir.tif {output_dir}/band-rededge.tif\n"
        + "gdal_translate -of GTiff -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 \\\n"
        + f"  -co BIGTIFF=IF_SAFER -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu} \\\n"
        + f"  {output_dir}/odm_orthophoto.vrt {output_dir}/odm_orthophoto.tif\n"
        + f"gdalinfo -json {output_dir}/odm_orthophoto.tif | python3 -c \\\n"
        + "'import json, sys; assert len(json.load(sys.stdin).get(\"bands\", [])) == 4'\n"
        + f"rm -f {output_dir}/band-*.tif {output_dir}/odm_orthophoto.vrt\n"
    )


_MESH_TILE_SCRIPT = r"""
import json
import sys
from pathlib import Path


source_path = Path(sys.argv[1])
destination = Path(sys.argv[2])
columns = int(sys.argv[3])
rows = int(sys.argv[4])
destination.mkdir(parents=True, exist_ok=True)

vertices = []
texture_coordinates = []
normals = []
faces = [[] for _ in range(columns * rows)]
face_records = []
material = None
material_library = None
xmin = ymin = float("inf")
xmax = ymax = float("-inf")


def index(reference, length):
    value = int(reference)
    return value - 1 if value > 0 else length + value


for raw in source_path.read_text().splitlines():
    parts = raw.split()
    if not parts:
        continue
    if parts[0] == "mtllib":
        material_library = " ".join(parts[1:])
    elif parts[0] == "v":
        x, y = float(parts[1]), float(parts[2])
        vertices.append((raw, x, y))
        xmin, xmax = min(xmin, x), max(xmax, x)
        ymin, ymax = min(ymin, y), max(ymax, y)
    elif parts[0] == "vt":
        texture_coordinates.append(raw)
    elif parts[0] == "vn":
        normals.append(raw)
    elif parts[0] == "usemtl":
        material = " ".join(parts[1:])
    elif parts[0] == "f":
        refs = parts[1:]
        xy = [vertices[index(reference.split("/")[0], len(vertices))] for reference in refs]
        cx = sum(point[1] for point in xy) / len(xy)
        cy = sum(point[2] for point in xy) / len(xy)
        col = min(columns - 1, max(0, int((cx - xmin) / (xmax - xmin) * columns)))
        row = min(rows - 1, max(0, int((cy - ymin) / (ymax - ymin) * rows)))
        tile_index = row * columns + col
        faces[tile_index].append((material, refs))
        face_records.append((material, refs, tile_index))

if material_library is None:
    raise SystemExit("mesh is missing an mtllib declaration")
material_path = (source_path.parent / material_library).resolve()
metadata = []


for tile_index, tile_faces in enumerate(faces):
    if not tile_faces:
        continue
    vertex_indices = set()
    for _, refs in tile_faces:
        for reference in refs:
            parts = reference.split("/")
            vertex_indices.add(index(parts[0], len(vertices)))
    anchor = vertices[min(vertex_indices)][0]
    anchor_index = min(vertex_indices)
    row, col = divmod(tile_index, columns)
    tile_path = destination / f"tile-{row}-{col}.obj"
    with tile_path.open("w") as output:
        output.write(f"mtllib {material_path}\n")
        # Preserve every source index. ODM's OBJ reader has a nonstandard texture-coordinate
        # reconciliation path; compactly renumbering a partial mesh changes that path and can
        # make its otherwise homogeneous float textures appear incompatible. Unused vertices are
        # collapsed to an in-tile anchor so they cannot expand the orthophoto bounds.
        for vertex_index, vertex in enumerate(vertices):
            output.write((vertex[0] if vertex_index in vertex_indices else anchor) + "\n")
        for texture_coordinate in texture_coordinates:
            output.write(texture_coordinate + "\n")
        for normal in normals:
            output.write(normal + "\n")
        # Retain the original material and face sequence. ODM/PCL treats that sequence as part
        # of its texture state; omitting faces makes homogeneous float textures look incompatible.
        # Faces outside this tile collapse onto the in-tile anchor, so they have no raster area.
        previous_material = None
        for face_material, refs, face_tile_index in face_records:
            if face_material != previous_material:
                output.write(f"usemtl {face_material}\n")
                previous_material = face_material
            if face_tile_index == tile_index:
                rendered = refs
            else:
                rendered = [
                    str(anchor_index + 1) + ("/" + ref.split("/", 1)[1] if "/" in ref else "")
                    for ref in refs
                ]
            output.write("f " + " ".join(rendered) + "\n")
    xs = [vertices[old][1] for old in vertex_indices]
    ys = [vertices[old][2] for old in vertex_indices]
    metadata.append(
        {
            "faces": len(tile_faces),
            "path": str(tile_path),
            "row": row,
            "column": col,
            "bounds": [min(xs), min(ys), max(xs), max(ys)],
        }
    )

if not metadata:
    raise SystemExit("mesh tiling produced no faces")
(destination / "tiles.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
"""


def _spatially_tiled_band_orthophoto_process_script(
    workdir: str,
    profile: _DirectOdmResourceProfile,
    settings: Mapping[str, Any],
) -> str:
    """Render each band as mesh tiles, then stream its mosaic and the four-band product."""

    try:
        columns = int(settings["tile_columns"])
        rows = int(settings["tile_rows"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("spatially-tiled-bands ODM recovery needs integer tile rows and columns") from exc
    if columns < 2 or rows < 2:
        raise ValueError("spatially-tiled-bands ODM recovery needs at least a 2 by 2 grid")
    quoted_workdir = shlex.quote(workdir)
    pixels_per_meter = shlex.quote(str(settings["pixels_per_meter"]))
    north_offset = shlex.quote(str(settings["utm_north_offset"]))
    east_offset = shlex.quote(str(settings["utm_east_offset"]))
    srs = shlex.quote(str(settings["a_srs"]))
    output_dir = f"{quoted_workdir}/odm_orthophoto"
    model_dir = f"{quoted_workdir}/odm_texturing_25d"
    return (
        "set -euo pipefail\n"
        + _gdal_tool_preflight()
        + "shopt -s nullglob\n"
        + f"test -n \"$(find {quoted_workdir}/images -type f -print -quit)\"\n"
        + f"mkdir -p {output_dir}/mesh-tiles\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "cat > /tmp/odm_mesh_tiles.py <<'PY'\n"
        + _MESH_TILE_SCRIPT
        + "PY\n"
        + "render_band_tiles() {\n"
        + "  band=$1\n  short=$2\n  model=$3\n"
        + f"  tile_dir={output_dir}/mesh-tiles/\"$short\"\n"
        + "  rm -rf \"$tile_dir\"\n"
        + f"  python3 /tmp/odm_mesh_tiles.py \"$model\" \"$tile_dir\" {columns} {rows}\n"
        + "  for texture in \"$(dirname \"$model\")\"/*_map_Kd.tif; do\n"
        + "    ln -s \"$texture\" \"$tile_dir/$(basename \"$texture\")\"\n"
        + "  done\n"
        + "  tile_meshes=(\"$tile_dir\"/*.obj)\n"
        + "  ((${#tile_meshes[@]}))\n"
        + "  for mesh in \"${tile_meshes[@]}\"; do\n"
        + "    tile=$(basename \"$mesh\" .obj)\n"
        + f"    output={output_dir}/tile-\"$short\"-\"$tile\".tif\n"
        + "    /code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + "      -inputFiles \"$mesh\" -logFile \"$output.log\" -outputFile \"$output\" \\\n"
        + f"      -resolution {pixels_per_meter} -verbose -outputCornerFile \"$output.corners\" \\\n"
        + "      -bands \"$band\" \\\n"
        + f"      -utm_north_offset {north_offset} -utm_east_offset {east_offset} -a_srs {srs} \\\n"
        + "      -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n"
        + f"      -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu}\n"
        + "  done\n"
        + f"  gdalbuildvrt {output_dir}/band-\"$short\".vrt {output_dir}/tile-\"$short\"-*.tif\n"
        + "  rm -rf \"$tile_dir\"\n"
        + "}\n"
        + f"render_band_tiles Red red {model_dir}/red/odm_textured_model_geo.obj\n"
        + f"render_band_tiles Green green {model_dir}/odm_textured_model_geo.obj\n"
        + f"render_band_tiles NIR nir {model_dir}/nir/odm_textured_model_geo.obj\n"
        + f"render_band_tiles RedEdge rededge {model_dir}/rededge/odm_textured_model_geo.obj\n"
        + f"gdalbuildvrt -separate {output_dir}/odm_orthophoto.vrt \\\n"
        + f"  {output_dir}/band-red.vrt {output_dir}/band-green.vrt {output_dir}/band-nir.vrt {output_dir}/band-rededge.vrt\n"
        + "gdal_translate -of GTiff -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 \\\n"
        + f"  -co BIGTIFF=IF_SAFER -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu} \\\n"
        + f"  {output_dir}/odm_orthophoto.vrt {output_dir}/odm_orthophoto.tif\n"
        + f"gdalinfo -json {output_dir}/odm_orthophoto.tif | python3 -c \\\n"
        + "'import json, sys; assert len(json.load(sys.stdin).get(\"bands\", [])) == 4'\n"
        + f"rm -f {output_dir}/tile-*.tif {output_dir}/band-*.vrt {output_dir}/odm_orthophoto.vrt\n"
    )


def _workspace_upload_container(source_prefix: str, workdir: str) -> dict[str, Any]:
    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"test -d '{workdir}'\n"
            + f"rm -rf '{workdir}/images'\n"
            + f"rclone copy '{workdir}' 's3:ihv-cenic/{source_prefix}/derivatives/odm/' \\\n  --config /config/rclone/rclone.conf \\\n  --exclude 'images/**'\n"
            + f"rm -rf '{workdir}'\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"),
        "volumeMounts": _mounts("workspace", "/workspace") + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_download_container(source_uri: str) -> dict[str, Any]:
    return {
        "name": "download",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            _rclone_config_script()
            + f"rclone copyto '{_rclone_uri(source_uri)}' /work/input/odm_orthophoto.tif \\\n  --config /config/rclone/rclone.conf\n"
            + "test -s /work/input/odm_orthophoto.tif\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="2", memory="8Gi", ephemeral_request="100Gi", ephemeral_limit="300Gi"),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _cog_container() -> dict[str, Any]:
    return {
        "name": "cog",
        "image": "docker.io/opendronemap/odm:3.5.6",
        "command": ["/bin/bash", "-c"],
        "args": [
            "set -euo pipefail\n"
            "gdal_translate -of COG -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n  -co BLOCKSIZE=512 -co NUM_THREADS=8 -co RESAMPLING=AVERAGE \\\n  /work/input/odm_orthophoto.tif /work/odm_orthophoto.cog.tif\n"
            "python3 - <<'PY'\n"
            "import json, subprocess\n"
            "source = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/input/odm_orthophoto.tif']))\n"
            "cog = json.loads(subprocess.check_output(['gdalinfo', '-json', '/work/odm_orthophoto.cog.tif']))\n"
            "if source.get('size') != cog.get('size'): raise SystemExit('COG size changed')\n"
            "if len(source.get('bands', [])) != len(cog.get('bands', [])): raise SystemExit('COG band count changed')\n"
            "print(json.dumps({'source_size': source.get('size'), 'cog_size': cog.get('size'), 'bands': len(cog.get('bands', []))}))\n"
            "PY\n"
        ],
        "env": [{"name": "GDAL_CACHEMAX", "value": "8192"}],
        "resources": _resources(cpu="16", memory="64Gi", ephemeral_request="300Gi", ephemeral_limit="400Gi"),
        "volumeMounts": _mounts("work", "/work"),
    }


def _cog_upload_container(destination_uri: str) -> dict[str, Any]:
    return {
        "name": "upload",
        "image": "docker.io/rclone/rclone:1",
        "command": ["/bin/sh", "-c"],
        "args": [
            "set -eu\n"
            f"rclone copyto /work/odm_orthophoto.cog.tif '{_rclone_uri(destination_uri)}' \\\n  --config /config/rclone/rclone.conf\n"
            f"rclone lsl '{_rclone_uri(destination_uri)}' --config /config/rclone/rclone.conf\n"
        ],
        "envFrom": [{"secretRef": {"name": "scaleodm-secrets"}}],
        "resources": _resources(cpu="1", memory="2Gi", ephemeral_request="2Gi", ephemeral_limit="10Gi"),
        "volumeMounts": _mounts("work", "/work") + _mounts("rclone-config", "/config/rclone"),
    }


def _rclone_config_script() -> str:
    return (
        "set -eu\nmkdir -p /config/rclone\ncat > /config/rclone/rclone.conf <<EOF\n"
        "[s3]\ntype = s3\nprovider = Other\nenv_auth = true\n"
        "region = ${AWS_DEFAULT_REGION:-us-east-1}\nendpoint = ${AWS_S3_ENDPOINT}\n"
        "force_path_style = true\nEOF\n"
    )


def _gdal_tool_preflight() -> str:
    """Fail before expensive rendering when the pinned processor lacks a required GDAL tool."""

    return "for tool in gdalbuildvrt gdal_translate gdalinfo; do command -v \"$tool\"; done\n"


def _direct_odm_resource_profile(entry: Mapping[str, Any]) -> _DirectOdmResourceProfile:
    """Choose the smallest safe profile from the approved source inventory."""

    if entry.get("odm_resource_profile") == "maximum-memory":
        return _MAXIMUM_MEMORY_DIRECT_ODM_PROFILE
    if entry.get("odm_resource_profile") == "high-memory":
        return _HIGH_MEMORY_DIRECT_ODM_PROFILE
    file_count = _nonnegative_int(entry.get("file_count"))
    total_size = _nonnegative_int(entry.get("total_size"))
    if file_count is None or total_size is None:
        return _FULL_DIRECT_ODM_PROFILE
    if file_count <= 512 and total_size <= 8 * _GIBIBYTE:
        return _COMPACT_DIRECT_ODM_PROFILE
    if file_count <= 1200 and total_size <= 16 * _GIBIBYTE:
        return _BALANCED_DIRECT_ODM_PROFILE
    return _FULL_DIRECT_ODM_PROFILE


def _nonnegative_int(value: object) -> int | None:
    """Return a nonnegative integer only when the manifest value is trustworthy."""

    try:
        number = int(value)  # Source reports serialize counts and byte totals as JSON numbers.
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _resources(*, cpu: str, memory: str, ephemeral_request: str, ephemeral_limit: str) -> dict[str, dict[str, str]]:
    requests = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_request}
    limits = {"cpu": cpu, "memory": memory, "ephemeral-storage": ephemeral_limit}
    return {"requests": requests, "limits": limits}


def _scratch_workspace_volume() -> dict[str, Any]:
    return {
        "name": "workspace",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }


def _mounts(name: str, path: str) -> list[dict[str, str]]:
    return [{"name": name, "mountPath": path}]


def _labels(batch_id: str, dataset_id: str, stage: str) -> dict[str, str]:
    return {
        "app.kubernetes.io/name": "map-direct-odm-batch",
        "ihv.cenic/batch": _slug(batch_id)[:63],
        "ihv.cenic/dataset": _slug(dataset_id)[:63],
        "ihv.cenic/stage": stage,
    }


def _job_name(prefix: str, dataset_id: str) -> str:
    slug = _slug(dataset_id)
    digest = hashlib.sha1(dataset_id.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug[:53 - len(prefix)]}-{digest}".rstrip("-")


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _odm_options(asset_class: str) -> str:
    if asset_class == "drone_multispectral":
        return "--radiometric-calibration camera"
    if asset_class == "drone_rgb_image":
        return "--fast-orthophoto"
    raise ValueError(f"unsupported direct ODM asset class: {asset_class}")


def _rclone_uri(uri: str) -> str:
    if not uri.startswith("s3://ihv-cenic/"):
        raise ValueError(f"expected ihv-cenic S3 URI, got {uri}")
    return "s3:ihv-cenic/" + uri.removeprefix("s3://ihv-cenic/")


__all__ = [
    "DIRECT_ODM_JOB_NAMESPACE",
    "DIRECT_ODM_SCRATCH_CLAIM",
    "build_direct_odm_download_job",
    "build_direct_odm_job",
    "build_direct_odm_workspace_upload_job",
    "build_fullres_cog_job",
    "direct_odm_download_job_name",
    "direct_odm_job_name",
    "direct_odm_workspace_upload_job_name",
    "fullres_cog_job_name",
]
