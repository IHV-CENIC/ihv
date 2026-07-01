"""Generic GPS point sampling and alignment helpers."""

from __future__ import annotations

from collections.abc import Sequence


def sample_gps_points(
    points: Sequence[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return an evenly spaced point sample while preserving sequence endpoints.

    Args:
        points: Input ``(lon, lat)`` point sequence.
        max_points: Maximum points to return, or zero for no point-count cap.

    Returns:
        A list containing all input points when under the cap, otherwise an endpoint-preserving
        evenly spaced sample.
    """

    if max_points <= 0 or len(points) <= max_points:
        return list(points)
    return [points[index] for index in evenly_spaced_indices(len(points), max_points)]


def sample_points_at_percent_intervals(
    points: list[tuple[float, float]],
    interval_percent: int = 10,
) -> list[tuple[float, float]]:
    """Return points sampled at fixed percent checkpoints from start to end.

    Args:
        points: Input point sequence.
        interval_percent: Percent spacing between checkpoints.

    Returns:
        Sampled points at regular percent intervals.
    """

    if not points:
        return []
    if len(points) == 1:
        return [points[0]]

    checkpoints = list(range(0, 101, max(1, interval_percent)))
    last_idx = len(points) - 1
    indices = {round((pct / 100.0) * last_idx) for pct in checkpoints}
    return [points[idx] for idx in sorted(indices)]


def evenly_spaced_indices(total: int, sample_count: int) -> list[int]:
    """Return up to ``sample_count`` evenly spaced indices across a sequence.

    Args:
        total: Total number of items in the sequence.
        sample_count: Desired number of samples.

    Returns:
        Evenly spaced indices into the sequence.
    """

    if total <= 0:
        return []
    sample_count = max(1, sample_count)
    if total <= sample_count:
        return list(range(total))
    if sample_count == 1:
        return [0]

    raw = [round(i * (total - 1) / (sample_count - 1)) for i in range(sample_count)]
    seen: set[int] = set()
    out: list[int] = []
    for idx in raw:
        if idx not in seen:
            seen.add(idx)
            out.append(idx)
    return out


def aligned_point_indices(point_count: int, file_count: int) -> list[int]:
    """Align a point sequence to a file sequence.

    Args:
        point_count: Number of points available.
        file_count: Number of files to align.

    Returns:
        Point indices aligned across the file sequence.
    """

    if point_count <= 0 or file_count <= 0:
        return []
    if file_count == 1:
        return [0]

    last_point_index = point_count - 1
    return [round(index * last_point_index / (file_count - 1)) for index in range(file_count)]


__all__ = [
    "aligned_point_indices",
    "evenly_spaced_indices",
    "sample_gps_points",
    "sample_points_at_percent_intervals",
]
