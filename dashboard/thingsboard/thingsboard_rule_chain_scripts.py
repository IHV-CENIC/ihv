"""Load and execute checked-in ThingsBoard rule-chain update scripts.

The ATMOS normalizer and documented-sentinel sanitizer select their script kind and supply
independent message metadata while this module owns checked-in asset selection, loading, the
shared tenant endpoint payload, and the object-result contract.
"""

from __future__ import annotations

import json as _json
from pathlib import Path as _Path
from typing import Any as _Any, Literal

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_object_request as _session_object_request,
)

RuleChainScriptKind = Literal["atmos41-normalizer", "sensor-telemetry-sanitizer"]
_SCRIPT_FILENAMES: dict[RuleChainScriptKind, str] = {
    "atmos41-normalizer": "atmos41_telemetry_normalizer.js",
    "sensor-telemetry-sanitizer": "sensor_telemetry_sanitizer.js",
}


def load_rule_chain_script(kind: RuleChainScriptKind) -> str:
    """Load one supported checked-in rule-chain update script.

    Args:
        kind: ATMOS 41 normalizer or sensor-telemetry sanitizer asset to load.

    Returns:
        UTF-8 JavaScript source for the selected rule-chain transform.

    Raises:
        OSError: If the checked-in script cannot be read.
        ValueError: If ``kind`` does not identify a supported script asset.
    """

    try:
        filename = _SCRIPT_FILENAMES[kind]
    except KeyError as error:
        raise ValueError(f"unsupported rule-chain script kind: {kind}") from error
    return _Path(__file__).with_name(filename).read_text(encoding="utf-8")


def run_update_script_test(
    session: _ThingsBoardSession,
    *,
    script: str,
    message: dict[str, _Any],
    metadata: dict[str, _Any],
) -> dict[str, _Any]:
    """Run one update transform and decode its object-shaped output.

    Args:
        session: Authenticated ThingsBoard connection for the test request.
        script: JavaScript transform evaluated by the tenant engine.
        message: Telemetry object supplied as the ``msg`` argument.
        metadata: Device or entity metadata supplied to the transform.

    Returns:
        Object decoded from the script engine's JSON output text.

    Raises:
        ValueError: If ThingsBoard reports an error or returns malformed response/output data.
    """

    response = _session_object_request(
        session,
        path="/api/ruleChain/testScript?scriptLang=JS",
        method="POST",
        error_message="ThingsBoard script test did not return an object",
        payload={
            "script": script,
            "scriptType": "update",
            "argNames": ["msg", "metadata", "msgType"],
            "msg": _json.dumps(message),
            "metadata": metadata,
            "msgType": "POST_TELEMETRY_REQUEST",
        },
    )
    if response.get("error"):
        raise ValueError(f"ThingsBoard script test failed: {response['error']}")
    output = response.get("output")
    if not isinstance(output, str):
        raise ValueError("ThingsBoard script test did not return output text")
    decoded = _json.loads(output)
    if not isinstance(decoded, dict):
        raise ValueError("ThingsBoard script test output is not an object")
    return decoded


__all__ = [
    "RuleChainScriptKind",
    "load_rule_chain_script",
    "run_update_script_test",
]
