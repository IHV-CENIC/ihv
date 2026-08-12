"""Execute ThingsBoard rule-chain update scripts through the tenant test engine.

The ATMOS normalizer and documented-sentinel sanitizer supply independent JavaScript and
message metadata while this module owns the shared endpoint payload and object-result contract.
"""

from __future__ import annotations

import json as _json
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_transport import session_request as _session_request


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

    response = _session_request(
        session,
        path="/api/ruleChain/testScript?scriptLang=JS",
        method="POST",
        payload={
            "script": script,
            "scriptType": "update",
            "argNames": ["msg", "metadata", "msgType"],
            "msg": _json.dumps(message),
            "metadata": metadata,
            "msgType": "POST_TELEMETRY_REQUEST",
        },
    )
    if not isinstance(response, dict):
        raise ValueError("ThingsBoard script test did not return an object")
    if response.get("error"):
        raise ValueError(f"ThingsBoard script test failed: {response['error']}")
    output = response.get("output")
    if not isinstance(output, str):
        raise ValueError("ThingsBoard script test did not return output text")
    decoded = _json.loads(output)
    if not isinstance(decoded, dict):
        raise ValueError("ThingsBoard script test output is not an object")
    return decoded


__all__ = ["run_update_script_test"]
