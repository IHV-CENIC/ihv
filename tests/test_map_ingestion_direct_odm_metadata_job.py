"""Metadata preflight and source-byte admission checks for direct ODM."""

import hashlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.direct_odm_batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.direct_odm_batch_transitions import advance_execution_state
from ingestion.direct_odm_local_job import build_local_odm_job
from ingestion.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    metadata_manifest_script,
    odm_metadata_job_name,
    verify_metadata_script,
)
from ingestion.direct_odm_rtk_summary import (
    SourceRtkSummaryError,
    bind_published_rtk_summary,
    position_review_hold_reason,
)


def _entry() -> dict:
    return {
        "dataset_id": "rgb-example",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 2,
        "total_size": 2048,
        "workspace_mode": "node_local",
        "source_image_scope": "root_native_only",
    }


def test_metadata_job_uses_pinned_dataset_stage_before_large_resources() -> None:
    job = build_odm_metadata_job(_entry(), batch_id="test")
    pod = job["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == "docker.io/opendronemap/odm:3.6.2"
    assert container["resources"]["requests"]["cpu"] == "2"
    assert container["resources"]["requests"]["memory"] == "16Gi"
    assert "--end-with dataset" in container["args"][0]
    assert "odm-metadata-source-sha256.json" in container["args"][0]
    assert "odm-input-family-review.json" in container["args"][0]
    assert "odm-orientation-review.json" in container["args"][0]
    assert job["metadata"]["name"] == odm_metadata_job_name("rgb-example")
    assert "family" in job["metadata"]["name"]
    assert "rm -rf -- /workspace/odm-rgb-example/images" in container["args"][0]
    assert pod["volumes"][0]["persistentVolumeClaim"]["claimName"] == (
        "map-direct-odm-scratch"
    )
    assert (
        "--end-with dataset"
        not in build_local_odm_job(_entry(), batch_id="test", require_metadata=True)["spec"][
            "template"
        ]["spec"]["initContainers"][1]["args"][0]
    )


def test_hash_manifest_rejects_source_and_cache_changes(tmp_path: Path) -> None:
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


def test_metadata_preflight_rejects_an_unparsed_source_image(tmp_path: Path) -> None:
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


def _write_multispectral_photos(tmp_path: Path, families: dict[str, list[str]]) -> None:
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


def test_local_processor_waits_for_metadata_and_verifies_download(monkeypatch) -> None:
    monkeypatch.setattr(
        "ingestion.direct_odm_batch_transitions._public_asset_is_available",
        lambda _uri: False,
    )
    api = BatchApiDouble()
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)
    entry = _entry()
    execution = {"state": "queued"}
    product = {"public_asset_uri": "s3://missing"}

    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "odm_download_submitted"
    assert api.created[-1]["metadata"]["name"].startswith("map-download-")
    api.states[("ihv-cenic", execution["direct_odm_download_job_name"])] = "succeeded"
    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "odm_metadata_submitted"
    assert execution["odm_metadata_orientation_version"] == ORIENTATION_PREFLIGHT_VERSION
    assert api.created[-1]["metadata"]["name"].startswith("map-odm-metadata-")
    api.states[("ihv-cenic", execution["odm_metadata_job_name"])] = "succeeded"
    advance_execution_state(entry, execution, {}, product, context=context)
    assert execution["state"] == "local_odm_submitted"
    pod = api.created[-1]["spec"]["template"]["spec"]
    assert {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    } in pod["volumes"]
    download, process = pod["initContainers"]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert "verify" not in download["args"][0]  # check is inline Python, not a helper binary
    assert "ODM source bytes changed" in process["args"][0]
    assert "odm-source-rtk-summary.json" in process["args"][0]
    assert "ODM orientation ineligible" in process["args"][0]
    assert "ODM input families ineligible" in process["args"][0]


def test_old_metadata_job_cannot_admit_a_large_processor() -> None:
    api = BatchApiDouble()
    old_job = "map-odm-metadata-rgb-example"
    api.states[("ihv-cenic", old_job)] = "succeeded"
    execution = {"state": "odm_metadata_submitted", "odm_metadata_job_name": old_job}
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)

    advance_execution_state(_entry(), execution, {}, {}, context=context)

    assert execution["state"] == "failed"
    assert execution["reason"] == "odm_metadata_orientation_preflight_missing"
    assert api.created == []


def test_version_marker_cannot_admit_an_old_metadata_job() -> None:
    api = BatchApiDouble()
    old_job = "map-odm-metadata-rgb-example"
    api.states[("ihv-cenic", old_job)] = "succeeded"
    execution = {
        "state": "odm_metadata_submitted",
        "odm_metadata_job_name": old_job,
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    context = SimpleNamespace(batch_api=api, batch_id="test", submit=True)

    advance_execution_state(_entry(), execution, {}, {}, context=context)

    assert execution["state"] == "failed"
    assert execution["reason"] == "odm_metadata_orientation_preflight_missing"
    assert api.created == []
