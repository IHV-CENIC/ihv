"""Archive application JSON and opaque gateway MQTT frames before acknowledgement."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Mapping

from dashboard.chirpstack.local_archive import schema as archive_schema
from dashboard.chirpstack.local_archive.contracts import application_event, gateway_event
from dashboard.chirpstack.local_archive.receipt_repository import ArchiveReceiptRepository
from scripts.environment import comma_separated_env, required_raw_env


DEFAULT_TOPICS = (
    "application/+/device/+/event/up",
    "+/gateway/+/event/up",
)


@dataclass(frozen=True)
class MqttArchiveSettings:
    """Validated local MQTT and archive database configuration."""

    postgres_dsn: str
    host: str
    port: int
    username: str | None
    password: str | None
    client_id: str
    topics: tuple[str, ...]

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "MqttArchiveSettings":
        """Load local-only defaults and fail closed when the database DSN is absent."""

        source = os.environ if env is None else env
        dsn = required_raw_env("ARCHIVE_POSTGRES_DSN", source)
        port = int(source.get("MQTT_PORT", "1883"))
        if not 1 <= port <= 65_535:
            raise ValueError("MQTT_PORT must be between 1 and 65535")
        topics = comma_separated_env(
            "MQTT_ARCHIVE_TOPICS",
            DEFAULT_TOPICS,
            source,
        )
        if not topics:
            raise ValueError("MQTT_ARCHIVE_TOPICS must not be empty")
        client_id = source.get("MQTT_ARCHIVE_CLIENT_ID", "ihv-local-archive")
        if not client_id or len(client_id) > 23:
            raise ValueError("MQTT_ARCHIVE_CLIENT_ID must contain 1-23 characters")
        return cls(
            postgres_dsn=dsn,
            host=source.get("MQTT_HOST", "mosquitto"),
            port=port,
            username=source.get("MQTT_USERNAME") or None,
            password=source.get("MQTT_PASSWORD") or None,
            client_id=client_id,
            topics=topics,
        )


def archive_message(
    receipt_repository: ArchiveReceiptRepository,
    *,
    topic: str,
    payload: bytes,
    message_id: int,
    qos: int,
    retain: bool,
    duplicate: bool,
) -> str:
    """Persist one subscribed message and return its credential-free classification."""

    application = application_event(topic, payload)
    if application is not None:
        receipt_repository.record_application_event(
            application,
            qos=qos,
            retain=retain,
            duplicate=duplicate,
        )
        return "application_up"
    gateway = gateway_event(topic, payload)
    if gateway is not None:
        receipt_repository.record_gateway_event(
            gateway,
            message_id=message_id,
            qos=qos,
            retain=retain,
            duplicate=duplicate,
        )
        return "gateway_event"
    return "ignored"


def main() -> int:
    """Run the persistent-session MQTT archive subscriber."""

    import paho.mqtt.client as mqtt  # pyright: ignore[reportMissingImports]

    settings = MqttArchiveSettings.from_env()
    archive_schema.initialize_archive_database(settings.postgres_dsn)
    receipt_repository = ArchiveReceiptRepository(settings.postgres_dsn)
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=settings.client_id,
        clean_session=False,
        protocol=mqtt.MQTTv311,
    )
    client.manual_ack_set(True)
    if settings.username is not None:
        client.username_pw_set(settings.username, settings.password)

    def on_connect(
        connected: Any,
        _userdata: object,
        _flags: object,
        reason_code: object,
        _properties: object,
    ) -> None:
        """Report a refused broker connection and subscribe once it succeeds.

        A failed connection is logged rather than raised, because the client retries on
        its own and raising here would end the archive process.
        """

        failed = bool(getattr(reason_code, "is_failure", reason_code != 0))
        if failed:
            print(
                json.dumps({"event": "mqtt_connect_failed", "reason": str(reason_code)}),
                flush=True,
            )
            return
        for topic in settings.topics:
            result, _mid = connected.subscribe(topic, qos=1)
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"MQTT subscription failed for {topic}: {result}")
        print(
            json.dumps(
                {"event": "mqtt_connected", "topic_count": len(settings.topics)},
                sort_keys=True,
            ),
            flush=True,
        )

    def on_message(connected: Any, _userdata: object, message: Any) -> None:
        """Archive one received message, withholding the acknowledgement on failure.

        An archive failure deliberately leaves the message unacknowledged, so the broker
        redelivers it rather than dropping an uplink the archive never stored.
        """

        try:
            classification = archive_message(
                receipt_repository,
                topic=str(message.topic),
                payload=bytes(message.payload),
                message_id=int(message.mid),
                qos=int(message.qos),
                retain=bool(message.retain),
                duplicate=bool(message.dup),
            )
        except Exception as error:  # noqa: BLE001 - withholding PUBACK requests redelivery.
            print(
                json.dumps(
                    {
                        "event": "mqtt_archive_failed",
                        "error_type": type(error).__name__,
                        "error": str(error)[:500],
                        "topic": str(message.topic),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            return
        if int(message.qos) > 0:
            result = connected.ack(int(message.mid), int(message.qos))
            if result != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"MQTT acknowledgement failed: {result}")
        print(
            json.dumps(
                {
                    "event": "mqtt_archived",
                    "classification": classification,
                    "qos": int(message.qos),
                    "duplicate": bool(message.dup),
                },
                sort_keys=True,
            ),
            flush=True,
        )

    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.connect(settings.host, settings.port, keepalive=30)
    client.loop_forever(retry_first_connection=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["DEFAULT_TOPICS", "MqttArchiveSettings", "archive_message"]
