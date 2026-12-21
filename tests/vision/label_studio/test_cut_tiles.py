"""Check the tile stage that cuts S3 frames into JPEG tiles for Label Studio."""

from __future__ import annotations

import hashlib
import io
import json
from typing import Any

import pytest
from botocore.exceptions import ClientError
from PIL import Image, JpegImagePlugin

from vision.label_studio import cut_tiles

BUCKET = "ihv-cenic"
SOURCE = "IHV/SORTED/"
DEST = "IHV_UPLOAD/_dagster_artifacts/label-studio/tiles/"
FRAME = "IHV/SORTED/BLOCKS/B-North/2026-07-03/m3m/DJI_0062_D_point35.JPG"
MANIFEST = DEST + "_manifests/test.json"


class MemoryStore:
    """Hold S3 objects in a dict, and answer a missing key as S3 does."""

    def __init__(self, objects: dict[str, bytes]) -> None:
        """Start with the given objects of the test bucket."""
        self.objects = dict(objects)
        self.puts: list[str] = []

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return the size of an object, or raise the 404 error of S3."""
        assert Bucket == BUCKET
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key])}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return the body of an object."""
        assert Bucket == BUCKET
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        """Store an object and record its key."""
        assert Bucket == BUCKET and ContentType
        self.objects[Key] = Body
        self.puts.append(Key)


def _frame(width: int = 1500, height: int = 1100) -> bytes:
    """Return a JPEG frame with a gradient, saved at quality 80."""
    image = Image.linear_gradient("L").resize((width, height)).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


def test_a_frame_is_cut_into_tiles_with_the_frame_jpeg_tables() -> None:
    """Each tile lands under the frame folder once, with the frame's tables and sampling."""
    store = MemoryStore({FRAME: _frame()})
    manifest = cut_tiles.cut_frames(store, [cut_tiles.FrameSpec(FRAME)], bucket=BUCKET)

    folder = DEST + "BLOCKS/B-North/2026-07-03/m3m/"
    names = [
        "DJI_0062_D_point35_x0000_y0000.jpg",
        "DJI_0062_D_point35_x0476_y0000.jpg",
        "DJI_0062_D_point35_x0000_y0076.jpg",
        "DJI_0062_D_point35_x0476_y0076.jpg",
    ]
    assert store.puts == [folder + name for name in names]
    frame = Image.open(io.BytesIO(store.objects[FRAME]))
    assert isinstance(frame, JpegImagePlugin.JpegImageFile)
    for key in store.puts:
        tile = Image.open(io.BytesIO(store.objects[key]))
        assert isinstance(tile, JpegImagePlugin.JpegImageFile)
        assert tile.size == (1024, 1024)
        assert tile.quantization == frame.quantization
        assert JpegImagePlugin.get_sampling(tile) == JpegImagePlugin.get_sampling(frame)
    entry = manifest["frames"][0]
    assert (entry["width"], entry["height"], len(entry["tiles"])) == (1500, 1100, 4)
    first = entry["tiles"][0]
    assert first["uri"] == "s3://tiles/BLOCKS/B-North/2026-07-03/m3m/" + names[0]
    assert first["sha256"] == hashlib.sha256(store.objects[folder + names[0]]).hexdigest()
    assert (manifest["written"], manifest["skipped"]) == (4, 0)


def test_an_existing_tile_key_is_kept_and_counted_as_skipped() -> None:
    """The stage never overwrites an object, and the manifest says which tiles existed."""
    folder = DEST + "BLOCKS/B-North/2026-07-03/m3m/"
    kept = folder + "DJI_0062_D_point35_x0476_y0000.jpg"
    store = MemoryStore({FRAME: _frame(), kept: b"earlier tile"})
    manifest = cut_tiles.cut_frames(store, [cut_tiles.FrameSpec(FRAME)], bucket=BUCKET)

    assert store.objects[kept] == b"earlier tile"
    assert kept not in store.puts
    assert (manifest["written"], manifest["skipped"]) == (3, 1)
    assert [tile["existed"] for tile in manifest["frames"][0]["tiles"]] == [
        False,
        True,
        False,
        False,
    ]


def test_a_region_is_cut_into_sub_tiles_named_by_their_frame_offset() -> None:
    """A 1,024 px region with 512 px tiles and 128 px overlap gives 9 sub-tiles."""
    store = MemoryStore({FRAME: _frame()})
    manifest = cut_tiles.cut_frames(
        store,
        [cut_tiles.FrameSpec(FRAME, region=(476, 76, 1024, 1024))],
        bucket=BUCKET,
        dest_prefix=DEST + "_test-512/",
        uri_prefix="s3://tiles/_test-512/",
        size=512,
        overlap=128,
    )

    offsets = [(tile["x"], tile["y"]) for tile in manifest["frames"][0]["tiles"]]
    assert offsets == [(x, y) for y in (76, 460, 588) for x in (476, 860, 988)]
    assert store.puts[0].endswith(
        "_test-512/BLOCKS/B-North/2026-07-03/m3m/DJI_0062_D_point35_x0476_y0076.jpg"
    )
    assert Image.open(io.BytesIO(store.objects[store.puts[-1]])).size == (512, 512)
    assert manifest["frames"][0]["region"] == [476, 76, 1024, 1024]


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (cut_tiles.FrameSpec("IHV_UPLOAD/other/frame.JPG"), "outside the source prefix"),
        (cut_tiles.FrameSpec(FRAME, region=(1000, 0, 1024, 1024)), "outside the frame"),
    ],
)
def test_a_frame_outside_the_source_or_a_region_outside_the_frame_is_refused(
    spec: cut_tiles.FrameSpec, message: str
) -> None:
    """The stage cuts only source frames, and only regions that the frame holds."""
    store = MemoryStore({FRAME: _frame(), "IHV_UPLOAD/other/frame.JPG": _frame()})
    with pytest.raises(ValueError, match=message):
        cut_tiles.cut_frames(store, [spec], bucket=BUCKET)
    assert store.puts == []


def test_the_cli_reads_a_frame_list_and_writes_the_manifest_last(tmp_path, capsys) -> None:
    """The manifest follows the tiles, and the log has one line per frame and a summary."""
    frames = tmp_path / "frames.json"
    frames.write_text(json.dumps([FRAME]), encoding="utf-8")
    store = MemoryStore({FRAME: _frame()})

    assert (
        cut_tiles.main(["--frames-file", str(frames), "--manifest", MANIFEST], store=store)
        == 0
    )

    assert store.puts[-1] == MANIFEST and len(store.puts) == 5
    manifest = json.loads(store.objects[MANIFEST])
    assert (manifest["tile"], manifest["overlap"], manifest["written"]) == (1024, 256, 4)
    lines = capsys.readouterr().out.splitlines()
    assert [line.split(" ", 1)[0] for line in lines] == ["FRAME", "DONE"]


def test_the_cli_stops_before_any_write_when_the_manifest_exists(tmp_path) -> None:
    """An existing manifest means an earlier run owns the prefix, so nothing is written."""
    store = MemoryStore({FRAME: _frame(), MANIFEST: b"{}"})

    with pytest.raises(SystemExit, match="already exists"):
        cut_tiles.main([FRAME, "--manifest", MANIFEST], store=store)
    assert store.puts == []


def test_a_dry_run_writes_nothing_and_prints_the_manifest(capsys) -> None:
    """A dry run reads frames and prints tile hashes, so a new image can be checked safely."""
    store = MemoryStore({FRAME: _frame()})

    assert cut_tiles.main([FRAME, "--manifest", MANIFEST, "--dry-run"], store=store) == 0

    assert store.puts == []
    out = capsys.readouterr().out
    printed = json.loads(out.split("MANIFEST ", 1)[1].split("\nDONE ", 1)[0])
    assert len(printed["frames"][0]["tiles"]) == 4
    assert printed["written"] == 0


def test_a_frame_list_reads_keys_and_regions_and_refuses_a_bad_region(tmp_path) -> None:
    """A list entry is a key or an object with a key and a region of four integers."""
    good = tmp_path / "good.json"
    good.write_text(json.dumps([FRAME, {"key": FRAME, "region": [0, 0, 512, 512]}]))
    assert cut_tiles.read_frame_specs(good, ["IHV/SORTED/x.JPG"]) == [
        cut_tiles.FrameSpec(FRAME),
        cut_tiles.FrameSpec(FRAME, (0, 0, 512, 512)),
        cut_tiles.FrameSpec("IHV/SORTED/x.JPG"),
    ]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"key": FRAME, "region": [0, 0, 512]}]))
    with pytest.raises(ValueError, match="not four integers"):
        cut_tiles.read_frame_specs(bad, [])
