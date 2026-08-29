"""Initialize the sensor schema through the shared PostgreSQL bootstrap."""

from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings
from map.postgres_runtime import initialize_repository_from_environment


if __name__ == "__main__":
    initialize_repository_from_environment(
        settings_factory=lambda: SensorIngestionSettings.from_env(),
        repository_factory=SensorRepository.from_settings,
    )
