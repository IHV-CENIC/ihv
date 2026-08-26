"""Own ChirpStack application-integration inventory and mutation transport.

The integration synchronizers, live probes, audits, and backfills share this authenticated
application-service client while retaining their operation-specific validation and rollback
policies.
"""

from __future__ import annotations

from dataclasses import dataclass

from chirpstack_api.api import application_pb2

from dashboard.chirpstack.client import ChirpStackApplicationClient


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


class ChirpStackIntegrationClient(ChirpStackApplicationClient):
    """Own typed integration inventory, detail reads, and mutation requests.

    The inherited application-service channel supplies one authenticated transport for every
    operation. Higher-level workflows remain responsible for desired-state construction,
    preflight checks, verification, rollback sequencing, and credential-free reports.
    """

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


__all__ = ["ApplicationIntegrationInventory", "ChirpStackIntegrationClient"]
