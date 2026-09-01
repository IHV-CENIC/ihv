"""Regression coverage for the shared ThingsBoard rule-chain command lifecycle."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from dashboard.thingsboard import sync_atmos41_telemetry_normalizer as normalizer_command
from dashboard.thingsboard import sync_sensor_telemetry_sanitizer as sanitizer_command
from dashboard.thingsboard import thingsboard_rule_chain_command as command_owner
from dashboard.thingsboard.thingsboard_rule_chain_reconciliation import (
    RuleChainReconciliationStatus,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_rule_chain_scripts import load_rule_chain_script
from tests.thingsboard_test_support import patch_function_globals


def _session() -> ThingsBoardSession:
    """Return a non-networked authenticated-session fixture."""

    return ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )


def _messages() -> command_owner.RuleChainCommandMessages:
    """Return distinct messages for shared status-dispatch assertions."""

    return command_owner.RuleChainCommandMessages(
        current="already current",
        ready="ready to apply",
        applied_template="applied after snapshot {snapshot}",
    )


def test_command_prints_tenant_test_json_without_reconciling(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Authenticate once and dispatch branch-specific test input before graph planning."""

    session = _session()
    loaded_paths: list[Path] = []
    test_calls: list[tuple[str, ThingsBoardSession]] = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-value")
    monkeypatch.setattr(
        command_owner,
        "_load_authenticated_session",
        lambda path: loaded_paths.append(path) or session,
    )
    monkeypatch.setattr(
        command_owner,
        "_reconcile_root_rule_chain",
        lambda *_args, **_kwargs: pytest.fail("test mode must not reconcile"),
    )
    command = command_owner.build_rule_chain_command(
        parser,
        test_runner=lambda args, current_session: (
            test_calls.append((args.test_value, current_session))
            or {"result": args.test_value}
        ),
        plan_update=lambda metadata: (metadata, False),
        messages=_messages(),
    )

    command(("--config", "tenant.yaml", "--test-value", "checked"))

    assert loaded_paths == [Path("tenant.yaml")]
    assert test_calls == [("checked", session)]
    assert capsys.readouterr().out == '{\n  "result": "checked"\n}\n'


@pytest.mark.parametrize(
    ("status", "expected_output"),
    (
        (RuleChainReconciliationStatus.CURRENT, "already current\n"),
        (RuleChainReconciliationStatus.READY, "ready to apply\n"),
        (
            RuleChainReconciliationStatus.APPLIED,
            "applied after snapshot snapshots/root.json\n",
        ),
    ),
)
def test_command_dispatches_reconciliation_status_messages(
    status: RuleChainReconciliationStatus,
    expected_output: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pass shared flags to reconciliation and select the caller-owned exact message."""

    session = _session()
    parser = argparse.ArgumentParser()
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(command_owner, "_load_authenticated_session", lambda _path: session)

    def plan_update(metadata: dict[str, object]) -> tuple[dict[str, object], bool]:
        """Return an unchanged graph for command-dispatch assertions."""

        return metadata, False

    def reconcile(
        current_session: ThingsBoardSession,
        *,
        plan_update: object,
        apply: bool,
        snapshot_path: Path | None,
    ) -> RuleChainReconciliationStatus:
        """Record shared reconciliation arguments and return the requested terminal status."""

        calls.append((current_session, plan_update, apply, snapshot_path))
        return status

    monkeypatch.setattr(command_owner, "_reconcile_root_rule_chain", reconcile)
    command = command_owner.build_rule_chain_command(
        parser,
        test_runner=lambda _args, _session: None,
        plan_update=plan_update,
        messages=_messages(),
    )

    command(("--apply", "--snapshot", "snapshots/root.json"))

    assert calls == [(session, plan_update, True, Path("snapshots/root.json"))]
    assert capsys.readouterr().out == expected_output


def test_branch_commands_keep_independent_tenant_test_arguments(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Retain ATMOS raw-response and sanitizer object/device test contracts."""

    session = _session()
    normalizer_calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []
    sanitizer_calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []
    monkeypatch.setattr(command_owner, "_load_authenticated_session", lambda _path: session)

    def normalizer_test(
        current_session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, str]:
        """Capture the normalizer's direct shared-engine request."""

        normalizer_calls.append((current_session, dict(kwargs)))
        return {"kind": "normalizer"}

    def sanitizer_test(
        current_session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, str]:
        """Capture the sanitizer's direct shared-engine request."""

        sanitizer_calls.append((current_session, dict(kwargs)))
        return {"kind": "sanitizer"}

    patch_function_globals(
        monkeypatch,
        normalizer_command._normalizer_test_result,
        {"_run_update_script_test": normalizer_test},
    )
    patch_function_globals(
        monkeypatch,
        sanitizer_command._sanitizer_test_result,
        {"_run_update_script_test": sanitizer_test},
    )

    normalizer_command.main(("--test-raw", "0+1.0"))
    assert capsys.readouterr().out == '{\n  "kind": "normalizer"\n}\n'
    sanitizer_command.main(
        ("--device-name", "TEROS-22", "--test-message", '{"temp": -327.67}')
    )
    assert capsys.readouterr().out == '{\n  "kind": "sanitizer"\n}\n'

    assert normalizer_calls == [
        (
            session,
            {
                "script": load_rule_chain_script("atmos41-normalizer"),
                "message": {"data_data_sum": "0+1.0"},
                "metadata": {"deviceName": "SDI-12-LS-US915-3"},
            },
        )
    ]
    assert sanitizer_calls == [
        (
            session,
            {
                "script": load_rule_chain_script("sensor-telemetry-sanitizer"),
                "message": {"temp": -327.67},
                "metadata": {"deviceName": "TEROS-22"},
            },
        )
    ]


def test_sanitizer_test_input_validation_remains_branch_specific(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject missing device identity and non-object JSON before shared output."""

    monkeypatch.setattr(
        command_owner,
        "_load_authenticated_session",
        lambda _path: _session(),
    )

    with pytest.raises(ValueError, match="--test-message requires --device-name"):
        sanitizer_command.main(("--test-message", "{}"))
    with pytest.raises(ValueError, match="must decode to a JSON object"):
        sanitizer_command.main(("--device-name", "TEROS-22", "--test-message", "[]"))


def test_command_owner_exports_only_the_shared_construction_contract() -> None:
    """Keep authentication and reconciliation internals off the public command surface."""

    assert command_owner.__all__ == [
        "RuleChainCommandMessages",
        "build_rule_chain_command",
    ]
