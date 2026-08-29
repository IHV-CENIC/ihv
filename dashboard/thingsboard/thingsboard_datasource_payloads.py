"""Build cloned ThingsBoard datasource and telemetry data-key payloads."""

from __future__ import annotations

import copy
from typing import Any


def build_data_key(
    template: dict[str, Any],
    *,
    key_name: str,
    label: str,
    color: str,
    units: str,
    decimals: int,
) -> dict[str, Any]:
    """Clone a template data key and point it at concrete telemetry.

    Args:
        template: Data-key payload to clone.
        key_name: Telemetry key name to read.
        label: Display label for the generated key.
        color: Series color to assign in the chart.
        units: Unit label to show for values from the key.
        decimals: Decimal precision for rendered values.

    Returns:
        A cloned data-key payload with template hashes removed.
    """
    data_key = copy.deepcopy(template)
    data_key["name"] = key_name
    data_key["label"] = label
    data_key["color"] = color
    data_key["units"] = units
    data_key["decimals"] = decimals
    data_key.pop("_hash", None)
    return data_key


def configure_data_key_post_processing(
    data_key: dict[str, Any],
    post_func_body: str | None,
) -> None:
    """Apply one optional post-processing script to a mutable data key.

    The explicit enabled flag and script body must move together. Disabling processing removes
    any script inherited from a cloned template so direct telemetry reads cannot execute stale
    transformation policy.

    Args:
        data_key: Mutable ThingsBoard telemetry data-key payload.
        post_func_body: JavaScript body to enable, or ``None`` for a direct telemetry read.
    """

    data_key["usePostProcessing"] = post_func_body is not None
    if post_func_body is None:
        data_key.pop("postFuncBody", None)
    else:
        data_key["postFuncBody"] = post_func_body


def data_key_label(data_key: dict[str, Any]) -> str:
    """Return the display label for one ThingsBoard data key.

    Args:
        data_key: ThingsBoard data-key payload.

    Returns:
        The non-empty ``label`` value, falling back to the telemetry key ``name`` or
        ``"value"`` when neither field is usable.
    """
    label = data_key.get("label")
    if isinstance(label, str) and label:
        return label
    name = data_key.get("name")
    if isinstance(name, str) and name:
        return name
    return "value"


def retarget_datasource(
    template: dict[str, Any],
    *,
    name: str,
    device_id: str | None = None,
    data_keys: list[dict[str, Any]] | None = None,
    prefix_data_key_labels: bool = False,
) -> dict[str, Any]:
    """Clone and retarget a ThingsBoard datasource payload.

    Args:
        template: Datasource payload to clone.
        name: Datasource display name to write.
        device_id: Optional ThingsBoard device ID to write.
        data_keys: Optional replacement data-key payloads. When omitted, existing
            template data keys are preserved.
        prefix_data_key_labels: Whether to prefix each data-key label with ``name``.

    Returns:
        A cloned datasource payload ready to place in a generated widget.
    """
    datasource = copy.deepcopy(template)
    datasource["name"] = name
    if device_id is not None:
        datasource["deviceId"] = device_id

    if data_keys is not None:
        datasource["dataKeys"] = [copy.deepcopy(data_key) for data_key in data_keys]

    if prefix_data_key_labels:
        datasource_data_keys = datasource.get("dataKeys")
        if isinstance(datasource_data_keys, list):
            for data_key in datasource_data_keys:
                if not isinstance(data_key, dict):
                    continue
                data_key["label"] = f"{name}: {data_key_label(data_key)}"
    return datasource


__all__ = [
    "build_data_key",
    "configure_data_key_post_processing",
    "data_key_label",
    "retarget_datasource",
]
