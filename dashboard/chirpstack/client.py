"""Own authenticated ChirpStack gRPC setup and reusable resource reads."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Protocol, TypeVar
from urllib.parse import urlsplit

import grpc
from chirpstack_api.api import application_pb2, application_pb2_grpc
from chirpstack_api.api import device_pb2, device_pb2_grpc
from chirpstack_api.api import device_profile_pb2, device_profile_pb2_grpc
from chirpstack_api.api import internal_pb2, internal_pb2_grpc
from chirpstack_api.api import tenant_pb2, tenant_pb2_grpc

from dashboard.chirpstack.history_recovery import DownlinkQuery


_ResponseT = TypeVar("_ResponseT")
_RPC_TIMEOUT_SECONDS = 20


class DeviceEventStream(Protocol):
    """Iterate ChirpStack device events and cancel the underlying subscription.

    A bounded stream yields the retained recent events and then live ones until its
    deadline expires. A caller that stops early must cancel, so the subscription does
    not stay open against ChirpStack.
    """

    def __iter__(self) -> Iterator[Any]:
        """Yield each device event as ChirpStack emits it."""

    def cancel(self) -> None:
        """Close the subscription and release the deadline."""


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
    """Own one authenticated channel and tenant-scoped application reads.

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

    def call_rpc(
        self,
        operation: Callable[..., _ResponseT],
        request: object,
        *,
        timeout: float = _RPC_TIMEOUT_SECONDS,
    ) -> _ResponseT:
        """Invoke one ChirpStack RPC with the shared authentication and deadline contract.

        Args:
            operation: Generated gRPC callable for the requested service operation.
            request: Operation-specific protobuf request.
            timeout: Request deadline in seconds. Ordinary resource calls use the shared
                20-second default; streaming callers may provide their bounded deadline.

        Returns:
            The operation-specific protobuf response or stream returned by ChirpStack.

        Raises:
            grpc.RpcError: If ChirpStack rejects the request or the deadline expires.
        """

        return operation(
            request,
            metadata=self.settings.metadata,
            timeout=timeout,
        )

    def application_items(self) -> list[application_pb2.ApplicationListItem]:
        """Return every configured tenant application in ChirpStack response order.

        Returns:
            Application summaries from the configured tenant's bounded inventory request.
        """

        response = self.call_rpc(
            self.applications.List,
            application_pb2.ListApplicationsRequest(
                limit=100,
                tenant_id=self.settings.tenant_id,
            ),
        )
        return list(response.result)

    def integration_items(
        self,
        application_id: str,
    ) -> list[application_pb2.IntegrationListItem]:
        """Return one application's integration summaries in ChirpStack response order.

        Args:
            application_id: Stable ChirpStack application identifier.

        Returns:
            Integration summaries from the application's bounded inventory request.
        """

        response = self.call_rpc(
            self.applications.ListIntegrations,
            application_pb2.ListIntegrationsRequest(application_id=application_id),
        )
        return list(response.result)


class ChirpStackDeviceClient(ChirpStackApplicationClient):
    """Own application, device, and tenant reads on one authenticated channel.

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

    def device_items(self, application_id: str) -> list[device_pb2.DeviceListItem]:
        """Return one application's device summaries in ChirpStack response order.

        Args:
            application_id: Stable ChirpStack application identifier.

        Returns:
            Device summaries from the application's bounded inventory request.
        """

        response = self.call_rpc(
            self.devices.List,
            device_pb2.ListDevicesRequest(limit=100, application_id=application_id),
        )
        return list(response.result)

    def application_device_items(
        self,
    ) -> Iterator[tuple[application_pb2.ApplicationListItem, device_pb2.DeviceListItem]]:
        """Yield every tenant application paired with each listed device.

        Yields:
            Application and device summaries in nested ChirpStack response order.
        """

        for application in self.application_items():
            for device in self.device_items(application.id):
                yield application, device

    def get_device(self, dev_eui: str) -> device_pb2.Device:
        """Return one complete ChirpStack device resource.

        Args:
            dev_eui: Canonical hexadecimal device EUI.

        Returns:
            Complete device resource from the bounded authenticated request.
        """

        return self.call_rpc(
            self.devices.Get,
            device_pb2.GetDeviceRequest(dev_eui=dev_eui),
        ).device

    def tenant(self) -> tenant_pb2.Tenant:
        """Return the configured tenant resource.

        Returns:
            Complete tenant resource from the bounded authenticated request.
        """

        return self.call_rpc(
            self.tenants.Get,
            tenant_pb2.GetTenantRequest(id=self.settings.tenant_id),
        ).tenant

    def queue_count(self, dev_eui: str) -> int:
        """Return the current application-downlink queue length for one device.

        Args:
            dev_eui: Canonical hexadecimal device EUI.

        Returns:
            Number of queued application downlinks.
        """

        return self.call_rpc(
            self.devices.GetQueue,
            device_pb2.GetDeviceQueueItemsRequest(dev_eui=dev_eui, count_only=True),
        ).total_count


class ChirpStackDeviceProfileClient(ChirpStackDeviceClient):
    """Add complete device-profile reads to the shared authenticated transport.

    Attributes:
        profiles: Device-profile service stub used for complete resource reads.
    """

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Add the device-profile service to the shared device transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        super().__init__(settings)
        self.profiles = device_profile_pb2_grpc.DeviceProfileServiceStub(self.channel)

    def get_profile(self, profile_id: str) -> device_profile_pb2.DeviceProfile:
        """Return one complete ChirpStack device profile.

        Args:
            profile_id: Stable ChirpStack device-profile identifier.

        Returns:
            Complete device-profile resource from the authenticated request.
        """

        return self.call_rpc(
            self.profiles.Get,
            device_profile_pb2.GetDeviceProfileRequest(id=profile_id),
        ).device_profile


class ChirpStackClient(ChirpStackDeviceProfileClient):
    """Expose bounded profile, tenant, queue, and live-event recovery operations."""

    def __init__(self, settings: ChirpStackSettings) -> None:
        """Add the live-event service to the shared device transport.

        Args:
            settings: Authenticated ChirpStack endpoint and tenant configuration.
        """

        super().__init__(settings)
        self.events = internal_pb2_grpc.InternalServiceStub(self.channel)

    def tenant_name(self) -> str:
        """Authenticate and return the configured tenant's display name.

        Returns:
            Display name of the configured ChirpStack tenant.
        """

        return self.tenant().name

    def enqueue(
        self,
        dev_eui: str,
        query: DownlinkQuery,
        *,
        confirmed: bool = False,
    ) -> str:
        """Append one query without flushing unrelated queue state.

        Args:
            dev_eui: Canonical hexadecimal device EUI.
            query: Validated downlink port and payload.
            confirmed: Whether ChirpStack should request device acknowledgement.

        Returns:
            Identifier assigned to the queued downlink.
        """

        response = self.call_rpc(
            self.devices.Enqueue,
            device_pb2.EnqueueDeviceQueueItemRequest(
                queue_item=device_pb2.DeviceQueueItem(
                    dev_eui=dev_eui,
                    confirmed=confirmed,
                    f_port=query.f_port,
                    data=query.payload,
                )
            ),
        )
        return response.id

    def stream_device_events(self, dev_eui: str, *, timeout: float) -> DeviceEventStream:
        """Return ChirpStack's retained recent and live events with a deadline.

        Args:
            dev_eui: Canonical hexadecimal device EUI.
            timeout: Bounded stream deadline in seconds.

        Returns:
            ChirpStack event stream for the requested device.
        """

        return self.call_rpc(
            self.events.StreamDeviceEvents,
            internal_pb2.StreamDeviceEventsRequest(dev_eui=dev_eui),
            timeout=timeout,
        )


__all__ = [
    "ChirpStackApplicationClient",
    "ChirpStackClient",
    "ChirpStackDeviceClient",
    "ChirpStackDeviceProfileClient",
    "ChirpStackSettings",
    "DeviceEventStream",
    "load_settings",
]
