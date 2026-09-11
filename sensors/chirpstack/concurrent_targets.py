"""Shared concurrent result collection for bounded ChirpStack fleet operations."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, TypeVar

import grpc


_TargetT = TypeVar("_TargetT")


def collect_target_results(
    targets: Sequence[_TargetT],
    operation: Callable[[_TargetT], dict[str, Any]],
    error_result: Callable[[_TargetT, Exception], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Run one operation per target and return name-sorted result records.

    Args:
        targets: Bounded fleet targets to process concurrently.
        operation: Target-specific effect and successful-result projection.
        error_result: Workflow-specific projection for handled operational failures.

    Returns:
        Successful and handled-error records sorted by their required ``name`` field.

    Raises:
        KeyError: If a projected result does not contain the fleet ``name`` field.
    """

    if not targets:
        return []
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        futures = {executor.submit(operation, target): target for target in targets}
        for future in as_completed(futures):
            target = futures[future]
            try:
                results.append(future.result())
            except (grpc.RpcError, OSError, ValueError) as error:
                results.append(error_result(target, error))
    return sorted(results, key=lambda item: item["name"])


__all__ = ["collect_target_results"]
