"""Protect source identities, stream selection and valid launcher paths."""

import pytest
from vision.cvat.semantic_launcher.contracts import (
    inspection_id,
    output_prefix,
    run_id,
    selected_streams,
    shards,
    validate_source_key,
)


def test_source_and_run_identity_is_stable_and_scoped():
    """Bind run identity to source bytes, selected streams and launcher revision."""
    key = "IHV/SORTED/BLOCKS/P/2026-07-24/i360/20260724_161356_001/clip.insv"
    source = inspection_id(key, '"etag"', 100)
    revision = "a" * 64
    same = run_id(source, selected_streams([1, 0], [0, 1]), revision)
    assert same == run_id(source, (0, 1), revision)
    assert same != run_id(source, (0,), revision)
    assert same != run_id(source, (0, 1), "b" * 64)
    assert same != run_id(inspection_id(key, '"changed"', 100), (0, 1), revision)
    assert output_prefix(same).startswith("_cvat/semantic/selfservice/runs/")
    assert shards([9, 3]) == [
        {"stream": 0, "start": 0, "end": 4},
        {"stream": 0, "start": 4, "end": 8},
        {"stream": 0, "start": 8, "end": 9},
        {"stream": 1, "start": 0, "end": 3},
    ]


@pytest.mark.parametrize(
    "key",
    [
        "_cvat/private.mp4",
        "IHV/SORTED/../private.mp4",
        "IHV/SORTED/folder//clip.mp4",
        "IHV_UPLOAD/_unsorted/clip.txt",
        "IHV_UPLOAD/_unsorted/clip.mp4\n",
    ],
)
def test_invalid_source_paths_are_rejected(key):
    """Reject private, traversing, malformed and unsupported source paths."""
    with pytest.raises(ValueError):
        validate_source_key(key)
