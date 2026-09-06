"""Persist replay sink snapshots and guarded direct-integration cutovers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any
from uuid import UUID

from dashboard.chirpstack.local_archive import postgres_connection
from dashboard.chirpstack.local_archive.delivery_contracts import (
    DeviceIntegrations,
    device_integrations_from_row,
    integration_snapshots_from_rows,
)
from dashboard.chirpstack.local_archive.schema import SCHEMA


class ArchiveIntegrationRepository:
    """Own credential-bearing integration reads, snapshots, and rollback persistence.

    Attributes:
        archive_dsn: Local archive database containing snapshots and cutover backups.
        core_dsn: ChirpStack core database containing current direct integrations.
    """

    def __init__(self, archive_dsn: str, core_dsn: str) -> None:
        """Bind the repository to the archive and the ChirpStack core databases.

        Args:
            archive_dsn: Connection string for the local archive database.
            core_dsn: Connection string for the ChirpStack core database.
        """

        self.archive_dsn = archive_dsn
        self.core_dsn = core_dsn

    def device_integrations(self, dev_eui: str) -> DeviceIntegrations:
        """Read one device snapshot, refreshing it once when absent.

        Args:
            dev_eui: Lower- or upper-case hexadecimal device identifier.

        Returns:
            Durable device variables and sink configurations.

        Raises:
            ValueError: If the device or its integration configuration remains absent.
        """

        integrations = self._local_device_integrations(dev_eui)
        if integrations is not None:
            return integrations
        self.snapshot_integrations(dev_eui=dev_eui)
        integrations = self._local_device_integrations(dev_eui)
        if integrations is None:
            raise ValueError(f"no ChirpStack device or integrations for DevEUI {dev_eui}")
        return integrations

    def snapshot_integrations(self, *, dev_eui: str | None = None) -> int:
        """Merge current ChirpStack sink credentials into the durable local archive.

        Args:
            dev_eui: Optional hexadecimal device identifier restricting the refresh.

        Returns:
            Number of device snapshots inserted or refreshed.
        """

        with (
            postgres_connection.open_postgres_connection(self.core_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                select
                    encode(device.dev_eui, 'hex'),
                    device.application_id,
                    device.variables,
                    integration.kind,
                    integration.configuration
                from public.device as device
                join public.application_integration as integration
                  on integration.application_id = device.application_id
                where %s::text is null or device.dev_eui = decode(%s, 'hex')
                order by device.dev_eui, integration.kind
                """,
                (dev_eui, dev_eui),
            )
            rows = list(cursor)
        snapshots = integration_snapshots_from_rows(rows)
        if not snapshots:
            return 0

        from psycopg2.extras import Json

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            for row_dev_eui, (application_id, variables, configurations) in snapshots.items():
                cursor.execute(
                    f"""
                    insert into {SCHEMA}.sink_configurations (
                        dev_eui, application_id, variables, configurations
                    ) values (%s, %s, %s, %s)
                    on conflict (dev_eui) do update set
                        application_id = excluded.application_id,
                        variables = {SCHEMA}.sink_configurations.variables
                            || excluded.variables,
                        configurations = {SCHEMA}.sink_configurations.configurations
                            || excluded.configurations,
                        refreshed_at = now()
                    """,
                    (
                        row_dev_eui,
                        application_id,
                        Json(variables),
                        Json(configurations),
                    ),
                )
        return len(snapshots)

    def read_direct_integrations(self, kinds: Sequence[str]) -> list[tuple[Any, ...]]:
        """Read the exact direct integration rows selected for a cutover.

        Args:
            kinds: ChirpStack integration kinds included in the ownership transfer.

        Returns:
            Credential-bearing rows in stable kind/application order.
        """

        with (
            postgres_connection.open_postgres_connection(self.core_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                select application_id, kind, created_at, updated_at, configuration
                from public.application_integration
                where kind = any(%s::text[])
                order by kind, application_id
                """,
                (list(kinds),),
            )
            return list(cursor)

    def backup_direct_integrations(
        self,
        *,
        cutover_id: UUID,
        rows: Iterable[tuple[Any, ...]],
    ) -> int:
        """Persist one credential-bearing rollback set in the local archive.

        Args:
            cutover_id: Unique identity for the guarded ownership transfer.
            rows: Exact core-database integration rows selected for removal.

        Returns:
            Total persisted rows for the cutover identity.
        """

        from psycopg2.extras import Json

        materialized = list(rows)
        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            for application_id, kind, created_at, updated_at, configuration in materialized:
                cursor.execute(
                    f"""
                    insert into {SCHEMA}.integration_cutover_backups (
                        cutover_id, application_id, kind, created_at, updated_at, configuration
                    ) values (%s, %s, %s, %s, %s, %s)
                    on conflict (cutover_id, application_id, kind) do nothing
                    """,
                    (
                        cutover_id,
                        application_id,
                        kind,
                        created_at,
                        updated_at,
                        Json(dict(configuration)),
                    ),
                )
            cursor.execute(
                f"""
                select count(*)
                from {SCHEMA}.integration_cutover_backups
                where cutover_id = %s
                """,
                (cutover_id,),
            )
            return int(cursor.fetchone()[0])

    def delete_direct_integrations(
        self,
        kinds: Sequence[str],
        *,
        expected_rows: int,
    ) -> int:
        """Delete one unchanged, completely backed-up direct integration inventory.

        Args:
            kinds: ChirpStack integration kinds included in the ownership transfer.
            expected_rows: Exact live row count frozen before deletion.

        Returns:
            Number of deleted direct integrations.

        Raises:
            ValueError: If the live inventory changed after it was frozen.
        """

        with (
            postgres_connection.open_postgres_connection(self.core_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                select count(*)
                from public.application_integration
                where kind = any(%s::text[])
                """,
                (list(kinds),),
            )
            found = int(cursor.fetchone()[0])
            if found != expected_rows:
                raise ValueError(
                    "direct integration inventory changed: "
                    f"expected {expected_rows}, found {found}"
                )
            cursor.execute(
                """
                delete from public.application_integration
                where kind = any(%s::text[])
                """,
                (list(kinds),),
            )
            return int(cursor.rowcount)

    def restore_direct_integrations(self, *, cutover_id: UUID) -> int:
        """Restore one exact rollback set into ChirpStack's core database.

        Args:
            cutover_id: Identity of the durable backup set to restore.

        Returns:
            Number of restored integration rows.

        Raises:
            ValueError: If no backup exists for the cutover identity.
        """

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                f"""
                select application_id, kind, created_at, updated_at, configuration
                from {SCHEMA}.integration_cutover_backups
                where cutover_id = %s
                order by kind, application_id
                """,
                (cutover_id,),
            )
            rows = list(cursor)
        if not rows:
            raise ValueError(f"no integration backup exists for cutover {cutover_id}")

        from psycopg2.extras import Json

        with (
            postgres_connection.open_postgres_connection(self.core_dsn) as connection,
            connection.cursor() as cursor,
        ):
            for application_id, kind, created_at, updated_at, configuration in rows:
                cursor.execute(
                    """
                    insert into public.application_integration (
                        application_id, kind, created_at, updated_at, configuration
                    ) values (%s, %s, %s, %s, %s)
                    on conflict (application_id, kind) do update set
                        created_at = excluded.created_at,
                        updated_at = excluded.updated_at,
                        configuration = excluded.configuration
                    """,
                    (
                        application_id,
                        kind,
                        created_at,
                        updated_at,
                        Json(dict(configuration)),
                    ),
                )
        return len(rows)

    def _local_device_integrations(self, dev_eui: str) -> DeviceIntegrations | None:
        """Read one durable snapshot without triggering a refresh."""

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                f"""
                select variables, configurations
                from {SCHEMA}.sink_configurations
                where dev_eui = %s
                """,
                (dev_eui.lower(),),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        return device_integrations_from_row(row)


__all__ = ["ArchiveIntegrationRepository"]
