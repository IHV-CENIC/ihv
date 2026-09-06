"""Persist exact local-archive MQTT receipts before broker acknowledgement."""

from __future__ import annotations

from dashboard.chirpstack.local_archive import postgres_connection
from dashboard.chirpstack.local_archive.contracts import ApplicationEvent, GatewayEvent
from dashboard.chirpstack.local_archive.schema import SCHEMA, SINKS


class ArchiveReceiptRepository:
    """Own short transactions for application envelopes and gateway frames.

    Attributes:
        archive_dsn: Local archive database receiving exact MQTT messages.
    """

    def __init__(self, archive_dsn: str) -> None:
        """Bind the repository to one archive database.

        Args:
            archive_dsn: Connection string for the local archive database.
        """

        self.archive_dsn = archive_dsn

    def record_application_event(
        self,
        event: ApplicationEvent,
        *,
        qos: int,
        retain: bool,
        duplicate: bool,
    ) -> None:
        """Store one exact application JSON envelope and enqueue every sink.

        Args:
            event: Validated exact ChirpStack application event.
            qos: MQTT quality-of-service level received from the archive broker.
            retain: Whether the broker marked the message as retained.
            duplicate: Whether the broker marked the message as a retransmission.
        """

        from psycopg2.extras import Json

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                f"""
                insert into {SCHEMA}.application_events (
                    deduplication_id, event_time, event_time_ns, mqtt_topic, payload,
                    raw_payload, payload_sha256, mqtt_qos, mqtt_retain, mqtt_duplicate
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (deduplication_id) do update set
                    broker_delivery_count =
                        {SCHEMA}.application_events.broker_delivery_count + 1,
                    last_captured_at = now(),
                    mqtt_duplicate =
                        {SCHEMA}.application_events.mqtt_duplicate or excluded.mqtt_duplicate
                """,
                (
                    event.deduplication_id,
                    event.event_time,
                    event.event_time_ns,
                    event.topic,
                    Json(dict(event.payload)),
                    event.raw_payload,
                    event.payload_sha256,
                    qos,
                    retain,
                    duplicate,
                ),
            )
            cursor.execute(
                f"""
                insert into {SCHEMA}.deliveries (deduplication_id, sink)
                select %s, sink from unnest(%s::text[]) as sink
                on conflict (deduplication_id, sink) do nothing
                """,
                (event.deduplication_id, list(SINKS)),
            )

    def record_gateway_event(
        self,
        event: GatewayEvent,
        *,
        message_id: int,
        qos: int,
        retain: bool,
        duplicate: bool,
    ) -> None:
        """Append one opaque gateway receipt, including MQTT retransmitted copies.

        Args:
            event: Validated opaque gateway message and topic identity.
            message_id: Broker-assigned MQTT message identity.
            qos: MQTT quality-of-service level received from the archive broker.
            retain: Whether the broker marked the message as retained.
            duplicate: Whether the broker marked the message as a retransmission.
        """

        with (
            postgres_connection.open_postgres_connection(self.archive_dsn) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute(
                f"""
                insert into {SCHEMA}.gateway_frames (
                    mqtt_topic, topic_prefix, gateway_id, event_type, raw_payload,
                    payload_sha256, mqtt_message_id, mqtt_qos, mqtt_retain,
                    mqtt_duplicate
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event.topic,
                    event.topic_prefix,
                    event.gateway_id,
                    event.event_type,
                    event.raw_payload,
                    event.payload_sha256,
                    message_id,
                    qos,
                    retain,
                    duplicate,
                ),
            )


__all__ = ["ArchiveReceiptRepository"]
