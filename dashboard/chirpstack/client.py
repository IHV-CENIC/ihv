"""Own authenticated ChirpStack gRPC setup, integration, and queue operations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
from pathlib import Path
from urllib.parse import urlsplit

import grpc
from chirpstack_api.api import application_pb2, application_pb2_grpc
from chirpstack_api.api import device_pb2, device_pb2_grpc
from chirpstack_api.api import internal_pb2, internal_pb2_grpc
from chirpstack_api.api import tenant_pb2, tenant_pb2_grpc

from dashboard.chirpstack.history_recovery import DownlinkQuery


@dataclass(frozen=True)
class ChirpStackSettings:
    """Hold the three secret-backed values required by tenant gRPC calls."""

    api_url: str
    api_key: str
    tenant_id: str

    @property
    def endpoint(self) -> str:
        """Return the host and port accepted by ``grpc.insecure_channel``."""

        endpoint = urlsplit(self.api_url).netloc
        if not endpoint:
            raise ValueError("CHIRPSTACK_API_URL must include a host and port")
        return endpoint

    @property
    def metadata(self) -> tuple[tuple[str, str], ...]:
        """Return bearer metadata without exposing it in reports."""

        return (("authorization", f"Bearer {self.api_key}"),)


@dataclass(frozen=True)
class ApplicationIntegrationInventory:
    """Describe the integration kinds configured for one ChirpStack application.

    Attributes:
        application_name: ChirpStack display name in the service response.
        application_id: Stable ChirpStack application identifier.
        integration_kind_numbers: Raw protobuf enum values returned by ChirpStack.
    """

    application_name: str
    application_id: str
    integration_kind_numbers: tuple[int, ...]

    @property
    def integration_kind_names(self) -> tuple[str, ...]:
        """Return stable protobuf enum names for the configured integrations."""

        kind_enum = application_pb2.IntegrationListItem.DESCRIPTOR.fields_by_name[
            "kind"
        ].enum_type
        return tuple(
            sorted(
                kind_enum.values_by_number[kind].name for kind in self.integration_kind_numbers
            )
        )


def load_settings(
    path: Path,
    *,
    environ: Mapping[str, str] | None = None,
) -> ChirpStackSettings:
    """Load ChirpStack settings from process overrides and a literal dotenv file."""

    process = os.environ if environ is None else environ
    values: dict[str, str] = {}
    if path.is_file():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip().strip("'\"")
    required = ("CHIRPSTACK_API_URL", "CHIRPSTACK_API_KEY", "CHIRPSTACK_TENANT_ID")
    resolved = {name: process.get(name) or values.get(name, "") for name in required}
    missing = [name for name, value in resolved.items() if not value]
    if missing:
        raise ValueError(f"Missing ChirpStack settings: {', '.join(missing)}")
    return ChirpStackSettings(
        api_url=resolved["CHIRPSTACK_API_URL"],
        api_key=resolved["CHIRPSTACK_API_KEY"],
        tenant_id=resolved["CHIRPSTACK_TENANT_ID"],
    )


class ChirpStackApplicationClient:
    """Own one authenticated channel and all application-service transport.

    Attributes:
        settings: Secret-backed ChirpStack endpoint and tenant configuration.
        channel: Shared insecure gRPC channel to the cluster-internal ChirpStack endpoint.
        applications: Application-service stub authenticated through per-call metadata.
    """

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Create the shared application-service transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        self.settings = settings
        self.channel = grpc.insecure_channel(settings.endpoint)
        self.applications = application_pb2_grpc.ApplicationServiceStub(self.channel)

    def application_integration_inventory(
        self,
    ) -> list[ApplicationIntegrationInventory]:
        """Return each tenant application and its configured integration kinds.

        The returned application order matches ChirpStack's response. Protocol-specific client
        methods retain their filtering and presentation-order policies.

        Returns:
            Typed application identities and their configured integration-kind enum values.
        """

        response = self.applications.List(
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        inventory: list[ApplicationIntegrationInventory] = []
        for application in response.result:
            listed = self.applications.ListIntegrations(
                application_pb2.ListIntegrationsRequest(application_id=application.id),
                metadata=self.settings.metadata,
                timeout=20,
            )
            inventory.append(
                ApplicationIntegrationInventory(
                    application_name=application.name,
                    application_id=application.id,
                    integration_kind_numbers=tuple(item.kind for item in listed.result),
                )
            )
        return inventory

    def influxdb_integrations(
        self,
    ) -> list[tuple[str, application_pb2.InfluxDbIntegration]]:
        """Return configured InfluxDB integrations in application response order.

        Returns:
            Application names paired with complete InfluxDB integration details. Applications
            without that integration kind are omitted.
        """

        result: list[tuple[str, application_pb2.InfluxDbIntegration]] = []
        for application in self.application_integration_inventory():
            if application_pb2.INFLUX_DB not in application.integration_kind_numbers:
                continue
            result.append(
                (
                    application.application_name,
                    self.get_influxdb_integration(application.application_id),
                )
            )
        return result

    def http_integrations(
        self,
    ) -> list[tuple[str, str, application_pb2.HttpIntegration | None, tuple[str, ...]]]:
        """Return every application with its optional HTTP integration.

        Returns:
            Application name and ID, optional HTTP details, and all integration-kind names,
            sorted by application name.
        """

        result: list[
            tuple[str, str, application_pb2.HttpIntegration | None, tuple[str, ...]]
        ] = []
        for application in self.application_integration_inventory():
            integration = None
            if application_pb2.HTTP in application.integration_kind_numbers:
                integration = self.get_http_integration(application.application_id)
            result.append(
                (
                    application.application_name,
                    application.application_id,
                    integration,
                    application.integration_kind_names,
                )
            )
        return sorted(result, key=lambda item: item[0])

    def get_influxdb_integration(
        self,
        application_id: str,
    ) -> application_pb2.InfluxDbIntegration:
        """Return the configured InfluxDB integration for one application.

        Args:
            application_id: Stable ChirpStack application identifier.

        Returns:
            The complete InfluxDB integration returned by ChirpStack.
        """

        return self.applications.GetInfluxDbIntegration(
            application_pb2.GetInfluxDbIntegrationRequest(application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).integration

    def update_influxdb_integration(
        self,
        integration: application_pb2.InfluxDbIntegration,
    ) -> None:
        """Replace one application's InfluxDB integration.

        Args:
            integration: Complete desired integration, including its application identifier.
        """

        self.applications.UpdateInfluxDbIntegration(
            application_pb2.UpdateInfluxDbIntegrationRequest(integration=integration),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def get_http_integration(
        self,
        application_id: str,
    ) -> application_pb2.HttpIntegration:
        """Return the configured HTTP integration for one application.

        Args:
            application_id: Stable ChirpStack application identifier.

        Returns:
            The complete HTTP integration returned by ChirpStack.
        """

        return self.applications.GetHttpIntegration(
            application_pb2.GetHttpIntegrationRequest(application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        ).integration

    def create_http_integration(
        self,
        integration: application_pb2.HttpIntegration,
    ) -> None:
        """Create an HTTP integration for one application.

        Args:
            integration: Complete desired integration, including its application identifier.
        """

        self.applications.CreateHttpIntegration(
            application_pb2.CreateHttpIntegrationRequest(integration=integration),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def update_http_integration(
        self,
        integration: application_pb2.HttpIntegration,
    ) -> None:
        """Replace one application's HTTP integration.

        Args:
            integration: Complete desired integration, including its application identifier.
        """

        self.applications.UpdateHttpIntegration(
            application_pb2.UpdateHttpIntegrationRequest(integration=integration),
            metadata=self.settings.metadata,
            timeout=20,
        )

    def delete_http_integration(self, application_id: str) -> None:
        """Delete one application's HTTP integration.

        Args:
            application_id: Stable ChirpStack application identifier.
        """

        self.applications.DeleteHttpIntegration(
            application_pb2.DeleteHttpIntegrationRequest(application_id=application_id),
            metadata=self.settings.metadata,
            timeout=20,
        )


class ChirpStackDeviceClient(ChirpStackApplicationClient):
    """Own application, device, and tenant stubs on one authenticated channel.

    Attributes:
        devices: Device-service stub used for inventory and queue operations.
        tenants: Tenant-service stub used for tenant identity operations.
    """

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Create the shared application, device, and tenant transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        super().__init__(settings)
        self.devices = device_pb2_grpc.DeviceServiceStub(self.channel)
        self.tenants = tenant_pb2_grpc.TenantServiceStub(self.channel)


class ChirpStackClient(ChirpStackDeviceClient):
    """Expose bounded tenant, queue, and live-event operations used for recovery."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Add the live-event service to the shared device transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        super().__init__(settings)
        self.events = internal_pb2_grpc.InternalServiceStub(self.channel)

    def tenant_name(self) -> str:
        """Authenticate and return the configured tenant's display name."""

        response = self.tenants.Get(
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return response.tenant.name

    def queue_count(self, dev_eui: str) -> int:
        """Return the current application-downlink queue length for one device."""

        response = self.devices.GetQueue(
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=dev_eui, count_only=True),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return response.total_count

    def enqueue(
        self,
        dev_eui: str,
        query: DownlinkQuery,
        *,
        confirmed: bool = False,
    ) -> str:
        """Append one query without flushing unrelated queue state."""

        response = self.devices.Enqueue(
            device_pb2.EnqueueDeviceQueueItemRequest(
                queue_item=device_pb2.DeviceQueueItem(
                    dev_eui=dev_eui,
                    confirmed=confirmed,
                    f_port=query.f_port,
                    data=query.payload,
                )
            ),
            metadata=self.settings.metadata,
            timeout=20,
        )
        return response.id

    def stream_device_events(self, dev_eui: str, *, timeout: float) -> object:
        """Return ChirpStack's retained recent and live events with a deadline."""

        return self.events.StreamDeviceEvents(
            internal_pb2.StreamDeviceEventsRequest(dev_eui=dev_eui),
            metadata=self.settings.metadata,
            timeout=timeout,
        )


__all__ = [
    "ApplicationIntegrationInventory",
    "ChirpStackApplicationClient",
    "ChirpStackClient",
    "ChirpStackDeviceClient",
    "ChirpStackSettings",
    "load_settings",
]
