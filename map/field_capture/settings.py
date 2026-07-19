"""Environment contracts for the protected field-capture service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


class ConfigurationError(ValueError):
    """Raised when a required field-capture runtime setting is absent or invalid."""


@dataclass(frozen=True)
class BetterAuthSettings:
    """Configuration required to verify Better Auth-issued bearer tokens."""

    issuer: str
    jwks_url: str
    audience: str


@dataclass(frozen=True)
class S3Settings:
    """Configuration for server-generated upload and worker object access."""

    bucket: str
    endpoint_url: str | None
    region: str
    access_key_id: str
    secret_access_key: str
    upload_prefix: str
    presign_ttl_seconds: int
    max_upload_bytes: int


@dataclass(frozen=True)
class PostgresSettings:
    """Configuration for the dedicated PostGIS field-capture tables."""

    host: str
    port: int
    database: str
    user: str
    password: str


@dataclass(frozen=True)
class SttSettings:
    """OpenAI-compatible STT endpoint contract for the background worker."""

    url: str
    api_key: str | None
    model: str
    timeout_seconds: int


@dataclass(frozen=True)
class FieldCaptureSettings:
    """All explicit settings required by the protected API and worker."""

    better_auth: BetterAuthSettings
    s3: S3Settings
    postgres: PostgresSettings
    stt: SttSettings
    allowed_origins: tuple[str, ...]

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "FieldCaptureSettings":
        """Load a fail-closed service configuration from environment variables."""

        values = os.environ if environ is None else environ
        better_auth = BetterAuthSettings(
            issuer=_required(values, "FIELD_CAPTURE_BETTER_AUTH_ISSUER"),
            jwks_url=_required(values, "FIELD_CAPTURE_BETTER_AUTH_JWKS_URL"),
            audience=_required(values, "FIELD_CAPTURE_BETTER_AUTH_AUDIENCE"),
        )
        s3 = S3Settings(
            bucket=_required_any(values, "FIELD_CAPTURE_S3_BUCKET", "S3_BUCKET"),
            endpoint_url=_optional_any(
                values, "FIELD_CAPTURE_S3_ENDPOINT_URL", "S3_ENDPOINT_URL"
            ),
            region=values.get("FIELD_CAPTURE_S3_REGION")
            or values.get("AWS_DEFAULT_REGION")
            or "us-west-2",
            access_key_id=_required(values, "AWS_ACCESS_KEY_ID"),
            secret_access_key=_required(values, "AWS_SECRET_ACCESS_KEY"),
            upload_prefix=_upload_prefix(
                values.get("FIELD_CAPTURE_UPLOAD_PREFIX", "IHV/SCOUT")
            ),
            presign_ttl_seconds=_bounded_int(
                values,
                "FIELD_CAPTURE_PRESIGN_TTL_SECONDS",
                default=900,
                minimum=60,
                maximum=3600,
            ),
            max_upload_bytes=_bounded_int(
                values,
                "FIELD_CAPTURE_MAX_UPLOAD_BYTES",
                default=512 * 1024 * 1024,
                minimum=1,
                maximum=20 * 1024 * 1024 * 1024,
            ),
        )
        postgres = PostgresSettings(
            host=_required(values, "POSTGRES_HOST"),
            port=_bounded_int(values, "PGPORT", default=5432, minimum=1, maximum=65535),
            database=_required_any(values, "POSTGRES_DB", "PGDATABASE"),
            user=_required_any(values, "POSTGRES_USER", "PGUSER"),
            password=_required_any(values, "POSTGRES_PASSWORD", "PGPASSWORD"),
        )
        stt = SttSettings(
            url=_required(values, "FIELD_CAPTURE_STT_URL").rstrip("/"),
            api_key=_optional(values, "FIELD_CAPTURE_STT_API_KEY"),
            model=_required(values, "FIELD_CAPTURE_STT_MODEL"),
            timeout_seconds=_bounded_int(
                values,
                "FIELD_CAPTURE_STT_TIMEOUT_SECONDS",
                default=120,
                minimum=1,
                maximum=900,
            ),
        )
        origins = tuple(
            origin.strip()
            for origin in values.get("FIELD_CAPTURE_ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        )
        return cls(
            better_auth=better_auth,
            s3=s3,
            postgres=postgres,
            stt=stt,
            allowed_origins=origins,
        )


def _required(values: Mapping[str, str], name: str) -> str:
    value = values.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"{name} is required")
    return value


def _required_any(values: Mapping[str, str], *names: str) -> str:
    for name in names:
        if values.get(name, "").strip():
            return values[name].strip()
    raise ConfigurationError(f"one of {', '.join(names)} is required")


def _optional(values: Mapping[str, str], name: str) -> str | None:
    value = values.get(name, "").strip()
    return value or None


def _optional_any(values: Mapping[str, str], *names: str) -> str | None:
    for name in names:
        value = _optional(values, name)
        if value:
            return value
    return None


def _bounded_int(
    values: Mapping[str, str], name: str, *, default: int, minimum: int, maximum: int
) -> int:
    raw = values.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return value


def _upload_prefix(value: str) -> str:
    prefix = value.strip().strip("/")
    if not prefix or ".." in prefix.split("/"):
        raise ConfigurationError(
            "FIELD_CAPTURE_UPLOAD_PREFIX must be a safe, non-empty S3 prefix"
        )
    return prefix
