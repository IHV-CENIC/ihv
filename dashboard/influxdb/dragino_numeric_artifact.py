"""Construct deterministic Dragino numeric-history gzip artifacts.

This owner manages per-target database connections, timestamp-grouped packet writes,
concurrent part construction, deterministic concatenation, and temporary-part cleanup. Live
source discovery, Influx frame lookup, artifact hashing, and reporting remain in
:mod:`dashboard.influxdb.dragino_numeric_materialization`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
import concurrent.futures
import gzip
from pathlib import Path
import shutil
from typing import Any, Protocol

from dashboard.influxdb.dragino_numeric_planning import plan_numeric_packet
from dashboard.influxdb.dragino_numeric_sources import stream_numeric_rows
from dashboard.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourceValue,
    source_value_from_columns,
)


ConnectionFactory = Callable[[], Any]
FrameTimes = Mapping[tuple[str, int], Sequence[int]]


class _ByteSink(Protocol):
    """Accept the encoded line-protocol bytes of one artifact part.

    Narrower than ``BinaryIO`` on purpose, because the destination is a
    ``gzip.GzipFile``, which writes bytes but is not a full binary stream.
    """

    def write(self, data: bytes, /) -> object:
        """Append the encoded bytes to the destination."""


def _flush_packet(
    output: _ByteSink,
    *,
    target: ChirpStackTarget,
    timestamp_ms: int,
    values: Mapping[str, SourceValue],
    frames: FrameTimes,
    counts: Counter[str],
) -> None:
    """Validate and write one timestamp-grouped numeric payload packet.

    Args:
        output: Writable binary gzip stream.
        target: Canonical device and application identity.
        timestamp_ms: Retained ThingsBoard packet timestamp.
        values: Typed telemetry values grouped at the packet timestamp.
        frames: Existing Influx timestamps keyed by device and frame counter.
        counts: Mutable artifact counters updated for every planned line.
    """

    packet_plan = plan_numeric_packet(
        target,
        timestamp_ms=timestamp_ms,
        values=values,
        frame_times=frames,
    )
    if packet_plan is None:
        return
    counts[f"{packet_plan.timestamp_source}_timestamp_points"] += len(packet_plan.lines)
    for planned_line in packet_plan.lines:
        output.write((planned_line.line + "\n").encode())
        counts[f"measurement:{planned_line.measurement}"] += 1
        counts[f"device:{target.device_name}"] += 1
        counts["line_count"] += 1


def _write_target_part(
    target: ChirpStackTarget,
    *,
    temp_path: Path,
    device_id: str,
    source_keys: dict[int, str],
    start_ms: int,
    end_ms: int,
    frames: FrameTimes,
    connection_factory: ConnectionFactory,
) -> Counter[str]:
    """Write one target's source rows to a temporary gzip member.

    Args:
        target: Canonical device and application identity.
        temp_path: Target-specific temporary gzip path.
        device_id: Matched ThingsBoard entity identifier.
        source_keys: ThingsBoard key IDs mapped to telemetry names.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.
        frames: Existing Influx timestamps keyed by device and frame counter.
        connection_factory: Callable returning a ThingsBoard database connection.

    Returns:
        Counts contributed by this target.

    Raises:
        ValueError: If a source row or packet violates the numeric history contract.
        OSError: If the temporary gzip member cannot be written.
    """

    connection = connection_factory()
    counts: Counter[str] = Counter()
    try:
        rows = stream_numeric_rows(
            connection,
            device_id=device_id,
            key_ids=source_keys,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        with gzip.open(temp_path, "wb", compresslevel=6) as output:
            for timestamp_ms, values in _timestamp_packets(rows):
                _flush_packet(
                    output,
                    target=target,
                    timestamp_ms=timestamp_ms,
                    values=values,
                    frames=frames,
                    counts=counts,
                )
    finally:
        connection.close()
    return counts


def _timestamp_packets(
    rows: Iterable[tuple[str, int, Any, Any, Any, Any]],
) -> Iterator[tuple[int, dict[str, SourceValue]]]:
    """Group consecutive source rows into one packet per observation timestamp.

    The source query orders rows by timestamp, so a changed timestamp closes the
    current packet. Grouping inside the stream keeps only one packet in memory,
    which lets one target's whole window be written without holding it.

    Args:
        rows: Source rows as key, timestamp, and the four typed value columns.

    Yields:
        Each observation timestamp with its typed values keyed by telemetry name.

    Raises:
        ValueError: If a row carries no usable value in any typed column.
    """

    current_ts: int | None = None
    values: dict[str, SourceValue] = {}
    for key, timestamp_ms, dbl_v, long_v, str_v, bool_v in rows:
        if current_ts is not None and timestamp_ms != current_ts:
            yield current_ts, values
            values = {}
        current_ts = timestamp_ms
        source = source_value_from_columns((dbl_v, long_v, str_v, bool_v))
        if source is None:
            raise ValueError(f"malformed ThingsBoard {key} at {timestamp_ms}")
        values[key] = source
    if current_ts is not None:
        yield current_ts, values


def assemble_numeric_artifact(
    output_path: Path,
    *,
    targets: Sequence[ChirpStackTarget],
    matches: Mapping[ChirpStackTarget, str],
    source_keys: dict[int, str],
    start_ms: int,
    end_ms: int,
    frames: FrameTimes,
    connection_factory: ConnectionFactory,
) -> Counter[str]:
    """Build and deterministically join concurrent per-target gzip members.

    Args:
        output_path: Destination gzip line-protocol artifact.
        targets: Canonically ordered Dragino source identities.
        matches: Target-to-ThingsBoard-entity mapping.
        source_keys: ThingsBoard key IDs mapped to telemetry names.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.
        frames: Existing Influx timestamps keyed by device and frame counter.
        connection_factory: Callable returning an independent worker database connection.

    Returns:
        Aggregate line, device, measurement, and timestamp-source counts.

    Raises:
        KeyError: If a target has no matched source identifier.
        ValueError: If a source row or packet violates the numeric history contract.
        OSError: If a part or final artifact cannot be written.
    """

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_paths = {
        target: output_path.with_name(f"{output_path.name}.{target.device_name}.part.gz")
        for target in targets
    }
    try:
        counts = _write_parts(
            targets,
            temp_paths=temp_paths,
            matches=matches,
            source_keys=source_keys,
            start_ms=start_ms,
            end_ms=end_ms,
            frames=frames,
            connection_factory=connection_factory,
        )
        _join_parts(output_path, targets, temp_paths)
    finally:
        for temp_path in temp_paths.values():
            temp_path.unlink(missing_ok=True)
    return counts


def _write_parts(
    targets: Sequence[ChirpStackTarget],
    *,
    temp_paths: Mapping[ChirpStackTarget, Path],
    matches: Mapping[ChirpStackTarget, str],
    source_keys: dict[int, str],
    start_ms: int,
    end_ms: int,
    frames: FrameTimes,
    connection_factory: ConnectionFactory,
) -> Counter[str]:
    """Write every target's part concurrently and total the resulting counts.

    Each worker opens its own database connection, so one target's read never
    waits on another's. The first worker failure propagates, and the caller owns
    removing the parts.

    Args:
        targets: Canonically ordered Dragino source identities.
        temp_paths: Target-specific temporary gzip paths.
        matches: Target-to-ThingsBoard-entity mapping.
        source_keys: ThingsBoard key IDs mapped to telemetry names.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.
        frames: Existing Influx timestamps keyed by device and frame counter.
        connection_factory: Callable returning an independent worker database connection.

    Returns:
        Aggregate counts contributed by every target.

    Raises:
        KeyError: If a target has no matched source identifier.
        ValueError: If a source row or packet violates the numeric history contract.
        OSError: If a part cannot be written.
    """

    counts: Counter[str] = Counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(targets)) as executor:
        futures = [
            executor.submit(
                _write_target_part,
                target,
                temp_path=temp_paths[target],
                device_id=matches[target],
                source_keys=source_keys,
                start_ms=start_ms,
                end_ms=end_ms,
                frames=frames,
                connection_factory=connection_factory,
            )
            for target in targets
        ]
        for future in concurrent.futures.as_completed(futures):
            counts.update(future.result())
    return counts


def _join_parts(
    output_path: Path,
    targets: Sequence[ChirpStackTarget],
    temp_paths: Mapping[ChirpStackTarget, Path],
) -> None:
    """Concatenate the parts into the artifact in canonical target order.

    The parts are written concurrently but joined in target order, so the artifact
    bytes never depend on which worker finished first.

    Args:
        output_path: Destination gzip line-protocol artifact.
        targets: Canonically ordered Dragino source identities.
        temp_paths: Target-specific temporary gzip paths.

    Raises:
        OSError: If a part cannot be read or the artifact cannot be written.
    """

    with output_path.open("wb") as output:
        for target in targets:
            with temp_paths[target].open("rb") as source:
                shutil.copyfileobj(source, output)


__all__ = ["assemble_numeric_artifact"]
