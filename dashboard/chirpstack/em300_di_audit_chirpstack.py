"""Collect secret-redacted ChirpStack evidence for the canonical EM300-DI device."""

from __future__ import annotations

from typing import Any

from chirpstack_api.api import (
    application_pb2,
    application_pb2_grpc,
    device_pb2,
    device_profile_pb2,
    device_profile_pb2_grpc,
    tenant_pb2,
    tenant_pb2_grpc,
)

from dashboard.chirpstack.client import ChirpStackClient, ChirpStackSettings
from dashboard.chirpstack.em300_di_audit_contract import (
    DEVICE_NAME,
    DEV_EUI,
    THINGSBOARD_ACCESS_TOKEN_VARIABLE,
)


def _timestamp(value: object) -> str | None:
    """Return a populated protobuf timestamp as RFC 3339 UTC text.

    Args:
        value: Protobuf timestamp-like object.

    Returns:
        UTC timestamp text, or ``None`` when the timestamp is unset.
    """

    if not getattr(value, "seconds", 0):
        return None
    return value.ToJsonString()


def _timestamp_ms(value: object) -> int | None:
    """Return a populated protobuf timestamp as Unix milliseconds.

    Args:
        value: Protobuf timestamp-like object.

    Returns:
        Unix milliseconds, or ``None`` when the timestamp is unset.
    """

    seconds = getattr(value, "seconds", 0)
    if not seconds:
        return None
    nanos = getattr(value, "nanos", 0)
    return seconds * 1000 + nanos // 1_000_000


def _enum_name(message: object, field_name: str, value: int) -> str:
    """Resolve one protobuf enum field without generated enum aliases.

    Args:
        message: Protobuf message that owns the enum field.
        field_name: Descriptor field containing the enum.
        value: Numeric enum value to resolve.

    Returns:
        Generated enum member name.
    """

    field = message.DESCRIPTOR.fields_by_name[field_name]
    return field.enum_type.values_by_number[value].name


class ChirpStackEm300Reader:
    """Read the EM300-DI and its integration contracts without mutating them.

    Attributes:
        settings: Tenant and authentication settings used for bounded gRPC calls.
        client: Shared ChirpStack device and queue client.
    """

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Create provider stubs for the configured ChirpStack tenant.

        Args:
            settings: Secret-backed tenant connection settings.
        """

        self.settings = settings
        self.client = ChirpStackClient(settings)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.client.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.client.channel)
        self.tenants = tenant_pb2_grpc.TenantServiceStub(self.client.channel)

    def _application_items(self) -> list[application_pb2.ApplicationListItem]:
        """Return all configured applications for the selected tenant."""

        response = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return list(response.result)

    def _device(
        self, application_id: str
    ) -> tuple[device_pb2.DeviceListItem, device_pb2.Device]:
        """Return the canonical target list item and complete device resource.

        Args:
            application_id: ChirpStack application expected to own the EM300-DI.

        Returns:
            Matched list item and its full device resource.

        Raises:
            ValueError: If the canonical name and DevEUI do not identify exactly one device.
        """

        response = self.client.devices.List(
            device_pb2.ListDevicesRequest(limit=100, application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        )
        matches = [item for item in response.result if item.dev_eui == DEV_EUI]
        if len(matches) != 1 or matches[0].name != DEVICE_NAME:
            raise ValueError("Expected one EM300-DI with the canonical DevEUI")
        item = matches[0]
        device = self.client.devices.Get(
            device_pb2.GetDeviceRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device
        return item, device

    def _token_collisions(
        self,
        applications: list[application_pb2.ApplicationListItem],
        target: device_pb2.Device,
    ) -> list[str]:
        """Return peers that incorrectly reuse the target ThingsBoard token.

        Args:
            applications: Applications whose devices must be checked.
            target: Canonical EM300-DI device containing the target token.

        Returns:
            Names of peer devices with the same token, in stable order.

        Raises:
            ValueError: If the target has no ThingsBoard access-token variable.
        """

        target_token = target.variables.get(THINGSBOARD_ACCESS_TOKEN_VARIABLE)
        if not target_token:
            raise ValueError("EM300-DI has no ThingsBoard access-token variable")
        collisions: list[str] = []
        for application in applications:
            listed = self.client.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for item in listed.result:
                if item.dev_eui == DEV_EUI:
                    continue
                peer = self.client.devices.Get(
                    device_pb2.GetDeviceRequest(dev_eui=item.dev_eui),
                    metadata=self.settings.metadata,
                    timeout=20,
                ).device
                if peer.variables.get(THINGSBOARD_ACCESS_TOKEN_VARIABLE) == target_token:
                    collisions.append(peer.name)
        return sorted(collisions)

    def collect(self) -> tuple[dict[str, Any], int]:
        """Collect redacted server state and the migrated last-seen epoch.

        Returns:
            JSON-compatible ChirpStack evidence and last-seen Unix milliseconds.

        Raises:
            ValueError: If canonical application, device, token, or timestamp invariants fail.
        """

        applications = self._application_items()
        tenant = self.tenants.Get(
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).tenant
        application_matches = [item for item in applications if item.name == DEVICE_NAME]
        if len(application_matches) != 1:
            raise ValueError(
                f"Expected one application named {DEVICE_NAME}, "
                f"found {len(application_matches)}"
            )
        application = application_matches[0]
        item, device = self._device(application.id)
        last_seen_ms = _timestamp_ms(item.last_seen_at)
        if last_seen_ms is None:
            raise ValueError("EM300-DI has no ChirpStack last-seen timestamp")
        activation = self.client.devices.GetActivation(
            device_pb2.GetDeviceActivationRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_activation
        keys = self.client.devices.GetKeys(
            device_pb2.GetDeviceKeysRequest(dev_eui=DEV_EUI),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_keys
        profile = self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=device.device_profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_profile
        integrations = self.applications.ListIntegrations(
            application_pb2.ListIntegrationsRequest(application_id=application.id),
            metadata=self.settings.metadata,
            timeout=20,
        )
        integration_kind = application_pb2.IntegrationListItem.DESCRIPTOR.fields_by_name[
            "kind"
        ].enum_type
        integration_names = sorted(
            integration_kind.values_by_number[item.kind].name for item in integrations.result
        )
        return (
            {
                "tenant": {"id": tenant.id, "name": tenant.name},
                "application": application.name,
                "application_id": application.id,
                "name": item.name,
                "dev_eui": item.dev_eui,
                "last_seen_at": _timestamp(item.last_seen_at),
                "is_disabled": device.is_disabled,
                "device_profile": {
                    "name": profile.name,
                    "region": _enum_name(profile, "region", profile.region),
                    "mac_version": _enum_name(profile, "mac_version", profile.mac_version),
                    "supports_otaa": profile.supports_otaa,
                    "supports_class_b": profile.supports_class_b,
                    "supports_class_c": profile.supports_class_c,
                    "uplink_interval_seconds": profile.uplink_interval,
                },
                "join_eui": device.join_eui,
                "otaa_keys_configured": bool(keys.nwk_key or keys.app_key),
                "retained_activation": bool(activation.dev_addr),
                "retained_activation_frame_counters": {
                    "f_cnt_up": activation.f_cnt_up,
                    "n_f_cnt_down": activation.n_f_cnt_down,
                    "a_f_cnt_down": activation.a_f_cnt_down,
                },
                "last_status": {
                    "battery_level_percent": round(item.device_status.battery_level, 2),
                    "margin_db": item.device_status.margin,
                },
                "queue_count": self.client.queue_count(DEV_EUI),
                "integrations": integration_names,
                "thingsboard_access_token_configured": True,
                "thingsboard_access_token_collision_devices": self._token_collisions(
                    applications, device
                ),
            },
            last_seen_ms,
        )


__all__ = ["ChirpStackEm300Reader"]
