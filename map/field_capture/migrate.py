"""Init-container entrypoint for additive field-capture PostGIS schema setup."""

from __future__ import annotations

from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.postgres_runtime import initialize_repository


def main() -> None:
    """Apply the dedicated schema before the API Deployment accepts traffic."""

    settings = FieldCaptureSettings.from_env()
    repository = FieldCaptureRepository.from_settings(settings.postgres)
    initialize_repository(repository)


if __name__ == "__main__":
    main()
