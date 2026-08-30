"""Tests for Milesight profile gRPC and command-line adapters."""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

from chirpstack_api.api import device_pb2, device_profile_pb2
import pytest

from dashboard.chirpstack import (
    client as chirpstack_client,
    device_management,
    milesight_profile_contracts,
    milesight_profile_decoder,
    milesight_profile_sync,
    sync_em300_di_profile,
    sync_em500_pp_profile,
)
from dashboard.chirpstack.client import (
    ChirpStackClient,
    ChirpStackDeviceClient,
    ChirpStackDeviceProfileClient,
    ChirpStackSettings,
)
from dashboard.chirpstack.device_management import ChirpStackDeviceManager
from dashboard.chirpstack.milesight_profile_sync import run_profile_sync_cli


def test_milesight_profile_owners_are_direct_without_sync_reexports() -> None:
    """Keep contracts, gRPC access, and decoder execution at their direct owners."""

    assert milesight_profile_contracts.__all__ == [
        "DecoderValidator",
        "MilesightProfileContract",
    ]
    assert device_management.__all__ == ["ChirpStackDeviceManager"]
    assert milesight_profile_decoder.__all__ == [
        "execute_decoder",
        "execute_decoder_samples",
        "load_pinned_decoder",
    ]
    assert milesight_profile_sync.__all__ == ["prepare_profile", "run_profile_sync_cli"]
    moved_names = {
        *milesight_profile_contracts.__all__,
        *device_management.__all__,
        *milesight_profile_decoder.__all__,
    }
    assert moved_names.isdisjoint(vars(milesight_profile_sync))
    source = Path(milesight_profile_sync.__file__).read_text(encoding="utf-8")
    assert "_device_management.ChirpStackDeviceManager(" in source
    assert "_profile_decoder.load_pinned_decoder(" in source
    assert not (
        Path(__file__).parents[1] / "dashboard" / "chirpstack" / "milesight_profile_client.py"
    ).exists()


def test_chirpstack_manager_owns_shared_profile_operations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Drive profile discovery, assignment, queue, and updates through the shared owner."""

    contract = sync_em300_di_profile.PROFILE_CONTRACT
    channel = object()
    applications = Mock()
    devices = Mock()
    profiles = Mock()
    tenants = Mock()
    events = object()
    applications.List.return_value = SimpleNamespace(
        result=[
            SimpleNamespace(id="app-z", name="Other"),
            SimpleNamespace(id="app-a", name=contract.application_name),
        ]
    )

    def listed_devices(request: object, **_kwargs: object) -> SimpleNamespace:
        """Return target and unrelated devices for the requested application."""

        if request.application_id == "app-a":
            return SimpleNamespace(
                result=[
                    SimpleNamespace(
                        device_profile_id="profile-id",
                        name=contract.device_name,
                        dev_eui=contract.dev_eui,
                    ),
                    SimpleNamespace(
                        device_profile_id="other-profile",
                        name="Ignored",
                        dev_eui="ffffffffffffffff",
                    ),
                ]
            )
        return SimpleNamespace(result=[])

    devices.List.side_effect = listed_devices
    complete_device = device_pb2.Device(
        dev_eui=contract.dev_eui,
        name=contract.device_name,
    )
    devices.Get.return_value = SimpleNamespace(device=complete_device)
    devices.GetQueue.return_value = SimpleNamespace(total_count=2)
    profile = device_profile_pb2.DeviceProfile(id="profile-id")
    profile_response = SimpleNamespace(device_profile=profile)
    profiles.List.return_value = SimpleNamespace(
        result=[
            SimpleNamespace(id="wrong", name="Prefix only"),
            SimpleNamespace(id="profile-id", name=contract.profile_name),
        ]
    )
    profiles.Get.return_value = profile_response
    tenants.Get.return_value = SimpleNamespace(
        tenant=SimpleNamespace(id="tenant-id", name="Iron Horse Vineyards")
    )
    monkeypatch.setattr(chirpstack_client.grpc, "insecure_channel", Mock(return_value=channel))
    monkeypatch.setattr(
        chirpstack_client.application_pb2_grpc,
        "ApplicationServiceStub",
        Mock(return_value=applications),
    )
    monkeypatch.setattr(
        chirpstack_client.device_pb2_grpc,
        "DeviceServiceStub",
        Mock(return_value=devices),
    )
    monkeypatch.setattr(
        chirpstack_client.device_profile_pb2_grpc,
        "DeviceProfileServiceStub",
        Mock(return_value=profiles),
    )
    monkeypatch.setattr(
        chirpstack_client.tenant_pb2_grpc,
        "TenantServiceStub",
        Mock(return_value=tenants),
    )
    monkeypatch.setattr(
        chirpstack_client.internal_pb2_grpc,
        "InternalServiceStub",
        Mock(return_value=events),
    )
    settings = ChirpStackSettings(
        api_url="http://chirpstack.example:8080",
        api_key="secret",
        tenant_id="tenant-id",
    )

    manager = ChirpStackDeviceManager(settings)
    recovery_client = ChirpStackClient(settings)

    assert issubclass(ChirpStackDeviceManager, ChirpStackDeviceClient)
    assert issubclass(ChirpStackDeviceManager, ChirpStackDeviceProfileClient)
    assert manager.channel is channel
    assert manager.tenant_identity() == {
        "id": "tenant-id",
        "name": "Iron Horse Vineyards",
    }
    assert recovery_client.tenant_name() == "Iron Horse Vineyards"
    assert "tenant" not in ChirpStackClient.__dict__
    assert "tenant" not in ChirpStackDeviceManager.__dict__
    assert recovery_client.events is events
    assert manager.queue_count(contract.dev_eui) == 2
    assert recovery_client.queue_count(contract.dev_eui) == 2
    assert "queue_count" not in ChirpStackClient.__dict__
    assert "queue_count" not in ChirpStackDeviceManager.__dict__
    assert devices.GetQueue.call_count == 2
    for call in devices.GetQueue.call_args_list:
        assert call.args[0].dev_eui == contract.dev_eui
        assert call.args[0].count_only is True
        assert call.kwargs == {
            "metadata": settings.metadata,
            "timeout": 20,
        }
    assert tenants.Get.call_count == 2
    for call in tenants.Get.call_args_list:
        assert call.args[0].id == "tenant-id"
        assert call.kwargs == {
            "metadata": settings.metadata,
            "timeout": 20,
        }
    assert manager.profile_response(contract.profile_name) is profile_response
    assert manager.get_profile("profile-id") is profile
    assert manager.assigned_devices("profile-id") == contract.expected_assignment()
    assert manager.inventory({contract.device_name: contract.dev_eui}) == {
        contract.device_name: complete_device
    }
    assert "application_items" not in ChirpStackDeviceManager.__dict__
    assert "device_items" not in ChirpStackDeviceManager.__dict__
    assert "application_device_items" not in ChirpStackDeviceManager.__dict__
    assert "_listed_devices" not in ChirpStackDeviceManager.__dict__
    assert "get_device" not in ChirpStackDeviceManager.__dict__
    assert "get_profile" not in ChirpStackDeviceManager.__dict__
    assert applications.List.call_count == 2
    for call in applications.List.call_args_list:
        assert call.args[0] == chirpstack_client.application_pb2.ListApplicationsRequest(
            limit=100,
            tenant_id="tenant-id",
        )
        assert call.kwargs == {
            "metadata": settings.metadata,
            "timeout": 20,
        }
    assert [call.args[0].application_id for call in devices.List.call_args_list] == [
        "app-z",
        "app-a",
        "app-z",
        "app-a",
    ]
    for call in devices.List.call_args_list:
        assert call.args[0].limit == 100
        assert call.kwargs == {
            "metadata": settings.metadata,
            "timeout": 20,
        }
    devices.Get.assert_called_once_with(
        chirpstack_client.device_pb2.GetDeviceRequest(dev_eui=contract.dev_eui),
        metadata=settings.metadata,
        timeout=20,
    )
    assert "GetDeviceRequest" not in Path(device_management.__file__).read_text(
        encoding="utf-8"
    )
    assert (
        Path(device_management.__file__)
        .read_text(encoding="utf-8")
        .count("GetDeviceProfileRequest")
        == 1
    )
    manager.update_profile(profile)
    assert profiles.Update.call_args.args[0].device_profile == profile

    profiles.List.return_value = SimpleNamespace(result=[])
    with pytest.raises(ValueError, match="Expected one EM300-DI profile, found 0"):
        manager.profile_response(contract.profile_name)


def test_cli_writes_report_and_returns_operational_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep shared report output and device-labeled failure behavior stable."""

    contract = sync_em300_di_profile.PROFILE_CONTRACT
    validator = sync_em300_di_profile.validate_decoder
    manager = object()
    monkeypatch.setattr(milesight_profile_sync, "load_settings", lambda _path: "settings")
    monkeypatch.setattr(
        milesight_profile_sync._device_management,
        "ChirpStackDeviceManager",
        lambda settings: manager,
    )
    monkeypatch.setattr(
        milesight_profile_sync,
        "prepare_profile",
        lambda selected, selected_contract, **_kwargs: {
            "operation": selected_contract.operation,
            "updated": False,
        },
    )
    report_path = tmp_path / "report.json"

    assert (
        run_profile_sync_cli(
            contract,
            validator,
            ["--report", str(report_path)],
        )
        == 0
    )
    assert json.loads(report_path.read_text(encoding="utf-8"))["updated"] is False
    assert json.loads(capsys.readouterr().out)["operation"] == contract.operation

    def raise_error(
        _manager: object,
        _contract: object,
        **_kwargs: object,
    ) -> dict[str, object]:
        """Raise the operational error handled by the shared CLI."""

        raise ValueError("profile drift")

    monkeypatch.setattr(milesight_profile_sync, "prepare_profile", raise_error)
    assert run_profile_sync_cli(contract, validator, []) == 1
    assert "EM300-DI profile synchronization failed: profile drift" in capsys.readouterr().err


def test_device_commands_do_not_forward_shared_profile_operations() -> None:
    """Keep shared operations directly owned instead of preserving command facades."""

    removed_names = {
        "decode_payload",
        "load_official_decoder",
        "prepare_profile",
        "ProfileManager",
        "Em300ProfileManager",
        "Em500PpProfileManager",
        "MilesightProfileContract",
        "execute_decoder",
        "execute_decoder_samples",
    }
    for module in (sync_em300_di_profile, sync_em500_pp_profile):
        assert removed_names.isdisjoint(vars(module))


@pytest.mark.parametrize(
    "module",
    (sync_em300_di_profile, sync_em500_pp_profile),
)
def test_device_main_delegates_to_shared_cli(
    module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep each module entrypoint bound to its own contract and validator."""

    delegated: list[tuple[object, object]] = []

    def fake_cli(contract: object, validator: object) -> int:
        """Capture the device-specific values delegated by ``main``."""

        delegated.append((contract, validator))
        return 23

    monkeypatch.setattr(module, "run_profile_sync_cli", fake_cli)
    assert module.main() == 23
    assert delegated == [(module.PROFILE_CONTRACT, module.validate_decoder)]
