"""Source bytes, parsed inventories, orientation holds, and RTK evidence."""

import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess

import pytest

from ingestion.odm.direct.metadata_job import (
    metadata_manifest_script,
    oblique_allowed,
    odm_metadata_script,
    verify_metadata_script,
)
from ingestion.odm.sorted.rtk_summary import (
    SOURCE_MANIFEST_NAME,
    SourceRtkSummaryError,
    bind_published_rtk_summary,
    position_review_hold_reason,
)


@pytest.mark.parametrize(
    "placement", ["early", "late", "boundary", "closing-delimiter", "missing"]
)
def test_metadata_job_bounds_early_xmp_reads(tmp_path: Path, placement: str) -> None:
    """Check bounded reads and the existing full-file fallback in the generated Job."""
    photo = tmp_path / "photo.py"
    photo.write_text(
        "class ODM_Photo:\n"
        "    def get_xmp(self, file):\n"
        "        img_bytes = file.read()\n"
        "        xmp_start = img_bytes.find(b'<x:xmpmeta')\n"
        "        xmp_end = img_bytes.find(b'</x:xmpmeta')\n"
        "        if xmp_start < xmp_end:\n"
        "            return img_bytes[xmp_start:xmp_end + 12]\n"
        "        return b''\n"
    )
    script = odm_metadata_script(
        {"dataset_id": "bounded-xmp", "asset_class": "drone_multispectral"}
    )
    start = "python3 - <<'PY_ODM_XMP'\n"
    patch, _, remainder = script.partition(start)[2].partition("\nPY_ODM_XMP\n")
    assert patch and "--end-with dataset" in remainder
    patch = patch.replace("/code/opendm/photo.py", str(photo))
    subprocess.run(["python3", "-c", patch], check=True)
    patched = photo.read_bytes()
    subprocess.run(["python3", "-c", patch], check=True)
    assert photo.read_bytes() == patched

    scope = {}
    exec(compile(patched, str(photo), "exec"), scope)  # noqa: S102

    class ReadCounter(BytesIO):
        count = 0

        def read(self, size: int = -1) -> bytes:
            data = super().read(size)
            self.count += len(data)
            return data

    xmp = b"<x:xmpmeta>sample</x:xmpmeta>"
    offsets = {
        "early": 128,
        "late": 65536 + 1,
        "boundary": 65536 - len(xmp) + 5,
        "closing-delimiter": 65536 - len(xmp) + 1,
    }
    prefix = b"x" * offsets.get(placement, 0)
    content = prefix + (b"" if placement == "missing" else xmp) + b"x" * 100000
    stream = ReadCounter(content)
    assert scope["ODM_Photo"]().get_xmp(stream) == (b"" if placement == "missing" else xmp)
    assert stream.count == (65536 if placement == "early" else 65536 + len(content))
    assert stream.tell() == len(content)


def test_hash_manifest_rejects_source_and_cache_changes(tmp_path: Path) -> None:
    """Reject changed source bytes and metadata caches after manifest creation."""
    images = tmp_path / "images"
    images.mkdir()
    (images / "one.JPG").write_bytes(b"source-one")
    (images / "two.JPG").write_bytes(b"source-two")
    (tmp_path / "images.json").write_text(
        json.dumps(
            [
                {"filename": "one.JPG", "pitch": 0},
                {"filename": "two.JPG", "pitch": 10},
            ]
        )
    )

    subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        check=True,
    )
    check = verify_metadata_script(str(tmp_path), asset_class="drone_rgb_image")
    subprocess.run(["bash", "-ec", check], check=True)
    family_review = json.loads((tmp_path / "odm-input-family-review.json").read_text())
    assert family_review["multispectral_processing_status"] == "not_applicable"

    (images / "one.JPG").write_bytes(b"changed-one")
    source_failure = subprocess.run(["bash", "-ec", check], capture_output=True, text=True)
    assert source_failure.returncode != 0
    assert "source bytes changed" in source_failure.stderr

    (images / "one.JPG").write_bytes(b"source-one")
    (tmp_path / "images.json").write_text("[]")
    cache_failure = subprocess.run(["bash", "-ec", check], capture_output=True, text=True)
    assert cache_failure.returncode != 0
    assert "metadata cache changed" in cache_failure.stderr


def test_hash_manifest_logs_progress_and_keeps_path_order(tmp_path: Path) -> None:
    """Log the start, each 100th file, and the last file, and keep rows in path order."""
    images = tmp_path / "images"
    (images / "sub").mkdir(parents=True)
    names = [
        f"sub/{index:03d}.JPG" if index % 2 else f"{index:03d}.JPG" for index in range(250)
    ]
    for index, name in enumerate(names):
        (images / name).write_bytes(f"source-{index}".encode() * (index + 1))
    (tmp_path / "images.json").write_text(
        json.dumps([{"filename": Path(name).name, "pitch": 0} for name in names])
    )

    result = subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    counts = re.findall(r"Source files hashed with SHA-256: (\d+) of 250", result.stderr)
    assert counts == ["0", "100", "200", "250"]
    expected = [
        [
            path.relative_to(images).as_posix(),
            path.stat().st_size,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        ]
        for path in sorted(images.rglob("*"))
        if path.is_file()
    ]
    manifest = json.loads((tmp_path / SOURCE_MANIFEST_NAME).read_text())
    assert manifest["files"] == expected


@pytest.mark.parametrize("asset_class", ["drone_rgb_image", "drone_multispectral"])
@pytest.mark.parametrize("flag", [50, 34, 0])
def test_sources_record_rtk_status_and_old_corrections_without_review_hold(
    tmp_path: Path, asset_class: str, flag: int
) -> None:
    """Both native preflights retain RTK status and ages without holding sources."""

    images = tmp_path / "images"
    images.mkdir()
    names = (
        ["one_D.JPG"]
        if asset_class == "drone_rgb_image"
        else [f"one_{band}.TIF" for band in ("Green", "Red", "RedEdge", "NIR")]
    )
    xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/" '
        b'xmlns:drone-dji="http://www.dji.com/drone-dji/1.0/">'
        + f'<description drone-dji:RtkFlag="{flag}" drone-dji:RtkDiffAge="64.4"/>'.encode()
        + b"</x:xmpmeta>"
    )
    for name in names:
        (images / name).write_bytes(b"image-header" + xmp)
    (tmp_path / "images.json").write_text(
        json.dumps(
            [
                {
                    "filename": name,
                    "pitch": 0,
                    "capture_uuid": "one",
                    "band_name": name.removeprefix("one_").removesuffix(".TIF"),
                }
                for name in names
            ]
        )
    )

    subprocess.run(
        ["bash", "-ec", metadata_manifest_script(str(tmp_path), asset_class=asset_class)],
        check=True,
    )
    subprocess.run(
        ["bash", "-ec", verify_metadata_script(str(tmp_path), asset_class=asset_class)],
        check=True,
    )

    summary = json.loads((tmp_path / "odm-source-rtk-summary.json").read_text())
    assert summary["position_review_required"] is False
    assert summary["solution_counts"] == {
        "fixed": len(names) * (flag == 50),
        "float": len(names) * (flag == 34),
        "unknown": len(names) * (flag not in (34, 50)),
    }
    assert summary["correction_age_seconds"] == {
        "known_count": len(names),
        "unknown_count": 0,
        "above_10_count": len(names),
        "min": 64.4,
        "max": 64.4,
    }


def test_rgb_source_rtk_summary_binds_to_verified_image_inventory(tmp_path: Path) -> None:
    """Native XMP solution and age values come from the selected source images."""

    images = tmp_path / "images"
    images.mkdir()
    xmp = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/" '
        b'xmlns:drone-dji="http://www.dji.com/drone-dji/1.0/" '
        b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:RDF><rdf:Description drone-dji:RtkFlag="50" '
        b'drone-dji:RtkDiffAge="2.4"/></rdf:RDF></x:xmpmeta>'
    )
    (images / "one_D.JPG").write_bytes(b"jpeg-header" + xmp + b"pixels")
    (images / "two_D.JPG").write_bytes(b"no-xmp")
    (tmp_path / "images.json").write_text(
        json.dumps(
            [
                {"filename": "one_D.JPG", "pitch": 0},
                {"filename": "two_D.JPG", "pitch": 0},
            ]
        )
    )

    subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        check=True,
    )

    summary_path = tmp_path / "odm-source-rtk-summary.json"
    summary = json.loads(summary_path.read_text())
    manifest_path = tmp_path / "odm-metadata-source-sha256.json"
    manifest = json.loads(manifest_path.read_text())
    assert summary["photo_count"] == 2
    assert summary["xmp_header_count"] == 1
    assert summary["rtk_flag_counts"] == {"50": 1}
    assert summary["solution_counts"] == {"fixed": 1, "float": 0, "unknown": 1}
    assert summary["position_review_required"] is False
    assert summary["correction_age_seconds"] == {
        "known_count": 1,
        "unknown_count": 1,
        "above_10_count": 0,
        "min": 2.4,
        "max": 2.4,
    }
    assert (
        manifest["rtk_summary_sha256"] == hashlib.sha256(summary_path.read_bytes()).hexdigest()
    )
    prefix = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/example"
    summary_uri = prefix + "/derivatives/odm/odm-source-rtk-summary.json"
    manifest_uri = prefix + "/derivatives/odm/odm-metadata-source-sha256.json"
    artifacts = {
        summary_uri: summary_path.read_bytes(),
        manifest_uri: manifest_path.read_bytes(),
    }
    plan = {
        "orthomosaic_products": [
            {
                "storage_uri": prefix + "/odm_orthophoto.cog.tif",
                "source_asset_class": "drone_rgb_image",
                "processing_metadata": {"absolute_accuracy_status": "unverified"},
            }
        ]
    }
    bound = bind_published_rtk_summary(plan, bytes_loader=artifacts.__getitem__)
    evidence = bound["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"]
    assert evidence["solution_counts"] == {"fixed": 1, "float": 0, "unknown": 1}
    assert evidence["evidence_uri"] == summary_uri
    assert (
        evidence["source_manifest_sha256"]
        == hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    )
    bound_product = bound["orthomosaic_products"][0]
    assert position_review_hold_reason({}, bound_product) == ""
    position_review = {
        "status": "approved_for_visual_publication",
        "intended_use": "visual",
        "position_conflict_observed": False,
        "source_manifest_sha256": evidence["source_manifest_sha256"],
        "reviewed_by": "operator@example.test",
        "reviewed_at": "2026-09-27T12:00:00Z",
        "note": "Source positions match the reviewed block and row geometry.",
    }
    assert (
        position_review_hold_reason({"position_review": position_review}, bound_product) == ""
    )
    assert (
        position_review_hold_reason(
            {"position_review": {**position_review, "source_manifest_sha256": "0" * 64}},
            bound_product,
        )
        == ""
    )
    assert (
        position_review_hold_reason(
            {"position_review": {**position_review, "position_conflict_observed": True}},
            bound_product,
        )
        == "source_position_conflict_hold"
    )
    assert "source_rtk_summary" not in plan["orthomosaic_products"][0]["processing_metadata"]
    artifacts[summary_uri] = b"{}"
    with pytest.raises(SourceRtkSummaryError, match="does not match"):
        bind_published_rtk_summary(plan, bytes_loader=artifacts.__getitem__)
    invalid_summary = {**summary, "solution_counts": {"fixed": 2, "float": 0, "unknown": 0}}
    artifacts[summary_uri] = json.dumps(invalid_summary).encode()
    artifacts[manifest_uri] = json.dumps(
        {
            **manifest,
            "rtk_summary_sha256": hashlib.sha256(artifacts[summary_uri]).hexdigest(),
        }
    ).encode()
    with pytest.raises(SourceRtkSummaryError, match="invalid counts"):
        bind_published_rtk_summary(plan, bytes_loader=artifacts.__getitem__)
    subprocess.run(
        ["bash", "-ec", verify_metadata_script(str(tmp_path), asset_class="drone_rgb_image")],
        check=True,
    )
    summary_path.write_text("{}")
    result = subprocess.run(
        ["bash", "-ec", verify_metadata_script(str(tmp_path), asset_class="drone_rgb_image")],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "RTK summary changed" in result.stderr


@pytest.mark.parametrize(
    "second_pitch, expected",
    [(23, "1 non-nadir photos"), (None, "1 unknown pitch")],
)
def test_metadata_preflight_holds_whole_set_with_oblique_or_unknown_pitch(
    tmp_path: Path, second_pitch: int | None, expected: str
) -> None:
    """Hold the entire source set when a photo has oblique or unknown pitch."""
    images = tmp_path / "images"
    images.mkdir()
    (images / "nadir.JPG").write_bytes(b"nadir")
    (images / "other.JPG").write_bytes(b"other")
    (tmp_path / "images.json").write_text(
        json.dumps(
            [
                {"filename": "nadir.JPG", "pitch": 0},
                {"filename": "other.JPG", "pitch": second_pitch},
            ]
        )
    )

    preflight = subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        capture_output=True,
        text=True,
    )
    assert preflight.returncode != 0
    assert expected in preflight.stderr
    review = json.loads((tmp_path / "odm-orientation-review.json").read_text())
    assert review["photos"] == 2
    assert review["unknown_pitch"] == (["other.JPG"] if second_pitch is None else [])
    assert review["non_nadir"] == ([["other.JPG", 23]] if second_pitch is not None else [])
    admission = subprocess.run(
        ["bash", "-ec", verify_metadata_script(str(tmp_path), asset_class="drone_rgb_image")],
        capture_output=True,
        text=True,
    )
    assert admission.returncode != 0
    assert expected in admission.stderr


def _orientation_run(
    tmp_path: Path, second_pitch: int | None
) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
    """Run the preflight and the admission of an entry that admits oblique photos."""
    images = tmp_path / "images"
    images.mkdir()
    (images / "nadir.JPG").write_bytes(b"nadir")
    (images / "other.JPG").write_bytes(b"other")
    (tmp_path / "images.json").write_text(
        json.dumps(
            [
                {"filename": "nadir.JPG", "pitch": 0},
                {"filename": "other.JPG", "pitch": second_pitch},
            ]
        )
    )
    scripts = (
        metadata_manifest_script(
            str(tmp_path), asset_class="drone_rgb_image", allow_oblique=True
        ),
        verify_metadata_script(
            str(tmp_path), asset_class="drone_rgb_image", allow_oblique=True
        ),
    )
    preflight, admission = (
        subprocess.run(["bash", "-ec", script], capture_output=True, text=True)
        for script in scripts
    )
    return preflight, admission


def test_an_entry_that_allows_oblique_photos_records_them_and_continues(
    tmp_path: Path,
) -> None:
    """The review lists each oblique photo and marks the entry, and the set goes on."""
    preflight, admission = _orientation_run(tmp_path, 23)
    assert preflight.returncode == 0, preflight.stderr
    assert admission.returncode == 0, admission.stderr
    review = json.loads((tmp_path / "odm-orientation-review.json").read_text())
    assert review["non_nadir"] == [["other.JPG", 23]]
    assert review["allow_oblique"] is True


def test_an_entry_that_allows_oblique_photos_still_holds_unknown_pitch(
    tmp_path: Path,
) -> None:
    """A photo with no pitch holds the set whatever the entry admits."""
    preflight, _ = _orientation_run(tmp_path, None)
    assert preflight.returncode != 0
    assert "1 unknown pitch" in preflight.stderr


@pytest.mark.parametrize("value", ["true", 1, None])
def test_allow_oblique_must_be_true_or_false(value: object) -> None:
    """Only a JSON boolean admits oblique photos."""
    with pytest.raises(ValueError, match="allow_oblique must be true or false"):
        oblique_allowed({"allow_oblique": value})


def test_an_entry_admits_oblique_photos_unless_it_says_false() -> None:
    """Production takes oblique sets by default, and ``false`` still holds one."""
    assert oblique_allowed({}) is True
    assert oblique_allowed({"allow_oblique": True}) is True
    assert oblique_allowed({"allow_oblique": False}) is False


def test_metadata_preflight_rejects_an_unparsed_source_image(tmp_path: Path) -> None:
    """Reject incomplete parsed image inventories during preflight and admission."""
    images = tmp_path / "images"
    images.mkdir()
    (images / "one.JPG").write_bytes(b"one")
    (images / "two.JPG").write_bytes(b"two")
    cache = tmp_path / "images.json"
    cache.write_text(json.dumps([{"filename": "one.JPG", "pitch": 0}]))

    preflight = subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        capture_output=True,
        text=True,
    )
    assert preflight.returncode != 0
    assert "image inventory does not match" in preflight.stderr

    cache.write_text(
        json.dumps(
            [
                {"filename": "one.JPG", "pitch": 0},
                {"filename": "two.JPG", "pitch": 0},
            ]
        )
    )
    subprocess.run(
        [
            "bash",
            "-ec",
            metadata_manifest_script(str(tmp_path), asset_class="drone_rgb_image"),
        ],
        check=True,
    )
    cache.write_text(json.dumps([{"filename": "one.JPG", "pitch": 0}]))
    manifest_path = tmp_path / "odm-metadata-source-sha256.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["photos"] = 1
    manifest["cache_sha256"] = hashlib.sha256(cache.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    admission = subprocess.run(
        ["bash", "-ec", verify_metadata_script(str(tmp_path), asset_class="drone_rgb_image")],
        capture_output=True,
        text=True,
    )
    assert admission.returncode != 0
    assert "image inventory does not match" in admission.stderr
