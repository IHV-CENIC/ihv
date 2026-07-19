"""Tests for sorter set-reuse fingerprint compatibility."""

from __future__ import annotations

from scripts.ihv_sorter import set_reuse_fingerprints


def test_fingerprint_match_tolerates_one_sided_etag() -> None:
    """S3 ETags should not block reuse when local metadata only has size/path."""

    current = {
        "source": "I360",
        "mode": "i360-video-set",
        "media_files": ["I360/Camera01/VID_001.insv"],
        "entries": [
            {
                "path": "I360/Camera01/VID_001.insv",
                "type": "file",
                "size": 100,
                "modified": "2026-06-02T00:00:00Z",
                "etag": None,
            }
        ],
    }
    previous = {
        **current,
        "entries": [
            {
                **current["entries"][0],
                "modified": "2026-01-01T00:00:00Z",
                "etag": "abc123",
            }
        ],
    }

    assert set_reuse_fingerprints.set_inventory_fingerprints_match(
        current,
        previous,
    )
