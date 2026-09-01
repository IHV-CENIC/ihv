"""Regression coverage for shared ThingsBoard rule-chain script execution."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pytest

from dashboard.thingsboard import sync_atmos41_telemetry_normalizer as normalizer_command
from dashboard.thingsboard import sync_sensor_telemetry_sanitizer as sanitizer_command
from dashboard.thingsboard import thingsboard_rule_chain_scripts
from dashboard.thingsboard.atmos41_normalizer_rule_chain import DEVICE_NAME
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    load_rule_chain_script,
    run_update_script_test,
)
from tests.thingsboard_test_support import patch_function_globals


def _session() -> ThingsBoardSession:
    """Return an authenticated-session value suitable for transport tests."""

    return ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )


def test_update_script_test_uses_the_shared_endpoint_and_decodes_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send the canonical update payload and decode its object-shaped output."""

    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []
    session = _session()

    def fake_session_request(
        current_session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, str]:
        """Capture one script request and return a successful engine response."""

        calls.append((current_session, dict(kwargs)))
        return {"output": '{"normalized": true}'}

    patch_function_globals(
        monkeypatch,
        run_update_script_test,
        {"_session_object_request": fake_session_request},
    )

    assert run_update_script_test(
        session,
        script="return {msg: msg, metadata: metadata, msgType: msgType};",
        message={"temperature": 24.5},
        metadata={"deviceName": "sensor-1"},
    ) == {"normalized": True}
    assert calls == [
        (
            session,
            {
                "path": "/api/ruleChain/testScript?scriptLang=JS",
                "method": "POST",
                "error_message": "ThingsBoard script test did not return an object",
                "payload": {
                    "script": ("return {msg: msg, metadata: metadata, msgType: msgType};"),
                    "scriptType": "update",
                    "argNames": ["msg", "metadata", "msgType"],
                    "msg": json.dumps({"temperature": 24.5}),
                    "metadata": {"deviceName": "sensor-1"},
                    "msgType": "POST_TELEMETRY_REQUEST",
                },
            },
        )
    ]
    assert thingsboard_rule_chain_scripts.__all__ == [
        "RuleChainScriptKind",
        "load_rule_chain_script",
        "run_update_script_test",
    ]


@pytest.mark.parametrize(
    ("kind", "filename"),
    (
        ("atmos41-normalizer", "atmos41_telemetry_normalizer.js"),
        ("sensor-telemetry-sanitizer", "sensor_telemetry_sanitizer.js"),
    ),
)
def test_rule_chain_script_loader_selects_exact_checked_in_assets(
    kind: Any,
    filename: str,
) -> None:
    """Keep typed script selection byte-identical to the checked-in JavaScript assets."""

    script_path = Path(thingsboard_rule_chain_scripts.__file__).with_name(filename)

    assert load_rule_chain_script(kind) == script_path.read_text(encoding="utf-8")


def test_rule_chain_script_loader_rejects_unknown_kinds() -> None:
    """Fail closed before reading an arbitrary sibling asset."""

    unsupported_kind: Any = "custom"

    with pytest.raises(ValueError, match="unsupported rule-chain script kind: custom"):
        load_rule_chain_script(unsupported_kind)


def test_synchronizer_adapters_supply_only_their_branch_specific_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep script and device selection local while execution remains in the shared owner."""

    calls: list[dict[str, object]] = []

    def fake_run_update_script_test(
        _: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, object]:
        """Capture one branch-specific request and return a stable result."""

        calls.append(dict(kwargs))
        return {"ok": True}

    patch_function_globals(
        monkeypatch,
        normalizer_command._normalizer_test_result,
        {"_run_update_script_test": fake_run_update_script_test},
    )
    patch_function_globals(
        monkeypatch,
        sanitizer_command._sanitizer_test_result,
        {"_run_update_script_test": fake_run_update_script_test},
    )

    session = _session()
    assert normalizer_command._normalizer_test_result(
        argparse.Namespace(test_raw="0+1.0"),
        session,
    ) == {"ok": True}
    assert sanitizer_command._sanitizer_test_result(
        argparse.Namespace(
            test_message=json.dumps({"temperature": 24.5}),
            device_name="sensor-1",
        ),
        session,
    ) == {"ok": True}
    assert calls == [
        {
            "script": load_rule_chain_script("atmos41-normalizer"),
            "message": {"data_data_sum": "0+1.0"},
            "metadata": {"deviceName": DEVICE_NAME},
        },
        {
            "script": load_rule_chain_script("sensor-telemetry-sanitizer"),
            "message": {"temperature": 24.5},
            "metadata": {"deviceName": "sensor-1"},
        },
    ]


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (None, "did not return an object"),
        ({"error": "syntax failed"}, "script test failed: syntax failed"),
        ({"output": {}}, "did not return output text"),
        ({"output": "[]"}, "output is not an object"),
    ],
)
def test_update_script_test_rejects_malformed_engine_results(
    monkeypatch: pytest.MonkeyPatch,
    response: object,
    message: str,
) -> None:
    """Reject transport, engine, and decoded-output shapes outside the object contract."""

    def fake_session_request(*_: object, **kwargs: object) -> object:
        """Return the malformed response selected by the current parameter set."""

        if not isinstance(response, dict):
            raise ValueError(str(kwargs["error_message"]))
        return response

    patch_function_globals(
        monkeypatch,
        run_update_script_test,
        {"_session_object_request": fake_session_request},
    )

    with pytest.raises(ValueError, match=message):
        run_update_script_test(
            _session(),
            script="return msg;",
            message={},
            metadata={},
        )
