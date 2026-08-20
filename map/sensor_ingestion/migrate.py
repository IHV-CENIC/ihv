"""Init-container entrypoint for additive sensor schema setup."""

from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings


def main() -> None:
    """Create the sensor schema before accepting integration traffic."""

    settings = SensorIngestionSettings.from_env()
    repository = SensorRepository.from_settings(settings.postgres)
    try:
        repository.initialize()
    finally:
        repository.close()


if __name__ == "__main__":
    main()
