"""Environment contracts for the protected field-capture service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import partial
from typing import Mapping

from map.postgres.postgres_runtime import PostgresSettings as _PostgresSettings
from map.postgres.postgres_runtime import (
    postgres_settings_from_environment as _postgres_settings_from_environment,
)
from common.config.environment import bounded_int_env, comma_separated_env, required_text_env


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

    Attributes:
        better_auth: Issuer, key, and audience settings for bearer-token verification.
        s3: Object-storage and presigned-upload policy.
        postgres: Shared map PostgreSQL connection settings.
        stt: OpenAI-compatible speech-to-text endpoint settings.
        allowed_origins: Exact browser origins accepted by the protected API.
    """

    better_auth: BetterAuthSettings
    s3: S3Settings
    postgres: _PostgresSettings
    stt: SttSettings
    allowed_origins: tuple[str, ...]

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "FieldCaptureSettings":
        """Load a fail-closed service configuration from environment variables.

        Args:
            environ: Optional environment mapping; process values are used when omitted.

        Returns:
            Validated Better Auth, S3, shared PostgreSQL, STT, and origin settings.

        Raises:
            ConfigurationError: If a required value is absent or a bounded value is invalid.
        """

        values = os.environ if environ is None else environ
        required = partial(
            required_text_env,
            environ=values,
            error_type=ConfigurationError,
        )
        better_auth = BetterAuthSettings(
            issuer=required("FIELD_CAPTURE_BETTER_AUTH_ISSUER"),
            jwks_url=required("FIELD_CAPTURE_BETTER_AUTH_JWKS_URL"),
            audience=required("FIELD_CAPTURE_BETTER_AUTH_AUDIENCE"),
        )
        s3 = S3Settings(
            bucket=required("FIELD_CAPTURE_S3_BUCKET"),
            endpoint_url=_optional(values, "FIELD_CAPTURE_S3_ENDPOINT_URL"),
            region=_optional(values, "FIELD_CAPTURE_S3_REGION") or "us-west-2",
            access_key_id=required("FIELD_CAPTURE_S3_ACCESS_KEY_ID"),
            secret_access_key=required("FIELD_CAPTURE_S3_SECRET_ACCESS_KEY"),
            upload_prefix=_upload_prefix(
                values.get("FIELD_CAPTURE_UPLOAD_PREFIX", "IHV/SCOUT")
            ),
            presign_ttl_seconds=bounded_int_env(
                "FIELD_CAPTURE_PRESIGN_TTL_SECONDS",
                default=900,
                minimum=60,
                maximum=3600,
                environ=values,
                error_type=ConfigurationError,
            ),
            max_upload_bytes=bounded_int_env(
                "FIELD_CAPTURE_MAX_UPLOAD_BYTES",
                default=512 * 1024 * 1024,
                minimum=1,
                maximum=20 * 1024 * 1024 * 1024,
                environ=values,
                error_type=ConfigurationError,
            ),
        )
        postgres = _postgres_settings_from_environment(
            "FIELD_CAPTURE_POSTGRES",
            values,
            error_type=ConfigurationError,
        )
        stt = SttSettings(
            url=required("FIELD_CAPTURE_STT_URL").rstrip("/"),
            api_key=_optional(values, "FIELD_CAPTURE_STT_API_KEY"),
            model=required("FIELD_CAPTURE_STT_MODEL"),
            timeout_seconds=bounded_int_env(
                "FIELD_CAPTURE_STT_TIMEOUT_SECONDS",
                default=120,
                minimum=1,
                maximum=900,
                environ=values,
                error_type=ConfigurationError,
            ),
        )
        origins = comma_separated_env(
            "FIELD_CAPTURE_ALLOWED_ORIGINS",
            environ=values,
        )
        return cls(
            better_auth=better_auth,
            s3=s3,
            postgres=postgres,
            stt=stt,
            allowed_origins=origins,
        )


def _optional(values: Mapping[str, str], name: str) -> str | None:
    """Read one optional setting, treating blank text as absent."""

    value = values.get(name, "").strip()
    return value or None


def _upload_prefix(value: str) -> str:
    """Require a safe, non-empty upload prefix.

    A parent-directory segment is rejected, so the configured prefix cannot reach
    outside the capture area of the bucket.

    Raises:
        ConfigurationError: If the prefix is empty or holds a parent segment.
    """

    prefix = value.strip().strip("/")
    if not prefix or ".." in prefix.split("/"):
        raise ConfigurationError(
            "FIELD_CAPTURE_UPLOAD_PREFIX must be a safe, non-empty S3 prefix"
        )
    return prefix
