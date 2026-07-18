"""Init-container entrypoint for additive field-capture PostGIS schema setup."""

from __future__ import annotations

from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings


def main() -> None:
    """Apply the dedicated schema before the API Deployment accepts traffic."""

    settings = FieldCaptureSettings.from_env()
    repository = FieldCaptureRepository.from_settings(settings.postgres)
    try:
        repository.initialize()
    finally:
        repository.close()


if __name__ == "__main__":
    main()
