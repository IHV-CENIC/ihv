"""Multispectral input family admission and retained review evidence."""

import json
from pathlib import Path
import subprocess

from ingestion.odm.direct_odm_metadata_job import (
    metadata_manifest_script,
    verify_metadata_script,
)


def _write_multispectral_photos(tmp_path: Path, families: dict[str, list[str]]) -> None:
    """Write synthetic image bytes and matching per-band metadata for each capture."""
    images = tmp_path / "images"
    images.mkdir()
    photos = []
    for capture_uuid, bands in families.items():
        for index, band in enumerate(bands):
            name = f"{capture_uuid}_{index}_{band}.TIF"
            (images / name).write_bytes(name.encode())
            photos.append(
                {
                    "filename": name,
                    "capture_uuid": capture_uuid,
                    "band_name": band,
                    "pitch": 0,
                }
            )
    (tmp_path / "images.json").write_text(json.dumps(photos))


def test_multispectral_family_preflight_accepts_spectral_only_inputs(
    tmp_path: Path,
) -> None:
    """Admit complete spectral-only captures and retain their RTK evidence."""
    _write_multispectral_photos(
        tmp_path,
        {
            "spectral-only": ["Green", "Red", "RedEdge", "NIR"],
        },
    )
    xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/" '
        b'xmlns:drone-dji="http://www.dji.com/drone-dji/1.0/" '
        b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:RDF><rdf:Description drone-dji:RtkFlag="34" '
        b'drone-dji:RtkDiffAge="12.5"/></rdf:RDF></x:xmpmeta>'
    )
    next((tmp_path / "images").glob("*_Green.TIF")).write_bytes(b"tiff-header" + xmp)

    subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_multispectral"),
        ],
        check=True,
    )
    subprocess.run(
        [
            "bash",
            "-ec",
            verify_metadata_script(str(tmp_path), asset_class="drone_multispectral"),
        ],
        check=True,
    )
    review = json.loads((tmp_path / "odm-input-family-review.json").read_text())
    assert review["complete_four_band_families"] == 1
    assert review["spectral_photos"] == 4
    assert review["paired_rgb_photos"] == 0
    assert review["rgb_only_photos"] == []
    assert review["multispectral_processing_status"] == "eligible"
    summary = json.loads((tmp_path / "odm-source-rtk-summary.json").read_text())
    assert summary["photo_count"] == 4
    assert summary["solution_counts"] == {"fixed": 0, "float": 1, "unknown": 3}
    assert summary["correction_age_seconds"]["above_10_count"] == 1
    assert summary["position_review_required"] is False


def test_multispectral_family_preflight_holds_paired_rgb(tmp_path: Path) -> None:
    """Hold paired RGB inputs while retaining spectral and orientation review evidence."""
    _write_multispectral_photos(
        tmp_path,
        {"paired": ["RGB", "Green", "Red", "RedEdge", "NIR"]},
    )

    preflight = subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_multispectral"),
        ],
        capture_output=True,
        text=True,
    )
    assert preflight.returncode != 0
    assert "1 paired RGB" in preflight.stderr
    review = json.loads((tmp_path / "odm-input-family-review.json").read_text())
    assert review["complete_four_band_families"] == 1
    assert review["paired_rgb_photos"] == 1
    assert review["multispectral_processing_status"] == "held"
    assert (tmp_path / "odm-orientation-review.json").is_file()


def test_multispectral_family_preflight_keeps_rgb_only_status_and_holds_mixed_input(
    tmp_path: Path,
) -> None:
    """Keep RGB-only review status and reject incomplete or paired spectral families."""
    _write_multispectral_photos(
        tmp_path,
        {
            "paired": ["RGB", "Green", "Red", "RedEdge", "NIR"],
            "rgb-only": ["RGB"],
            "incomplete": ["Green", "Red", "NIR"],
            "double-rgb": ["RGB", "RGB", "Green", "Red", "RedEdge", "NIR"],
        },
    )

    preflight = subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_multispectral"),
        ],
        capture_output=True,
        text=True,
    )
    assert preflight.returncode != 0
    assert (
        "ODM input families ineligible: 2 incomplete, 1 paired RGB, 1 RGB-only"
        in preflight.stderr
    )
    review = json.loads((tmp_path / "odm-input-family-review.json").read_text())
    assert review["complete_four_band_families"] == 1
    assert review["rgb_only_photos"] == ["rgb-only_0_RGB.TIF"]
    assert review["rgb_only_processing_status"] == "separate_rgb_review_required"
    assert review["multispectral_processing_status"] == "held"
    assert review["incomplete_families"] == [
        {
            "capture_uuid": "double-rgb",
            "bands": {"Green": 1, "NIR": 1, "RGB": 2, "Red": 1, "RedEdge": 1},
        },
        {"capture_uuid": "incomplete", "bands": {"Green": 1, "NIR": 1, "Red": 1}},
    ]
    assert (tmp_path / "odm-orientation-review.json").is_file()
    admission = subprocess.run(
        [
            "bash",
            "-ec",
            verify_metadata_script(str(tmp_path), asset_class="drone_multispectral"),
        ],
        capture_output=True,
        text=True,
    )
    assert admission.returncode != 0
    assert "ODM input families ineligible" in admission.stderr
