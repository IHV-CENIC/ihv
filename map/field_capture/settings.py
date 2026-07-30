"""Environment contracts for the protected field-capture service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from map.environment import bounded_int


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
    """Dedicated settings required by the protected API and worker.

    Deployment owners must map shared Secret keys into this service-specific contract.
    """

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
            bucket=_required(values, "FIELD_CAPTURE_S3_BUCKET"),
            endpoint_url=_optional(values, "FIELD_CAPTURE_S3_ENDPOINT_URL"),
            region=_optional(values, "FIELD_CAPTURE_S3_REGION") or "us-west-2",
            access_key_id=_required(values, "FIELD_CAPTURE_S3_ACCESS_KEY_ID"),
            secret_access_key=_required(values, "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY"),
            upload_prefix=_upload_prefix(
                values.get("FIELD_CAPTURE_UPLOAD_PREFIX", "IHV/SCOUT")
            ),
            presign_ttl_seconds=bounded_int(
                values,
                "FIELD_CAPTURE_PRESIGN_TTL_SECONDS",
                default=900,
                minimum=60,
                maximum=3600,
                error_type=ConfigurationError,
            ),
            max_upload_bytes=bounded_int(
                values,
                "FIELD_CAPTURE_MAX_UPLOAD_BYTES",
                default=512 * 1024 * 1024,
                minimum=1,
                maximum=20 * 1024 * 1024 * 1024,
                error_type=ConfigurationError,
            ),
        )
        postgres = PostgresSettings(
            host=_required(values, "FIELD_CAPTURE_POSTGRES_HOST"),
            port=bounded_int(
                values,
                "FIELD_CAPTURE_POSTGRES_PORT",
                default=5432,
                minimum=1,
                maximum=65535,
                error_type=ConfigurationError,
            ),
            database=_required(values, "FIELD_CAPTURE_POSTGRES_DATABASE"),
            user=_required(values, "FIELD_CAPTURE_POSTGRES_USER"),
            password=_required(values, "FIELD_CAPTURE_POSTGRES_PASSWORD"),
        )
        stt = SttSettings(
            url=_required(values, "FIELD_CAPTURE_STT_URL").rstrip("/"),
            api_key=_optional(values, "FIELD_CAPTURE_STT_API_KEY"),
            model=_required(values, "FIELD_CAPTURE_STT_MODEL"),
            timeout_seconds=bounded_int(
                values,
                "FIELD_CAPTURE_STT_TIMEOUT_SECONDS",
                default=120,
                minimum=1,
                maximum=900,
                error_type=ConfigurationError,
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


def _optional(values: Mapping[str, str], name: str) -> str | None:
    value = values.get(name, "").strip()
    return value or None


def _upload_prefix(value: str) -> str:
    prefix = value.strip().strip("/")
    if not prefix or ".." in prefix.split("/"):
        raise ConfigurationError(
            "FIELD_CAPTURE_UPLOAD_PREFIX must be a safe, non-empty S3 prefix"
        )
    return prefix
