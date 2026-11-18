"""Read optional ffprobe duration dumps for i360 schedule calibration."""

from __future__ import annotations

from pathlib import Path

from common.io.json_helpers import load_json_object


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
I360_METADATA_DUMPS = FIELD_CAPTURE_DIR / "metadata_dumps"


def parse_i360_duration_dumps(
    metadata_dumps: Path = I360_METADATA_DUMPS,
) -> dict[str, float]:
    """Load ffprobe-derived i360 clip durations keyed by source filename.

    Args:
        metadata_dumps: Directory containing ``*.ffprobe.json`` metadata dumps.

    Returns:
        Valid duration seconds keyed by the source basename. A missing dump directory and
        malformed or incomplete duration records are ignored.
    """

    durations: dict[str, float] = {}
    if not metadata_dumps.exists():
        return durations

    for dump_path in sorted(metadata_dumps.glob("*.ffprobe.json")):
        payload = load_json_object(dump_path)
        format_info = payload.get("format") or {}
        source_name = Path(str(format_info.get("filename") or "")).name
        duration_text = format_info.get("duration")
        if not duration_text or not source_name:
            continue
        try:
            duration_seconds = float(duration_text)
        except (TypeError, ValueError):
            continue
        durations[source_name] = duration_seconds
    return durations


__all__ = ["I360_METADATA_DUMPS", "parse_i360_duration_dumps"]
