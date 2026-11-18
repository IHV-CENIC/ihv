"""Validate stitched I360 output and write its metadata manifest.

Run with metadata directory, output path, dataset ID, and source paths as positional arguments.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from collections.abc import Sequence

from ingestion.media.i360_metadata_attachment_decoder import decode_i360_metadata_attachment
from common.io.file_hashes import sha256_file


def validate_stitched_output(
    metadata_dir: Path,
    output_path: Path,
    dataset_id: str,
    source_files: Sequence[str],
) -> None:
    """Check video geometry and attachment identity, then write the validation manifest.

    Args:
        metadata_dir: Directory containing ffprobe, attachment, and source-group evidence.
        output_path: Stitched MP4 whose digest and filename enter the manifest.
        dataset_id: Stable dataset identity from the planned job.
        source_files: Ordered input paths used for source-count validation and provenance.

    Raises:
        SystemExit: If video geometry or attachment source count is invalid.
        OSError: If input evidence or output files cannot be read or written.
    """

    ffprobe = json.loads((metadata_dir / "stabilized.ffprobe.json").read_text())
    videos = [s for s in ffprobe.get("streams", []) if s.get("codec_type") == "video"]
    if not videos:
        raise SystemExit("stitched output has no video stream")
    width = int(videos[0].get("width") or 0)
    height = int(videos[0].get("height") or 0)
    if width <= 0 or height <= 0 or width < height * 1.8:
        raise SystemExit(f"stitched output is not equirectangular-like: {width}x{height}")
    attachment = json.loads(
        (metadata_dir / "stabilized.telemetry-attachment.json").read_text()
    )
    source_metadata = decode_i360_metadata_attachment(attachment)
    if len(source_metadata) != len(source_files):
        raise SystemExit("I360 metadata attachment source count does not match inputs")
    attachment_summary = {
        key: value
        for key, value in attachment.items()
        if key not in {"payload", "native_stabilization"}
    }
    attachment_summary["native_stabilization"] = [
        {key: value for key, value in item.items() if key != "payload"}
        for item in attachment["native_stabilization"]
    ]
    digest = sha256_file(output_path)
    source_groups = []
    groups_file = metadata_dir / "source-groups.tsv"
    for line in groups_file.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) > 1:
            source_groups.append(
                {"segment": parts[0], "inputs": [Path(item).name for item in parts[1:]]}
            )
    manifest = {
        "dataset_id": dataset_id,
        "output": output_path.name,
        "projection": "equirectangular",
        "stabilization": "gyro",
        "metadata_policy": "attach_all_available_source_metadata_to_stitched_mp4",
        "metadata_attachment": attachment_summary,
        "segment_count": len(source_groups),
        "source_file_count": len(source_files),
        "source_files": [Path(item).name for item in source_files],
        "source_groups": source_groups,
        "sha256": digest,
        "status": "validated",
        "video_size": [width, height],
    }
    (metadata_dir / "stabilized.validation.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


def main() -> None:
    """Validate the positional inputs supplied by the generated stitch process."""

    validate_stitched_output(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4:])


if __name__ == "__main__":
    main()


__all__ = ["main", "validate_stitched_output"]
