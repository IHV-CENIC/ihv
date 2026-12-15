"""Initialize the Field Capture schema through the shared PostgreSQL bootstrap."""

from __future__ import annotations

from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from common.postgres.runtime import initialize_repository_from_environment


if __name__ == "__main__":
    initialize_repository_from_environment(
        settings_factory=lambda: FieldCaptureSettings.from_env(),
        repository_factory=FieldCaptureRepository.from_settings,
    )
