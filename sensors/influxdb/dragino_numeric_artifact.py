"""Construct deterministic Dragino numeric-history gzip artifacts.

This owner manages per-target database connections, timestamp-grouped packet writes,
concurrent part construction, deterministic concatenation, and temporary-part cleanup. Live
source discovery, Influx frame lookup, artifact hashing, and reporting remain in
:mod:`sensors.influxdb.dragino_numeric_materialization`.
"""

from __future__ import annotations

from dataclasses import dataclass

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
import concurrent.futures
import gzip
from pathlib import Path
import shutil
from typing import Any, Protocol

from sensors.influxdb.dragino_numeric_planning import plan_numeric_packet
from sensors.influxdb.dragino_numeric_sources import stream_numeric_rows
from sensors.influxdb.fleet_backfill_packets import (
    ChirpStackTarget,
    SourceValue,
    source_value_from_columns,
)


ConnectionFactory = Callable[[], Any]
FrameTimes = Mapping[tuple[str, int], Sequence[int]]


@dataclass(frozen=True)
class NumericArtifactPlan:
    """Bind the source evidence shared by every numeric artifact worker.

    A usable plan has at least one target and a match for every target. Construction
    stores references without validation. Assembly preserves failure timing: empty
    targets fail when the executor is created; missing matches fail before that
    worker is submitted.

    Attributes:
        targets: Canonical target sequence controlling final member order.
        matches: Target-to-ThingsBoard identifiers resolved before submission.
        source_keys: Retained telemetry key IDs and names.
        start_ms: Inclusive source lower bound in Unix milliseconds.
        end_ms: Inclusive source upper bound in Unix milliseconds.
        frames: Canonical Influx frame timestamps used by packet planning.
    """

    targets: Sequence[ChirpStackTarget]
    matches: Mapping[ChirpStackTarget, str]
    source_keys: dict[int, str]
    start_ms: int
    end_ms: int
    frames: FrameTimes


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
    plan: NumericArtifactPlan,
    connection_factory: ConnectionFactory,
) -> Counter[str]:
    """Write one target member and close its independent source connection.

    Args:
        target: Canonical device and application identity.
        temp_path: Target-specific temporary gzip path.
        device_id: Source identifier resolved before worker submission.
        plan: Shared source keys, inclusive bounds, and canonical frames.
        connection_factory: Capability returning an independent worker connection.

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
            key_ids=plan.source_keys,
            start_ms=plan.start_ms,
            end_ms=plan.end_ms,
        )
        with gzip.open(temp_path, "wb", compresslevel=6) as output:
            for timestamp_ms, values in _timestamp_packets(rows):
                _flush_packet(
                    output,
                    target=target,
                    timestamp_ms=timestamp_ms,
                    values=values,
                    frames=plan.frames,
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
    output_path: Path, plan: NumericArtifactPlan, *, connection_factory: ConnectionFactory
) -> Counter[str]:
    """Build and join concurrent gzip members from one consistent source plan.

    Args:
        output_path: Destination gzip line-protocol artifact.
        plan: Target order, matches, source keys, inclusive bounds, and canonical frames.
        connection_factory: Capability returning an independent worker connection; kept
            outside the credential-free source plan.

    Returns:
        Aggregate line, device, measurement, and timestamp-source counts.

    Raises:
        KeyError: If a plan target has no match, before that worker is submitted.
        ValueError: If the plan has no targets, or a source row or packet violates
            the numeric history contract.
        OSError: If a part or final artifact cannot be written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_paths = {
        target: output_path.with_name(f"{output_path.name}.{target.device_name}.part.gz")
        for target in plan.targets
    }
    try:
        counts = _write_parts(
            plan, temp_paths=temp_paths, connection_factory=connection_factory
        )
        _join_parts(output_path, plan.targets, temp_paths)
    finally:
        for temp_path in temp_paths.values():
            temp_path.unlink(missing_ok=True)
    return counts


def _write_parts(
    plan: NumericArtifactPlan,
    *,
    temp_paths: Mapping[ChirpStackTarget, Path],
    connection_factory: ConnectionFactory,
) -> Counter[str]:
    """Write target parts concurrently and aggregate their counters.

    Match lookup stays in the submitting thread before each worker is submitted.
    Executor shutdown waits for workers before the caller removes their parts.

    Args:
        plan: Shared source identities, keys, bounds, and canonical frame snapshot.
        temp_paths: Target-specific temporary gzip paths.
        connection_factory: Capability returning an independent worker connection.

    Returns:
        Aggregate counts contributed by every target.

    Raises:
        KeyError: If a plan target has no match, before that worker is submitted.
        ValueError: If the plan has no targets, or a source row or packet violates
            the numeric history contract.
        OSError: If a part cannot be written.
    """
    counts: Counter[str] = Counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(plan.targets)) as executor:
        futures = [
            executor.submit(
                _write_target_part,
                target,
                temp_path=temp_paths[target],
                device_id=plan.matches[target],
                plan=plan,
                connection_factory=connection_factory,
            )
            for target in plan.targets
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


__all__ = ["NumericArtifactPlan", "assemble_numeric_artifact"]
