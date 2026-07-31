"""Tests for direct-ODM orthophoto recovery script rendering."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from map.ingestion.direct_odm_batch_profiles import direct_odm_resource_profile
import map.ingestion.direct_odm_orthophoto_recovery as direct_odm_orthophoto_recovery
from map.ingestion.direct_odm_orthophoto_recovery import build_recovery_process_script


def test_sequential_band_recovery_avoids_four_band_renderer_memory() -> None:
    """Measured aligned mesh bounds can preserve resolution without a four-band renderer."""

    entry = _entry() | {
        "odm_orthophoto_strategy": "sequential-bands",
        "odm_orthophoto_settings": _render_settings(),
    }
    script = _build_recovery_script(entry)

    assert script.count("/code/SuperBuild/install/bin/odm_orthophoto") == 1
    assert "render_band Red" in script
    assert "render_band Green" in script
    assert "render_band NIR" in script
    assert "render_band RedEdge" in script
    assert "gdalbuildvrt -separate" in script
    assert "for tool in gdalbuildvrt gdal_translate gdalinfo" in script
    assert "gdal_translate -of GTiff" in script
    assert "python3 run.py" not in script


def test_spatially_tiled_band_recovery_preserves_odm_mesh_layout(
    tmp_path: Path,
) -> None:
    """A tile retains the source face sequence but collapses nonlocal faces to its anchor."""

    source = tmp_path / "source.obj"
    source.write_text(
        "\n".join(
            (
                "mtllib source.mtl",
                "v 0 0 0",
                "v 1 0 0",
                "v 0 1 0",
                "v 3 0 0",
                "v 4 0 0",
                "v 3 1 0",
                "v 0 3 0",
                "v 1 3 0",
                "v 0 4 0",
                "v 3 3 0",
                "v 4 3 0",
                "v 3 4 0",
                "usemtl material0000",
                "f 1 2 3",
                "f 4 5 6",
                "f 7 8 9",
                "f 10 11 12",
            )
        )
        + "\n"
    )
    (tmp_path / "source.mtl").write_text("newmtl material0000\n")
    tiles = tmp_path / "tiles"

    subprocess.run(
        [
            sys.executable,
            "-c",
            direct_odm_orthophoto_recovery._mesh_tile_script(),
            str(source),
            str(tiles),
            "2",
            "2",
        ],
        check=True,
    )

    rendered_tiles = sorted(tiles.glob("*.obj"))
    assert len(rendered_tiles) == 4
    material_reference = "mtllib " + str((tmp_path / "source.mtl").resolve())
    assert all(material_reference in path.read_text() for path in rendered_tiles)
    for path in rendered_tiles:
        lines = path.read_text().splitlines()
        faces = [line.split()[1:] for line in lines if line.startswith("f ")]
        assert len(faces) == 4
        assert sum(len(set(face)) == 3 for face in faces) == 1


def test_spatially_tiled_recovery_renders_tiles_before_bands() -> None:
    """The renderer bounds each band before streaming the canonical four-band TIFF."""

    entry = _entry() | {
        "odm_orthophoto_strategy": "spatially-tiled-bands",
        "odm_orthophoto_settings": _render_settings()
        | {
            "tile_columns": 2,
            "tile_rows": 2,
        },
    }
    script = _build_recovery_script(entry)

    assert "odm_mesh_tiles.py" in script
    assert "render_band_tiles Red red" in script
    assert "render_band_tiles RedEdge rededge" in script
    assert 'ln -s "$texture"' in script
    assert 'gdalbuildvrt "$output_dir' not in script
    assert "gdalbuildvrt -separate" in script
    assert "for tool in gdalbuildvrt gdal_translate gdalinfo" in script
    assert "python3 run.py" not in script


@pytest.mark.parametrize(
    ("entry_patch", "message"),
    (
        ({"odm_orthophoto_strategy": "unknown"}, "unsupported direct ODM"),
        ({"odm_orthophoto_strategy": "sequential-bands"}, "requires"),
        (
            {
                "odm_orthophoto_strategy": "spatially-tiled-bands",
                "odm_orthophoto_settings": {
                    "pixels_per_meter": 439.7740374032467,
                    "utm_north_offset": 4256337,
                    "utm_east_offset": 508934,
                    "a_srs": ("+proj=utm +zone=10 +datum=WGS84 +units=m +no_defs +type=crs"),
                    "tile_columns": 2,
                    "tile_rows": 1,
                },
            },
            "at least a 2 by 2 grid",
        ),
    ),
)
def test_recovery_owner_rejects_invalid_contracts(
    entry_patch: dict[str, object],
    message: str,
) -> None:
    """Recovery validation fails before an invalid processor script can be rendered."""

    with pytest.raises(ValueError, match=message):
        _build_recovery_script(_entry() | entry_patch)


def _build_recovery_script(entry: dict[str, object]) -> str:
    """Build a recovery script with the resource profile selected for its entry."""

    return build_recovery_process_script(
        entry,
        workdir="/workspace/odm-recovery",
        profile=direct_odm_resource_profile(entry),
    )


def _render_settings() -> dict[str, object]:
    """Return representative measured orthophoto recovery settings."""

    return {
        "pixels_per_meter": 439.7740374032467,
        "utm_north_offset": 4256337,
        "utm_east_offset": 508934,
        "a_srs": "+proj=utm +zone=10 +datum=WGS84 +units=m +no_defs +type=crs",
    }


def _entry() -> dict[str, object]:
    """Return a representative approved multispectral recovery entry."""

    return {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
        "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
        "odm_resource_profile": "maximum-memory",
    }
