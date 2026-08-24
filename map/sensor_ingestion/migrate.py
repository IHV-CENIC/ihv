"""Init-container entrypoint for additive sensor schema setup."""

from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings
from map.postgres_runtime import initialize_repository


def main() -> None:
    """Create the sensor schema before accepting integration traffic."""

    settings = SensorIngestionSettings.from_env()
    repository = SensorRepository.from_settings(settings.postgres)
    initialize_repository(repository)


if __name__ == "__main__":
    main()
