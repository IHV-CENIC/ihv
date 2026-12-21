"""Exercise resumed review imports with real packed arrays and CVAT mask codecs."""

import hashlib
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import zstandard as zstd
from botocore.exceptions import ClientError
from cvat_sdk.masks import decode_mask, encode_mask
from vision.cvat.semantic_launcher import candidates, postprocess, review_tasks
from vision.cvat.semantic_launcher.contracts import GPU_LABELS, output_prefix
from vision.cvat.vineyard_labels import SEMANTIC_LABELS


@pytest.mark.parametrize("corrupt_existing", [False, True])
def test_resumed_import_checks_pixels_before_sealing(monkeypatch, corrupt_existing):
    """Create only missing masks and keep a corrupt retained task unsealed."""
    monkeypatch.setattr(candidates, "HEIGHT", 1)
    monkeypatch.setattr(candidates, "WIDTH", 8)
    monkeypatch.setattr(candidates, "PACKED_WIDTH", 1)
    spec = {
        "id": "a" * 20,
        "revision": "revision-1",
        "source": {"key": "IHV/SORTED/capture.insv", "etag": '"source"'},
    }
    prefix = output_prefix(spec["id"])
    objects = {}
    for label in (*GPU_LABELS, "dirt"):
        values = [255, 240] if label == "canopy" else [15, 0] if label == "sky" else [0, 0]
        raw = BytesIO()
        np.save(raw, np.array(values, dtype=np.uint8).reshape(2, 1))
        payload = zstd.ZstdCompressor().compress(raw.getvalue())
        marker_key = candidates.marker_key(prefix, 0, 0, label)
        data_key = marker_key.removesuffix(".json") + ".packed.npy.zst"
        objects[data_key] = payload
        marker = {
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
            "algorithm": "bare-soil-minus-ground-cover-v1",
        }
        objects[marker_key] = json.dumps(marker).encode()

    def media(key, **fields):
        """Bind independent local media bytes to their expected manifest identity."""
        objects[key] = b"retained-media"
        return {
            "key": key,
            "bytes": 14,
            "sha256": hashlib.sha256(objects[key]).hexdigest(),
            **fields,
        }

    samples = [media(f"frame{n}.png", image_number=n + 1, frame=n) for n in range(2)]
    entry = {
        "frames": 2,
        "source_video_ordinal": 0,
        "segments": [{"frames": 2, "media": media("video"), "samples": samples}],
    }
    objects[f"{prefix}/manifest.json"] = json.dumps(
        {"source": spec["source"], "streams": [entry]}
    ).encode()
    writes = []

    class Body(BytesIO):
        """Supply the streaming read interface used for exact media verification."""

        def iter_chunks(self, chunk_size):
            """Yield bounded retained bytes in source order."""
            while block := self.read(chunk_size):
                yield block

    class S3:
        """Replace only remote object storage while retaining actual candidate parsing."""

        def get_object(self, *, Bucket, Key):
            """Return a retained body or the real missing-object exception shape."""
            if Key not in objects:
                raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
            return {"Body": Body(objects[Key])}

        def head_object(self, *, Bucket, Key):
            """Return the exact compressed object length."""
            return {"ContentLength": len(objects[Key])}

        def download_file(self, bucket, key, path):
            """Materialize retained bytes for the real checksum and memory-map readers."""
            Path(path).write_bytes(objects[key])

        def put_object(self, *, Bucket, Key, Body, **kwargs):
            """Retain publication order and exact JSON bytes."""
            writes.append(Key)
            objects[Key] = Body

    ids = {label: number for number, label in enumerate(SEMANTIC_LABELS, 10)}
    full = np.ones((1, 8), dtype=bool)
    wrong = np.array([[True, False, False, False, False, False, False, False]])
    sky = np.array([[False, False, False, False, True, True, True, True]])
    shapes = [
        SimpleNamespace(
            frame=0,
            label_id=ids["canopy"],
            points=encode_mask(wrong if corrupt_existing else full),
        ),
        SimpleNamespace(frame=0, label_id=ids["sky"], points=encode_mask(sky)),
    ]
    batches = []

    class Task:
        """Expose the CVAT task boundary and retain actual SDK annotation request objects."""

        id, size = 42, 2
        name = f"sam3-dense-{spec['id']}-stream0-review"

        def get_meta(self):
            """Expose the independently supplied ordered review frame names."""
            return SimpleNamespace(
                frames=[SimpleNamespace(name=f"frame{n}.png") for n in range(2)]
            )

        def get_annotations(self):
            """Return current retained annotations before or after a patch."""
            return SimpleNamespace(shapes=shapes)

        def update_annotations(self, data, *, action):
            """Require complete verification before accepting an annotation batch."""
            assert f"{prefix}/verified.json" in objects
            batches.append((data, action))
            shapes.extend(data.shapes)

    task = Task()

    class Client:
        """Supply only the external CVAT SDK task and label operations."""

        tasks = SimpleNamespace(list=lambda: [task], retrieve=lambda identity: task)
        api_client = SimpleNamespace(
            labels_api=SimpleNamespace(
                list=lambda **kwargs: (
                    SimpleNamespace(
                        results=[
                            SimpleNamespace(name=name, id=identifier)
                            for name, identifier in ids.items()
                        ]
                    ),
                    None,
                )
            )
        )

        def __enter__(self):
            """Open the local SDK adapter."""
            return self

        def __exit__(self, *_args):
            """Leave retained task state available for assertions."""

    monkeypatch.setenv("RUN_SPEC_JSON", json.dumps(spec))
    monkeypatch.setattr(postprocess, "s3_client", S3)
    monkeypatch.setattr(review_tasks, "cvat_client", Client)
    if corrupt_existing:
        with pytest.raises(ValueError, match="CVAT pixel readback mismatch"):
            postprocess.import_review()
        assert f"{prefix}/stream0-import.json" not in objects
        assert f"{prefix}/result.json" not in objects
    else:
        postprocess.import_review()
        result = json.loads(objects[f"{prefix}/result.json"])
        assert result["tasks"][0]["added"] == 1
        assert result["tasks"][0]["annotations"] == 3
        assert result["tasks"][0]["sampled_pixel_readback"] == ["canopy", "sky"]
        assert writes[-2:] == [f"{prefix}/stream0-import.json", f"{prefix}/result.json"]
    assert len(batches) == 1
    assert len(batches[0][0].shapes) == 1
    shape = batches[0][0].shapes[0]
    assert (shape.frame, shape.label_id, shape.source) == (1, ids["canopy"], "auto")
    assert decode_mask(shape.points, image_width=8, image_height=1).tolist() == [
        [True, True, True, True, False, False, False, False]
    ]
