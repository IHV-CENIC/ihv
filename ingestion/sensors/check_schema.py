"""Check sensor schema compatibility at startup without database mutation."""

from ingestion.sensors.repository import SensorRepository
from ingestion.sensors.settings import SensorIngestionSettings


def main() -> None:
    """Check the existing schema with bounded queries and always close the connection."""

    settings = SensorIngestionSettings.from_env()
    repository = SensorRepository.from_settings(
        settings.postgres,
        connect_timeout_seconds=settings.postgres_connect_timeout_seconds,
        statement_timeout_ms=settings.postgres_statement_timeout_ms,
        lock_timeout_ms=settings.postgres_lock_timeout_ms,
    )
    try:
        repository.check_schema()
    finally:
        repository.close()


if __name__ == "__main__":
    main()
