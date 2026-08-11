"""Provide direct ChirpStack gRPC access for one Milesight profile contract."""

from __future__ import annotations

import grpc
from chirpstack_api.api import (
    application_pb2,
    application_pb2_grpc,
    device_pb2,
    device_pb2_grpc,
    device_profile_pb2,
    device_profile_pb2_grpc,
    tenant_pb2,
    tenant_pb2_grpc,
)

from dashboard.chirpstack.client import ChirpStackSettings
from dashboard.chirpstack.milesight_profile_contracts import MilesightProfileContract


class ChirpStackProfileManager:
    """Bind profile lookup, assignment, queue, and update calls to one contract."""

    def __init__(
        self,
        settings: ChirpStackSettings,
        contract: MilesightProfileContract,
    ) -> None:
        """Create gRPC service clients for the configured tenant and profile contract."""

        self.settings = settings
        self.contract = contract
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)
        self.tenants = tenant_pb2_grpc.TenantServiceStub(self.channel)

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable ID and display name."""

        tenant = self.tenants.Get(
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).tenant
        return {"id": tenant.id, "name": tenant.name}

    def profile_response(self) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the sole profile whose name exactly matches the contract.

        Raises:
            ValueError: If the tenant does not expose exactly one matching profile.
        """

        listed = self.profiles.List(
            device_profile_pb2.ListDeviceProfilesRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
                search=self.contract.profile_name,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        matches = [item for item in listed.result if item.name == self.contract.profile_name]
        if len(matches) != 1:
            raise ValueError(
                f"Expected one {self.contract.profile_name} profile, found {len(matches)}"
            )
        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=matches[0].id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every tenant device assigned to the specified profile."""

        applications = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        assigned: list[dict[str, str]] = []
        for application in applications.result:
            devices = self.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for device in devices.result:
                if device.device_profile_id == profile_id:
                    assigned.append(
                        {
                            "application_name": application.name,
                            "device_name": device.name,
                            "dev_eui": device.dev_eui,
                        }
                    )
        return sorted(assigned, key=lambda item: item["dev_eui"])

    def queue_count(self) -> int:
        """Return the target device's pending downlink count."""

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(
                dev_eui=self.contract.dev_eui,
                count_only=True,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        ).total_count

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace the complete profile while preserving every unrelated field."""

        self.profiles.Update(
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        )


__all__ = ["ChirpStackProfileManager"]
