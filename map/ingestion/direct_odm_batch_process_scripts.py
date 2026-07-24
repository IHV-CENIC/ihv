"""Build the processor scripts embedded in direct-ODM Kubernetes Jobs.

The Job-manifest module supplies entry metadata and resource reservations. This module owns the
standard ODM invocation plus the explicitly selected sequential and spatially tiled recovery
renderers, including their early GDAL capability check.
"""

# ruff: noqa: E501

from __future__ import annotations

import shlex
from collections.abc import Mapping
from typing import Any

from map.ingestion.direct_odm_batch_profiles import DirectOdmResourceProfile


def build_process_script(
    entry: Mapping[str, Any],
    *,
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
) -> str:
    """Build the processor command for one approved direct-ODM entry.

    Args:
        entry: Approved manifest entry, including an optional orthophoto-recovery strategy.
        job_id: Stable ODM project name under the shared workspace.
        workdir: Absolute shared-workspace path for the project.
        odm_options: Source-class-specific ODM command options.
        profile: CPU, memory, and GDAL-cache limits for this source inventory.

    Returns:
        Bash script run by the CPU-only ODM container.

    Raises:
        ValueError: If the selected orthophoto strategy or its measured settings are invalid.
    """

    strategy = entry.get("odm_orthophoto_strategy")
    if strategy is None:
        return _standard_process_script(job_id, workdir, odm_options, profile)
    if strategy == "sequential-bands":
        return _sequential_band_orthophoto_process_script(
            workdir,
            profile,
            _recovery_orthophoto_settings(entry),
        )
    if strategy == "spatially-tiled-bands":
        return _spatially_tiled_band_orthophoto_process_script(
            workdir,
            profile,
            _recovery_orthophoto_settings(entry),
        )
    raise ValueError(f"unsupported direct ODM orthophoto strategy: {strategy}")


def _standard_process_script(
    job_id: str,
    workdir: str,
    odm_options: str,
    profile: DirectOdmResourceProfile,
) -> str:
    """Build the normal full-workspace ODM invocation."""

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
    """Validate and return the measured render settings for a recovery strategy."""

    settings = entry.get("odm_orthophoto_settings")
    if not isinstance(settings, Mapping):
        raise ValueError("sequential-bands ODM recovery requires odm_orthophoto_settings")
    required = ("pixels_per_meter", "utm_north_offset", "utm_east_offset", "a_srs")
    missing = [name for name in required if not settings.get(name)]
    if missing:
        raise ValueError(
            f"sequential-bands ODM recovery missing settings: {', '.join(missing)}"
        )
    if float(settings["pixels_per_meter"]) <= 0:
        raise ValueError("sequential-bands ODM pixels_per_meter must be positive")
    return settings


def _sequential_band_orthophoto_process_script(
    workdir: str,
    profile: DirectOdmResourceProfile,
    settings: Mapping[str, Any],
) -> str:
    """Render each aligned mesh separately before assembling the four-band GeoTIFF."""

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
        + f'test -n "$(find {quoted_workdir}/images -type f -print -quit)"\n'
        + f"mkdir -p {output_dir}\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "render_band() {\n"
        + "  band=$1\n  model=$2\n  output=$3\n"
        + "  /code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + '    -inputFiles "$model" -logFile "$output.log" -outputFile "$output" \\\n'
        + f'    -resolution {pixels_per_meter} -verbose -outputCornerFile "$output.corners" \\\n'
        + '    -bands "$band" \\\n'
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
    profile: DirectOdmResourceProfile,
    settings: Mapping[str, Any],
) -> str:
    """Render bounded mesh tiles for each band before creating the four-band GeoTIFF."""

    try:
        columns = int(settings["tile_columns"])
        rows = int(settings["tile_rows"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "spatially-tiled-bands ODM recovery needs integer tile rows and columns"
        ) from exc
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
        + f'test -n "$(find {quoted_workdir}/images -type f -print -quit)"\n'
        + f"mkdir -p {output_dir}/mesh-tiles\n"
        + f"export GDAL_CACHEMAX={profile.gdal_cache_max_mib}\n"
        + "cat > /tmp/odm_mesh_tiles.py <<'PY'\n"
        + _MESH_TILE_SCRIPT
        + "PY\n"
        + "render_band_tiles() {\n"
        + "  band=$1\n  short=$2\n  model=$3\n"
        + f'  tile_dir={output_dir}/mesh-tiles/"$short"\n'
        + '  rm -rf "$tile_dir"\n'
        + f'  python3 /tmp/odm_mesh_tiles.py "$model" "$tile_dir" {columns} {rows}\n'
        + '  for texture in "$(dirname "$model")"/*_map_Kd.tif; do\n'
        + '    ln -s "$texture" "$tile_dir/$(basename "$texture")"\n'
        + "  done\n"
        + '  tile_meshes=("$tile_dir"/*.obj)\n'
        + "  ((${#tile_meshes[@]}))\n"
        + '  for mesh in "${tile_meshes[@]}"; do\n'
        + '    tile=$(basename "$mesh" .obj)\n'
        + f'    output={output_dir}/tile-"$short"-"$tile".tif\n'
        + "    /code/SuperBuild/install/bin/odm_orthophoto \\\n"
        + '      -inputFiles "$mesh" -logFile "$output.log" -outputFile "$output" \\\n'
        + f'      -resolution {pixels_per_meter} -verbose -outputCornerFile "$output.corners" \\\n'
        + '      -bands "$band" \\\n'
        + f"      -utm_north_offset {north_offset} -utm_east_offset {east_offset} -a_srs {srs} \\\n"
        + "      -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=2 -co BIGTIFF=IF_SAFER \\\n"
        + f"      -co BLOCKXSIZE=512 -co BLOCKYSIZE=512 -co NUM_THREADS={profile.cpu}\n"
        + "  done\n"
        + f'  gdalbuildvrt {output_dir}/band-"$short".vrt {output_dir}/tile-"$short"-*.tif\n'
        + '  rm -rf "$tile_dir"\n'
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


def _gdal_tool_preflight() -> str:
    """Return the early capability check required before expensive rendering."""

    return 'for tool in gdalbuildvrt gdal_translate gdalinfo; do command -v "$tool"; done\n'
