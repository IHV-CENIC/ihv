"""Own authenticated persistence and CLI wiring for tenant widget types.

Widget-specific modules retain typed definitions and instance construction. Their package
commands pass those definitions to this owner so authentication, save-response validation, and
durable report behavior remain consistent across every tenant widget type. Pure descriptor
serialization remains in :mod:`sensors.dashboard.thingsboard.widget_type_payloads`.
"""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Mapping as _Mapping
from collections.abc import Sequence as _Sequence
from pathlib import Path as _Path
from typing import Any as _Any

from sensors.thingsboard.thingsboard_entities import (
    entity_id_from_value as _entity_id_from_value,
)
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import (
    session_object_request as _session_object_request,
)
from sensors.dashboard.thingsboard.widget_type_payloads import (
    WidgetTypeDefinition as _WidgetTypeDefinition,
)
from sensors.dashboard.thingsboard.widget_type_payloads import (
    build_widget_type_payload as _build_widget_type_payload,
)
from common.io.json_helpers import emit_json_report as _emit_json_report
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH

_DEFAULT_CONFIG_PATH = THINGSBOARD_CREDENTIALS_PATH


def provision_widget_type(
    payload: _Mapping[str, _Any],
    *,
    config_path: _Path,
    apply: bool,
) -> dict[str, _Any]:
    """Create or update one widget type by its stable FQN.

    Args:
        payload: Complete ThingsBoard widget-type payload to persist or report.
        config_path: Local ThingsBoard credentials file.
        apply: Whether to persist the payload instead of returning a dry-run report.

    Returns:
        Provisioning report containing the widget identity and saved version when applied.

    Raises:
        ValueError: If ThingsBoard does not return an object with a widget ID.
    """

    report: dict[str, _Any] = {
        "fqn": payload["fqn"],
        "name": payload["name"],
        "apply": apply,
        "widgetTypeId": None,
    }
    if not apply:
        return report

    session = _load_authenticated_session(config_path)
    saved = _session_object_request(
        session,
        path="/api/widgetType?updateExistingByFqn=true",
        method="POST",
        payload=payload,
        error_message="ThingsBoard widget-type save did not return an object",
    )
    widget_id = _entity_id_from_value(saved.get("id"))
    if widget_id is None:
        raise ValueError("ThingsBoard widget-type save returned no widget ID")
    report["widgetTypeId"] = widget_id
    report["version"] = saved.get("version")
    report["verifiedFqn"] = saved.get("fqn")
    return report


def run_widget_type_provisioner(
    definition: _WidgetTypeDefinition,
    *,
    description: str,
    argv: _Sequence[str] | None = None,
) -> int:
    """Run the common widget-type provisioning command.

    Args:
        definition: Domain-owned widget identity, renderer assets, defaults, and search tags.
        description: Command description displayed in ``--help`` output.
        argv: Optional argument sequence. ``None`` reads the process arguments.

    Returns:
        Zero after printing the report and optionally persisting it.
    """

    parser = _argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=_Path, default=_DEFAULT_CONFIG_PATH)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=_Path)
    args = parser.parse_args(argv)
    if args.apply and args.report is None:
        parser.error("--report is required with --apply")

    report = provision_widget_type(
        _build_widget_type_payload(definition),
        config_path=args.config,
        apply=args.apply,
    )
    _emit_json_report(
        report,
        output_path=args.report,
        create_parents=False,
        sort_keys=False,
    )
    return 0


__all__ = [
    "provision_widget_type",
    "run_widget_type_provisioner",
]
