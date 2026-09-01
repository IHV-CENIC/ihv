"""Regression coverage for shared ThingsBoard widget-type provisioning."""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import dashboard.thingsboard.provision_gdd_multi_year_widget as comparison_command
import dashboard.thingsboard.provision_gdd_year_selector as selector_command
import dashboard.thingsboard.widget_type_payloads as payloads
import dashboard.thingsboard.widget_type_provisioning as provisioning
from dashboard.thingsboard.widget_type_payloads import (
    WidgetTypeDefinition,
    build_widget_type_payload,
)


def _widget_payload() -> dict[str, Any]:
    """Return a minimal tenant widget-type payload for provisioning tests."""

    return {
        "fqn": "ihv_test_widget",
        "name": "IHV test widget",
        "descriptor": {"type": "static"},
    }


def _widget_definition() -> WidgetTypeDefinition:
    """Return a complete typed widget definition for shared serialization tests."""

    return WidgetTypeDefinition(
        fqn="ihv_test_widget",
        name="IHV test widget",
        description="Test the shared tenant widget payload owner.",
        descriptor_type="static",
        size_x=4,
        size_y=2,
        template_html="<div>test</div>",
        template_css="div { color: green; }",
        controller_script="self.onInit = function() {};",
        default_config_factory=lambda: {"showTitle": False},
        tags=("ihv", "test"),
    )


def test_widget_definition_builds_the_standard_descriptor_payload() -> None:
    """Serialize exact shared fields while retaining domain-owned definition values."""

    assert build_widget_type_payload(_widget_definition()) == {
        "fqn": "ihv_test_widget",
        "name": "IHV test widget",
        "deprecated": False,
        "description": "Test the shared tenant widget payload owner.",
        "descriptor": {
            "type": "static",
            "sizeX": 4,
            "sizeY": 2,
            "resources": [],
            "templateHtml": "<div>test</div>",
            "templateCss": "div { color: green; }",
            "controllerScript": "self.onInit = function() {};",
            "settingsSchema": "{}",
            "dataKeySettingsSchema": "{}",
            "defaultConfig": '{"showTitle":false}',
        },
        "scada": False,
        "tags": ["ihv", "test"],
    }
    assert payloads.__all__ == ["WidgetTypeDefinition", "build_widget_type_payload"]
    assert provisioning.__all__ == [
        "provision_widget_type",
        "run_widget_type_provisioner",
    ]
    assert not hasattr(provisioning, "WidgetTypeDefinition")
    assert not hasattr(provisioning, "build_widget_type_payload")


def test_dry_run_reports_identity_without_authenticating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep dry-run provisioning independent from local ThingsBoard credentials."""

    def unexpected_authentication(_config_path: Path) -> None:
        raise AssertionError("dry-run provisioning must not authenticate")

    monkeypatch.setattr(
        provisioning,
        "_load_authenticated_session",
        unexpected_authentication,
    )

    assert provisioning.provision_widget_type(
        _widget_payload(),
        config_path=Path("unused.yaml"),
        apply=False,
    ) == {
        "fqn": "ihv_test_widget",
        "name": "IHV test widget",
        "apply": False,
        "widgetTypeId": None,
    }


@pytest.mark.parametrize(
    ("saved_id", "expected_id"),
    [
        ("flat-widget-id", "flat-widget-id"),
        ({"id": "nested-widget-id"}, "nested-widget-id"),
    ],
)
def test_apply_uses_authenticated_widget_type_endpoint_and_normalizes_saved_id(
    monkeypatch: pytest.MonkeyPatch,
    saved_id: object,
    expected_id: str,
) -> None:
    """Preserve flat and nested ThingsBoard entity-ID response contracts."""

    session = object()
    requests: list[dict[str, Any]] = []
    monkeypatch.setattr(
        provisioning,
        "_load_authenticated_session",
        lambda config_path: session,
    )

    def fake_session_request(
        received_session: object,
        *,
        path: str,
        method: str,
        payload: object,
        error_message: str,
    ) -> dict[str, object]:
        requests.append(
            {
                "session": received_session,
                "path": path,
                "method": method,
                "payload": payload,
                "error_message": error_message,
            }
        )
        return {
            "id": saved_id,
            "version": 4,
            "fqn": "ihv_test_widget",
        }

    monkeypatch.setattr(provisioning, "_session_object_request", fake_session_request)
    payload = _widget_payload()

    report = provisioning.provision_widget_type(
        payload,
        config_path=Path("credentials.yaml"),
        apply=True,
    )

    assert requests == [
        {
            "session": session,
            "path": "/api/widgetType?updateExistingByFqn=true",
            "method": "POST",
            "payload": payload,
            "error_message": "ThingsBoard widget-type save did not return an object",
        }
    ]
    assert report == {
        "fqn": "ihv_test_widget",
        "name": "IHV test widget",
        "apply": True,
        "widgetTypeId": expected_id,
        "version": 4,
        "verifiedFqn": "ihv_test_widget",
    }


@pytest.mark.parametrize("saved", [None, [], {}, {"id": {}}, {"id": ""}])
def test_apply_rejects_invalid_widget_type_save_responses(
    monkeypatch: pytest.MonkeyPatch,
    saved: object,
) -> None:
    """Fail instead of recording an applied widget without a durable identity."""

    monkeypatch.setattr(
        provisioning,
        "_load_authenticated_session",
        lambda config_path: object(),
    )

    def fake_session_object_request(
        _session: object,
        **kwargs: object,
    ) -> dict[str, object]:
        """Apply the shared object boundary to the selected fake response."""

        if not isinstance(saved, dict):
            raise ValueError(str(kwargs["error_message"]))
        return saved

    monkeypatch.setattr(
        provisioning,
        "_session_object_request",
        fake_session_object_request,
    )

    with pytest.raises(ValueError, match="widget-type save"):
        provisioning.provision_widget_type(
            _widget_payload(),
            config_path=Path("credentials.yaml"),
            apply=True,
        )


def test_shared_cli_writes_the_dry_run_report_and_stdout(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep both package commands on one durable report and console contract."""

    report_path = tmp_path / "widget-report.json"

    assert (
        provisioning.run_widget_type_provisioner(
            _widget_definition(),
            description="test provisioner",
            argv=["--report", str(report_path)],
        )
        == 0
    )

    expected = {
        "fqn": "ihv_test_widget",
        "name": "IHV test widget",
        "apply": False,
        "widgetTypeId": None,
    }
    assert json.loads(report_path.read_text(encoding="utf-8")) == expected
    assert json.loads(capsys.readouterr().out) == expected


def test_shared_cli_requires_a_report_for_apply() -> None:
    """Retain the durable-evidence requirement before performing a write."""

    with pytest.raises(SystemExit):
        provisioning.run_widget_type_provisioner(
            _widget_definition(),
            description="test provisioner",
            argv=["--apply"],
        )


@pytest.mark.parametrize(
    ("command", "expected_fqn"),
    [
        (selector_command, "ihv_gdd_year_selector"),
        (comparison_command, "ihv_gdd_multi_year_comparison"),
    ],
)
def test_gdd_commands_are_thin_payload_specific_entrypoints(
    monkeypatch: pytest.MonkeyPatch,
    command: ModuleType,
    expected_fqn: str,
) -> None:
    """Keep duplicate provisioning policy out of both package commands."""

    calls: list[dict[str, object]] = []

    def fake_runner(
        definition: WidgetTypeDefinition,
        *,
        description: str,
    ) -> int:
        calls.append(
            {
                "payload": build_widget_type_payload(definition),
                "description": description,
            }
        )
        return 0

    monkeypatch.setattr(command, "_run_widget_type_provisioner", fake_runner)

    assert command.main() == 0
    assert calls[0]["payload"]["fqn"] == expected_fqn
    assert calls[0]["description"] == command.__doc__
    assert not hasattr(command, "provision_widget_type")
    source = Path(command.__file__).read_text(encoding="utf-8")
    assert "def provision_widget_type" not in source
    assert "widget_type_provisioning import" in source
