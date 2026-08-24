"""Provide direct ChirpStack device and profile management operations.

This module owns the authenticated gRPC resource boundary shared by fleet-specific
commands and profile-maintenance tools. Policy such as target allowlists and mutation
plans belongs to the calling module.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from chirpstack_api.api import application_pb2
from chirpstack_api.api import device_pb2, device_pb2_grpc
from chirpstack_api.api import device_profile_pb2, device_profile_pb2_grpc
from chirpstack_api.api import tenant_pb2, tenant_pb2_grpc
from google.protobuf import empty_pb2

from dashboard.chirpstack.client import ChirpStackApplicationClient, ChirpStackSettings


class ChirpStackDeviceManager(ChirpStackApplicationClient):
    """Read and mutate tenant devices and device profiles through ChirpStack gRPC.

    The manager preserves complete protobuf resources during updates. Callers own
    target selection, safety policy, rollback, and post-mutation verification.

    Args:
        settings: Authenticated ChirpStack endpoint and tenant configuration.
    """

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Create device, profile, and tenant stubs on the shared transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        super().__init__(settings)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)
        self.tenants = tenant_pb2_grpc.TenantServiceStub(self.channel)

    def _listed_devices(self) -> Iterator[tuple[str, device_pb2.DeviceListItem]]:
        """Yield tenant application names and their listed devices in server order."""

        applications = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        for application in applications.result:
            devices = self.devices.List(
                device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            for device in devices.result:
                yield application.name, device

    def inventory(
        self,
        expected_devices: Mapping[str, str],
    ) -> dict[str, device_pb2.Device]:
        """Return complete devices after validating an exact name-to-DevEUI contract.

        Args:
            expected_devices: Device display names mapped to their required DevEUIs.

        Returns:
            Complete device resources keyed by display name.

        Raises:
            ValueError: If a named device has a different DevEUI or is missing.
        """

        found: dict[str, device_pb2.Device] = {}
        for _application_name, item in self._listed_devices():
            expected_dev_eui = expected_devices.get(item.name)
            if expected_dev_eui is None:
                continue
            if item.dev_eui != expected_dev_eui:
                raise ValueError(f"DevEUI mismatch for {item.name}")
            found[item.name] = self.devices.Get(
                device_pb2.GetDeviceRequest(dev_eui=item.dev_eui),
                metadata=self.settings.metadata,
                timeout=20,
            ).device
        missing = sorted(set(expected_devices) - set(found))
        if missing:
            raise ValueError(f"Missing ChirpStack targets: {', '.join(missing)}")
        return found

    def tenant_identity(self) -> dict[str, str]:
        """Return the configured tenant's stable identifier and display name."""

        tenant = self.tenants.Get(
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).tenant
        return {"id": tenant.id, "name": tenant.name}

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return every tenant device assigned to one profile.

        Args:
            profile_id: Device-profile identifier to match.

        Returns:
            Application, device, and DevEUI records sorted by DevEUI.
        """

        assigned = [
            {
                "application_name": application_name,
                "device_name": device.name,
                "dev_eui": device.dev_eui,
            }
            for application_name, device in self._listed_devices()
            if device.device_profile_id == profile_id
        ]
        return sorted(assigned, key=lambda item: item["dev_eui"])

    def queue_count(self, dev_eui: str) -> int:
        """Return the current application-downlink queue size for a device.

        Args:
            dev_eui: Canonical hexadecimal device EUI.

        Returns:
            Number of queued application downlinks.
        """

        return self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=dev_eui, count_only=True),
            metadata=self.settings.metadata,
            timeout=20,
        ).total_count

    def get_profile(self, profile_id: str) -> device_profile_pb2.DeviceProfile:
        """Return one complete device profile.

        Args:
            profile_id: ChirpStack device-profile identifier.

        Returns:
            The complete device-profile resource.
        """

        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).device_profile

    def profile_response(
        self,
        profile_name: str,
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the sole exact-name profile with its server timestamps.

        Args:
            profile_name: Exact device-profile display name.

        Returns:
            Complete profile response, including creation and update timestamps.

        Raises:
            ValueError: If the tenant does not expose exactly one matching profile.
        """

        matches = self._named_profile_summaries(profile_name)
        if len(matches) != 1:
            raise ValueError(f"Expected one {profile_name} profile, found {len(matches)}")
        return self.profiles.Get(
            device_profile_pb2.GetDeviceProfileRequest(id=matches[0].id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def _named_profile_summaries(
        self,
        name: str,
    ) -> list[device_profile_pb2.DeviceProfileListItem]:
        """Return exact-name profile summaries in ChirpStack response order."""

        listed = self.profiles.List(
            device_profile_pb2.ListDeviceProfilesRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
                search=name,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return [item for item in listed.result if item.name == name]

    def named_profiles(self, name: str) -> list[device_profile_pb2.DeviceProfile]:
        """Return tenant profiles whose names exactly match a display name.

        Args:
            name: Exact profile display name to match after server-side search.

        Returns:
            Complete matching profiles in ChirpStack response order.
        """

        return [self.get_profile(item.id) for item in self._named_profile_summaries(name)]

    def adr_algorithms(self) -> dict[str, str]:
        """Return registered ADR algorithm IDs mapped to display names."""

        response = self.profiles.ListAdrAlgorithms(
            empty_pb2.Empty(),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return {item.id: item.name for item in response.result}

    def create_profile(self, profile: device_profile_pb2.DeviceProfile) -> str:
        """Create a complete device-profile resource.

        Args:
            profile: Fully populated profile to persist.

        Returns:
            Identifier assigned to the new profile.
        """

        return self.profiles.Create(
            device_profile_pb2.CreateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        ).id

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Replace a complete device profile without dropping codec fields.

        Args:
            profile: Fully populated profile containing the identifier to update.
        """

        self.profiles.Update(
            device_profile_pb2.UpdateDeviceProfileRequest(device_profile=profile),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def delete_profile(self, profile_id: str) -> None:
        """Delete one exact device profile.

        Args:
            profile_id: Identifier of the profile to delete.
        """

        self.profiles.Delete(
            device_profile_pb2.DeleteDeviceProfileRequest(id=profile_id),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def update_device(self, device: device_pb2.Device) -> None:
        """Replace a complete device resource.

        Args:
            device: Fully populated device containing the DevEUI to update.
        """

        self.devices.Update(
            device_pb2.UpdateDeviceRequest(device=device),
            metadata=self.settings.metadata,
            timeout=20,
        )


__all__ = ["ChirpStackDeviceManager"]
