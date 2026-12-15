"""Focused settings fixtures shared by Field Capture regression modules."""

from __future__ import annotations

from map.field_capture.stt.runtime import CANARY_QWEN_MODEL


def field_capture_settings_values() -> dict[str, str]:
    """Return a fresh, complete environment for Field Capture settings tests.

    Returns:
        Valid Better Auth, S3, Postgres, and speech-to-text settings whose individual values
        callers may remove or replace without affecting another test.
    """

    return {
        "FIELD_CAPTURE_BETTER_AUTH_ISSUER": "https://map.example.test",
        "FIELD_CAPTURE_BETTER_AUTH_JWKS_URL": "https://auth.example.test/api/auth/jwks",
        "FIELD_CAPTURE_BETTER_AUTH_AUDIENCE": "field-capture-api",
        "FIELD_CAPTURE_S3_BUCKET": "ihv-cenic",
        "FIELD_CAPTURE_S3_ENDPOINT_URL": "https://s3.example.test",
        "FIELD_CAPTURE_S3_REGION": "us-west-2",
        "FIELD_CAPTURE_UPLOAD_PREFIX": "IHV/SCOUT",
        "FIELD_CAPTURE_S3_ACCESS_KEY_ID": "s3-key",
        "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": "s3-secret",
        "FIELD_CAPTURE_POSTGRES_HOST": "map-postgis",
        "FIELD_CAPTURE_POSTGRES_DATABASE": "ihv-cenic",
        "FIELD_CAPTURE_POSTGRES_USER": "ihv-cenic",
        "FIELD_CAPTURE_POSTGRES_PASSWORD": "database-password",
        "FIELD_CAPTURE_STT_URL": "http://map-field-capture-stt:8080/v1/audio/transcriptions",
        "FIELD_CAPTURE_STT_API_KEY": "stt-secret",
        "FIELD_CAPTURE_STT_MODEL": CANARY_QWEN_MODEL,
    }
