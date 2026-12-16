"""Compose a declared cohort of trained Splat tiles and publish only verified outputs."""

from __future__ import annotations

import copy
import gzip
import hashlib
import io
import json
import struct
from pathlib import Path

import numpy as np
import pytest

from ingestion.workflows.splat_cohort_composition import (
    compose_cohort,
    hold_tiles,
    publish_cohort,
    read_spz_header,
    tile_source,
)
from tests.ingestion.workflows.test_splat_composition import load, ply


def _request(tmp_path: Path) -> dict:
    return {
        "id": "pair-v1",
        "bounds": [-2, -1, 2, 1],
        "source_to_world": np.eye(4).tolist(),
        "output_root": str(tmp_path / "claim/compositions/pair-v1"),
        "s3_prefix": "IHV/DERIVED/SPLAT/TEST/pair",
        "coordinate_units": "metres",
        "steps_per_tile": 4000,
        "tiles": [
            {
                "id": "left",
                "work": str(_work(tmp_path / "left", [[-1, 0, 0], [0.5, 0, 0]])),
                "bounds": [-2, -1, 0, 1],
                "last_x": False,
                "last_y": True,
            },
            {
                "id": "right",
                "work": str(_work(tmp_path / "right", [[-0.5, 0, 0], [1, 0, 0]])),
                "bounds": [0, -1, 2, 1],
                "last_x": True,
                "last_y": True,
            },
        ],
        "uncovered_regions": [],
    }


def _work(work: Path, positions, *, step: int = 3999, parser: dict | None = None) -> Path:
    """Write one trained tile folder as the native trainer leaves it."""
    export = work / "exports/splat.ply"
    export.parent.mkdir(parents=True)
    ply(export, positions)
    data = export.read_bytes()
    result = {
        "actual_checkpoint_step": step,
        "exports": {
            "exports/splat.ply": {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        },
    }
    (work / "result.json").write_text(json.dumps(result))
    parsers = work / "outputs/tile/splatfacto/2026-11-18_000000"
    parsers.mkdir(parents=True)
    value = parser or {"transform": np.eye(4)[:3].tolist(), "scale": 1.0}
    (parsers / "dataparser_transforms.json").write_text(json.dumps(value))
    return work


def test_hold_tiles_moves_named_tiles_to_coverage_holds(tmp_path):
    """Move a held tile to the uncovered regions and keep the original request unchanged."""
    request = _request(tmp_path)
    before = copy.deepcopy(request)
    variant = hold_tiles(request, ["right"], "far_one_sided_cameras")
    assert request == before
    assert [tile["id"] for tile in variant["tiles"]] == ["left"]
    assert variant["uncovered_regions"] == [
        {"id": "hold-right", "bounds": [0, -1, 2, 1], "reason": "far_one_sided_cameras"}
    ]


def test_hold_tiles_rejects_an_unknown_tile(tmp_path):
    """Refuse to hold a tile that the request does not name."""
    with pytest.raises(ValueError, match="x009-y009"):
        hold_tiles(_request(tmp_path), ["x009-y009"], "far_one_sided_cameras")


def test_tile_source_maps_the_trainer_frame_to_the_world(tmp_path):
    """Map the trainer frame to the world, and record the export path, hash, and size."""
    rotation = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    parser = {"transform": np.hstack([rotation, [[1.0], [2.0], [3.0]]]).tolist(), "scale": 0.5}
    work = _work(tmp_path / "tile", [[0, 0, 0]], parser=parser)
    world = np.diag([2.0, 2.0, 2.0, 1.0])
    source = tile_source(work, world, steps=4000)
    trainer = np.eye(4)
    trainer[:3, :] = np.asarray(parser["transform"]) * parser["scale"]
    np.testing.assert_allclose(source["transform"], world @ np.linalg.inv(trainer))
    data = (work / "exports/splat.ply").read_bytes()
    assert source["export"] == work / "exports/splat.ply"
    assert source["sha256"] == hashlib.sha256(data).hexdigest()
    assert source["bytes"] == len(data)


def test_tile_source_rejects_an_unfinished_checkpoint(tmp_path):
    """Refuse a tile whose last checkpoint is below the requested step count."""
    work = _work(tmp_path / "tile", [[0, 0, 0]], step=2999)
    with pytest.raises(ValueError, match="2999"):
        tile_source(work, np.eye(4), steps=4000)


def test_tile_source_rejects_two_trainer_frames(tmp_path):
    """Refuse a tile work folder that holds two trainer frames."""
    work = _work(tmp_path / "tile", [[0, 0, 0]])
    extra = work / "outputs/tile/splatfacto/2026-11-19_000000"
    extra.mkdir(parents=True)
    (extra / "dataparser_transforms.json").write_text("{}")
    with pytest.raises(ValueError, match="one trainer frame"):
        tile_source(work, np.eye(4), steps=4000)


def test_cohort_composes_each_core_once_and_keeps_the_sources(tmp_path):
    """Compose each tile core once and leave the source exports unchanged."""
    request = _request(tmp_path)
    sources = [Path(tile["work"]) / "exports/splat.ply" for tile in request["tiles"]]
    originals = [path.read_bytes() for path in sources]
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    rows = load(composed)
    assert sorted(rows["x"].tolist()) == [-1.0, 1.0]
    assert proof["gaussians"] == 2
    assert [tile["id"] for tile in proof["tiles"]] == ["left", "right"]
    assert [row["id"] for row in proof["source_artifacts"]] == ["left", "right"]
    assert [path.read_bytes() for path in sources] == originals
    resources = proof["resources"]
    fields = {"cpu_budget", "measured_cpu_parallelism", "memory", "peak_rss_kib"}
    assert fields <= set(resources)
    assert resources["cpu_seconds"] > 0


def test_cohort_passes_its_size_cap_to_the_compositor(tmp_path):
    """Give the request's size cap to the compositor and report it in the proof."""
    request = {**_request(tmp_path), "maximum_standard_deviation": 2.0}
    proof, _ = compose_cohort(request, tmp_path / "scratch")
    assert proof["maximum_standard_deviation"] == 2.0
    assert [tile["oversized"] for tile in proof["tiles"]] == [0, 0]


def test_held_tile_leaves_its_core_empty(tmp_path):
    """Leave a held tile's core empty and report its area as uncovered."""
    request = hold_tiles(_request(tmp_path), ["right"], "far_one_sided_cameras")
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    assert load(composed)["x"].tolist() == [-1.0]
    assert proof["coverage"]["uncovered_regions"][0]["id"] == "hold-right"
    assert proof["coverage"]["uncovered_xy_area"] == 4.0


class _Store:
    """Keep uploaded objects in memory and answer the S3 calls that the publisher makes."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, dict]] = {}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            error = Exception("missing")
            error.response = {"Error": {"Code": "404"}}
            raise error
        body, metadata = self.objects[Key]
        return {"ContentLength": len(body), "Metadata": metadata}

    def upload_file(self, Filename, Bucket, Key, ExtraArgs, Config):
        self.objects[Key] = (Path(Filename).read_bytes(), ExtraArgs["Metadata"])

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key][0])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = (Body, {})


def test_publish_writes_the_claim_copy_and_reads_back_the_object(tmp_path):
    """Write the claim copy, upload the object, and record the read-back result."""
    request = _request(tmp_path)
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    store = _Store()
    result = publish_cohort(request, proof, composed, store, bucket="ihv-cenic")
    claim = Path(request["output_root"])
    stitched = claim / ("stitched-" + proof["sha256"][:16] + ".ply")
    assert stitched.read_bytes() == composed.read_bytes()
    key = "IHV/DERIVED/SPLAT/TEST/pair/pair-v1/" + stitched.name
    assert store.objects[key][0] == composed.read_bytes()
    assert result["s3"] == {
        "bucket": "ihv-cenic",
        "key": key,
        "sha256": proof["sha256"],
        "bytes": proof["bytes"],
        "full_readback_verified": True,
    }
    assert json.loads((claim / "result.json").read_text())["s3"]["key"] == key
    assert json.loads(store.objects[key + ".json"][0])["request_id"] == "pair-v1"


def test_publish_refuses_an_existing_object_with_another_hash(tmp_path):
    """Refuse to replace an existing object that has a different hash."""
    request = _request(tmp_path)
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    store = _Store()
    key = "IHV/DERIVED/SPLAT/TEST/pair/pair-v1/stitched-" + proof["sha256"][:16] + ".ply"
    store.objects[key] = (b"other", {"sha256": "0" * 64})
    with pytest.raises(ValueError, match="differs"):
        publish_cohort(request, proof, composed, store, bucket="ihv-cenic")


def test_publish_adds_an_spz_copy_when_the_request_names_a_version(tmp_path):
    """Write an SPZ copy beside the PLY on the claim and in S3, each under its own hash."""
    request = {**_request(tmp_path), "spz_version": 3}
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    store = _Store()
    result = publish_cohort(request, proof, composed, store, bucket="ihv-cenic")
    spz = result["spz"]
    claim = Path(request["output_root"]) / ("stitched-" + spz["sha256"][:16] + ".spz")
    data = claim.read_bytes()
    assert spz["sha256"] == hashlib.sha256(data).hexdigest()
    assert spz["bytes"] == len(data)
    assert spz["path"] == str(claim)
    assert spz["source_sha256"] == proof["sha256"]
    assert read_spz_header(claim) == {"version": 3, "gaussians": 2, "sh_degree": 3}
    key = "IHV/DERIVED/SPLAT/TEST/pair/pair-v1/" + claim.name
    metadata = {"sha256": spz["sha256"], "source-sha256": proof["sha256"]}
    assert store.objects[key] == (data, metadata)
    assert spz["s3"] == {
        "bucket": "ihv-cenic",
        "key": key,
        "sha256": spz["sha256"],
        "bytes": len(data),
        "full_readback_verified": True,
    }
    saved = json.loads((Path(request["output_root"]) / "result.json").read_text())
    assert saved["spz"] == spz
    assert result["s3"]["key"].endswith(".ply")


def test_publish_writes_no_spz_copy_without_a_version(tmp_path):
    """Publish only the PLY when the request names no SPZ version."""
    request = _request(tmp_path)
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    store = _Store()
    result = publish_cohort(request, proof, composed, store, bucket="ihv-cenic")
    assert "spz" not in result
    assert not list(Path(request["output_root"]).glob("*.spz"))
    assert not [key for key in store.objects if key.endswith(".spz")]


@pytest.mark.parametrize("version", [2, 4, "3", True])
def test_publish_refuses_an_unknown_spz_version_before_it_writes(tmp_path, version):
    """Refuse an SPZ version that the pinned writer cannot make, before any write."""
    request = {**_request(tmp_path), "spz_version": version}
    proof, composed = compose_cohort(request, tmp_path / "scratch")
    store = _Store()
    with pytest.raises(ValueError, match="SPZ version"):
        publish_cohort(request, proof, composed, store, bucket="ihv-cenic")
    assert not Path(request["output_root"]).exists()
    assert store.objects == {}


def test_read_spz_header_refuses_another_file(tmp_path):
    """Refuse a gzip file whose header does not start with the SPZ magic number."""
    path = tmp_path / "other.spz"
    path.write_bytes(gzip.compress(struct.pack("<IIIBBBB", 0x12345678, 3, 2, 3, 12, 0, 0)))
    with pytest.raises(ValueError, match="SPZ"):
        read_spz_header(path)
