"""Protect packed candidate checks and dirt publication without live S3 calls."""

import json
from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pytest
import zstandard as zstd
from botocore.exceptions import ClientError
from vision.cvat.semantic_launcher import candidates, storage


def test_preimport_verifier_rejects_invalid_mask_array(monkeypatch, tmp_path):
    """Reject malformed arrays before CVAT imports can begin."""
    malformed = tmp_path / "mask.npy"
    np.save(malformed, np.zeros((1, 1), dtype=np.uint8))
    compressed = zstd.ZstdCompressor().compress(malformed.read_bytes())

    def marker(_s3, _prefix, _stream, _segment, _label, _frames, *, download):
        download.write_bytes(compressed)
        return {"algorithm": "bare-soil-minus-ground-cover-v1"}

    monkeypatch.setattr(candidates, "checked_marker", marker)
    monkeypatch.setattr(candidates, "check_s3_object", lambda *_args: None)
    manifest = {
        "streams": [
            {
                "frames": 1,
                "source_video_ordinal": 0,
                "segments": [{"frames": 1, "media": {}, "samples": []}],
            }
        ]
    }
    with pytest.raises(ValueError, match="invalid packed mask array"):
        candidates.verify_all(object(), manifest, "prefix")


@pytest.fixture
def candidate_store(monkeypatch):
    """Provide exact marker records and compressed arrays through a local S3 fake."""
    monkeypatch.setattr(candidates, "HEIGHT", 1)
    monkeypatch.setattr(candidates, "WIDTH", 8)
    monkeypatch.setattr(candidates, "PACKED_WIDTH", 1)
    arrays = {"bare_soil": [255, 240], "ground_cover": [15, 128]}
    records, objects, writes = {}, {}, []
    for label, values in arrays.items():
        raw = BytesIO()
        np.save(raw, np.array(values, dtype=np.uint8).reshape(2, 1))
        payload = zstd.ZstdCompressor().compress(raw.getvalue())
        key = candidates.marker_key("run", 0, 0, label)
        data_key = key.removesuffix(".json") + ".packed.npy.zst"
        import hashlib

        objects[data_key] = payload
        records[key] = {
            "status": "complete",
            "review_status": "unreviewed_candidate",
            "stream": 0,
            "segment": 0,
            "label": label,
            "frames": 2,
            "height": 1,
            "width": 8,
            "shape": [2, 1],
            "dtype": "uint8",
            "bit_order": "big",
            "data_key": data_key,
            "data_bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
    records["run/manifest.json"] = {
        "streams": [{"segments": [{"frames": 2, "media": {"key": "video"}}]}]
    }

    def read(_s3, key):
        """Return a stored JSON record or the normal missing-key exception."""
        if key not in records:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return records[key]

    def download(_bucket, key, path):
        """Materialize the selected compressed bytes at the requested path."""
        from pathlib import Path

        Path(path).write_bytes(objects[key])

    def upload(path, _bucket, key):
        """Retain the uploaded bytes and their publication order."""
        from pathlib import Path

        objects[key] = Path(path).read_bytes()
        writes.append(("array", key))

    def write(_s3, key, marker):
        """Retain the published marker and its position after the array upload."""
        records[key] = marker
        writes.append(("marker", key))

    s3 = SimpleNamespace(
        head_object=lambda *, Bucket, Key: {"ContentLength": len(objects[Key])},
        download_file=download,
        upload_file=upload,
    )
    monkeypatch.setattr(candidates, "get_json", read)
    # The optional marker read goes through the storage owner, which uses this reader.
    monkeypatch.setattr(storage, "read_json", read)
    monkeypatch.setattr(candidates, "put_json", write)
    monkeypatch.setattr(candidates, "s3_client", lambda: s3)
    monkeypatch.setattr(candidates, "output_prefix", lambda _identifier: "run")
    monkeypatch.setenv("RUN_SPEC_JSON", json.dumps({"id": "run"}))
    monkeypatch.setenv("SEGMENT_COORD", "0:0")
    return s3, records, objects, writes


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "review_status",
        "stream",
        "segment",
        "label",
        "frames",
        "height",
        "width",
        "shape",
        "dtype",
        "bit_order",
        "data_key",
        "data_bytes",
        "sha256",
    ],
)
def test_marker_rejects_changed_identity_or_bytes(candidate_store, tmp_path, field):
    """Reject changed schema, object identity, byte length, or downloaded digest."""
    s3, records, _objects, _writes = candidate_store
    records[candidates.marker_key("run", 0, 0, "bare_soil")][field] = "changed"
    with pytest.raises(ValueError):
        candidates.checked_marker(s3, "run", 0, 0, "bare_soil", 2, download=tmp_path / "mask")


def test_marker_without_download_checks_length_only(candidate_store):
    """Preserve metadata-only verification when no download was requested."""
    s3, records, _objects, _writes = candidate_store
    marker = records[candidates.marker_key("run", 0, 0, "bare_soil")]
    marker["sha256"] = "unchecked"
    assert candidates.checked_marker(s3, "run", 0, 0, "bare_soil", 2) is marker


@pytest.mark.parametrize("reuse", [False, True])
def test_derive_dirt_preserves_bits_publication_and_reuse(candidate_store, reuse):
    """Publish exact dirt bits before the marker and reuse matching input identities."""
    _s3, records, objects, writes = candidate_store
    candidates.derive_dirt()
    key = candidates.marker_key("run", 0, 0, "dirt")
    marker = records[key]
    with zstd.ZstdDecompressor().stream_reader(BytesIO(objects[marker["data_key"]])) as reader:
        payload = reader.read()
    assert np.load(BytesIO(payload)).tolist() == [[240], [112]]
    assert marker["positive_frames"] == 2
    assert marker["source_video"] == "video"
    assert marker["inputs"] == {
        label: {
            "data_key": records[candidates.marker_key("run", 0, 0, label)]["data_key"],
            "sha256": records[candidates.marker_key("run", 0, 0, label)]["sha256"],
        }
        for label in ("bare_soil", "ground_cover")
    }
    assert writes == [("array", marker["data_key"]), ("marker", key)]
    if reuse:
        writes.clear()
        candidates.derive_dirt()
        assert writes == []


def test_verification_preserves_full_read_order_and_summary(candidate_store, monkeypatch):
    """Verify each segment's media and masks before its samples in manifest order."""
    s3, records, _objects, _writes = candidate_store
    candidates.derive_dirt()
    monkeypatch.setattr(candidates, "GPU_LABELS", ("bare_soil", "ground_cover"))
    entry = records["run/manifest.json"]["streams"][0]
    entry.update(frames=2, source_video_ordinal=3)
    entry["segments"][0]["samples"] = [{"key": "sample"}]
    reads = []
    original = candidates.checked_marker

    def marker(*args, **kwargs):
        """Record candidate verification while retaining actual downloads and checks."""
        reads.append(args[4])
        return original(*args, **kwargs)

    monkeypatch.setattr(candidates, "checked_marker", marker)
    monkeypatch.setattr(
        candidates, "check_s3_object", lambda _s3, record: reads.append(record["key"])
    )
    assert candidates.verify_all(s3, {"streams": [entry]}, "run") == {
        "streams": [
            {
                "stream": 0,
                "source_video_ordinal": 3,
                "frames": 2,
                "segments": 1,
                "verified_masks": 3,
            }
        ]
    }
    assert reads == ["video", "bare_soil", "ground_cover", "dirt", "sample"]
    entry["frames"] = 3
    with pytest.raises(ValueError, match="frame count mismatch"):
        candidates.verify_all(s3, {"streams": [entry]}, "run")
