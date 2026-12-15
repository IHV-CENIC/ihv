"""Field Capture configuration, authentication, and runtime-boundary regressions."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException

import map.field_capture.api.capture_routes as field_capture_api_capture_routes
import map.field_capture.api.http_boundary as field_capture_api_http
import map.field_capture.api.public_media_routes as field_capture_api_public_media_routes
import map.field_capture.api.scout_routes as field_capture_api_scout_routes
import map.field_capture.media_service as field_capture_media_service
from tests.support.field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.api import (
    authenticated_media_routes as field_capture_api_authenticated_media_routes,
)
from map.field_capture.api.authenticated_media_routes import (
    register_authenticated_media_routes,
)
from map.field_capture.api.capture_routes import register_capture_routes
from map.field_capture.api.event_revision_routes import register_event_revision_routes
from map.field_capture.api.public_media_routes import register_public_media_routes
from map.field_capture.api.scout_routes import register_scout_routes
from map.field_capture.auth import BetterAuthIdentity, BetterAuthTokenVerifier
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence.ownership import FieldCaptureNotFoundError
from map.field_capture.settings import ConfigurationError, FieldCaptureSettings
from map.field_capture.stt.runtime import (
    CANARY_QWEN_MODEL,
    CanarySettings,
    SttConfigurationError,
)
from map.field_capture.storage import UploadValidationError
from common.postgres.runtime import PostgresSettings


def test_field_capture_regressions_remain_split_by_direct_owner() -> None:
    """Prevent the mixed service regression module from becoming a new test facade."""

    focused_modules = (
        Path("tests/map/field_capture/test_configuration.py"),
        Path("tests/map/field_capture/test_deployment.py"),
        Path("tests/map/field_capture/test_images.py"),
        Path("tests/map/field_capture/test_media_workflows.py"),
        Path("tests/map/field_capture/persistence/test_persistence.py"),
        Path("tests/map/field_capture/persistence/test_record_owners.py"),
        Path("tests/map/field_capture/persistence/test_scout_route_owner.py"),
    )

    assert not Path("tests/test_field_capture_service.py").exists()
    assert all(module.exists() for module in focused_modules)
    assert all(
        len(module.read_text(encoding="utf-8").splitlines()) < 500
        for module in focused_modules
    )


def test_media_service_exposes_only_cross_boundary_orchestration() -> None:
    """Keep direct persistence operations out of the media-specific service."""

    assert field_capture_media_service.__all__ == ["FieldCaptureMediaService"]
    assert "FieldCaptureNotFoundError" not in field_capture_media_service.__dict__
    assert "UploadValidationError" not in field_capture_media_service.__dict__
    for forwarded_name in (
        "create_session",
        "add_track_point",
        "create_event",
        "list_scout_events",
        "list_track_points",
        "list_public_scout_events",
        "set_event_visibility",
        "list_public_track_points",
    ):
        assert forwarded_name not in FieldCaptureMediaService.__dict__
    assert not Path("map/field_capture/service.py").exists()


def test_api_composition_delegates_versioned_routes_to_direct_http_owners() -> None:
    """Keep application assembly separate from focused route contracts."""

    app = FastAPI()
    repository = SimpleNamespace()
    media_service = SimpleNamespace()

    def current_identity() -> BetterAuthIdentity:
        """Return a stable verified identity for FastAPI dependency inspection."""

        return BetterAuthIdentity(user_id="user_123", claims={})

    register_capture_routes(
        app,
        repository=repository,  # type: ignore[arg-type]
        current_identity=current_identity,
    )
    register_scout_routes(
        app,
        repository=repository,  # type: ignore[arg-type]
        current_identity=current_identity,
    )
    register_event_revision_routes(
        app,
        repository=repository,  # type: ignore[arg-type]
        current_identity=current_identity,
    )
    register_public_media_routes(
        app,
        media_service=media_service,  # type: ignore[arg-type]
    )
    register_authenticated_media_routes(
        app,
        media_service=media_service,  # type: ignore[arg-type]
        current_identity=current_identity,
    )

    route_contracts = {
        (route.path, frozenset(route.methods or set())): (
            getattr(route, "status_code", None) or 200,
            len(getattr(route, "dependant").dependencies),
        )
        for route in app.routes
        if route.path.startswith("/v1/")
    }
    # ReadRetryAfterConnectionDrop runs a GET request again after a connection drop, so each
    # GET route below must only read.
    assert route_contracts == {
        ("/v1/events", frozenset({"POST"})): (201, 1),
        ("/v1/events/{event_id}", frozenset({"PATCH"})): (200, 1),
        ("/v1/events/{event_id}", frozenset({"DELETE"})): (200, 1),
        ("/v1/events/{event_id}/versions", frozenset({"GET"})): (200, 1),
        ("/v1/events/{event_id}/restore", frozenset({"POST"})): (200, 1),
        ("/v1/events/{event_id}/visibility", frozenset({"PATCH"})): (200, 1),
        ("/v1/media/presign", frozenset({"POST"})): (201, 1),
        ("/v1/media/{media_id}/complete", frozenset({"POST"})): (202, 1),
        ("/v1/media/{media_id}/download", frozenset({"GET"})): (200, 1),
        ("/v1/public/scout/events", frozenset({"GET"})): (200, 0),
        ("/v1/public/scout/events/{event_id}/route", frozenset({"GET"})): (200, 0),
        ("/v1/public/scout/media/{media_id}/download", frozenset({"GET"})): (200, 0),
        ("/v1/scout/events", frozenset({"GET"})): (200, 1),
        ("/v1/scout/owners", frozenset({"GET"})): (200, 1),
        ("/v1/sessions", frozenset({"POST"})): (201, 1),
        ("/v1/sessions/{session_id}/track-points", frozenset({"GET"})): (200, 1),
        ("/v1/sessions/{session_id}/track-points", frozenset({"POST"})): (201, 1),
    }
    assert field_capture_api_capture_routes.__all__ == ["register_capture_routes"]
    assert field_capture_api_scout_routes.__all__ == ["register_scout_routes"]
    assert field_capture_api_public_media_routes.__all__ == ["register_public_media_routes"]
    assert field_capture_api_authenticated_media_routes.__all__ == [
        "register_authenticated_media_routes"
    ]
    assert field_capture_api_http.__all__ == [
        "IdentityDependency",
        "media_download_response",
        "not_found",
        "translate_domain_errors",
    ]

    composition_source = Path("map/field_capture/api/app.py").read_text(encoding="utf-8")
    route_paths = (
        Path("map/field_capture/api/capture_routes.py"),
        Path("map/field_capture/api/scout_routes.py"),
        Path("map/field_capture/api/public_media_routes.py"),
        Path("map/field_capture/api/authenticated_media_routes.py"),
    )
    route_source = "\n".join(path.read_text(encoding="utf-8") for path in route_paths)
    assert '@app.post("/v1/' not in composition_source
    assert '@app.get("/v1/' not in composition_source
    assert "register_capture_routes(" in composition_source
    assert "register_scout_routes(" in composition_source
    assert "register_public_media_routes(" in composition_source
    assert "register_authenticated_media_routes(" in composition_source
    assert "Depends(current_identity)" in route_source
    assert "FieldCaptureSettings.from_env" not in route_source
    assert not Path("map/field_capture/api_routes.py").exists()
    assert not Path("map/field_capture/api_media_routes.py").exists()
    assert all(
        len(path.read_text(encoding="utf-8").splitlines()) < 180 for path in route_paths
    )


@pytest.mark.parametrize(
    ("error", "status_code", "detail"),
    [
        (
            FieldCaptureNotFoundError("hidden-media"),
            404,
            "field-capture record not found",
        ),
        (
            UploadValidationError("media upload is not complete"),
            409,
            "media upload is not complete",
        ),
    ],
)
def test_media_download_response_maps_shared_playback_failures(
    error: Exception,
    status_code: int,
    detail: str,
) -> None:
    """Map private and public playback failures through one HTTP response contract."""

    def issue_download() -> str:
        """Raise the selected domain error instead of issuing a URL."""

        raise error

    with pytest.raises(HTTPException) as raised:
        field_capture_api_http.media_download_response(issue_download)

    assert raised.value.status_code == status_code
    assert raised.value.detail == detail
    assert raised.value.__cause__ is error


def test_media_download_response_projects_one_successful_url() -> None:
    """Keep the stable playback response shape on successful authorization."""

    assert field_capture_api_http.media_download_response(
        lambda: "https://s3.example.test/playback"
    ) == {"download_url": "https://s3.example.test/playback"}


def test_settings_require_explicit_better_auth_s3_postgis_and_stt_contracts() -> None:
    """Missing secrets fail before an accidentally public API can start."""

    settings = FieldCaptureSettings.from_env(field_capture_settings_values())

    assert settings.better_auth.audience == "field-capture-api"
    assert settings.s3.bucket == "ihv-cenic"
    assert settings.s3.presign_ttl_seconds == 900
    assert isinstance(settings.postgres, PostgresSettings)
    assert settings.postgres.host == "map-postgis"
    assert settings.stt.model == CANARY_QWEN_MODEL

    default_prefix_values = field_capture_settings_values()
    del default_prefix_values["FIELD_CAPTURE_UPLOAD_PREFIX"]
    assert FieldCaptureSettings.from_env(default_prefix_values).s3.upload_prefix == "IHV/SCOUT"

    internal_stt_values = field_capture_settings_values()
    del internal_stt_values["FIELD_CAPTURE_STT_API_KEY"]
    assert FieldCaptureSettings.from_env(internal_stt_values).stt.api_key is None

    values = field_capture_settings_values()
    del values["FIELD_CAPTURE_BETTER_AUTH_JWKS_URL"]
    with pytest.raises(
        ConfigurationError, match="FIELD_CAPTURE_BETTER_AUTH_JWKS_URL is required"
    ):
        FieldCaptureSettings.from_env(values)


def test_settings_reject_generic_s3_and_postgis_compatibility_aliases() -> None:
    """Field-capture processes accept only their dedicated configuration contract."""

    legacy_aliases = {
        "FIELD_CAPTURE_S3_BUCKET": "S3_BUCKET",
        "FIELD_CAPTURE_S3_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
        "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
        "FIELD_CAPTURE_POSTGRES_HOST": "POSTGRES_HOST",
        "FIELD_CAPTURE_POSTGRES_DATABASE": "POSTGRES_DB",
        "FIELD_CAPTURE_POSTGRES_USER": "POSTGRES_USER",
        "FIELD_CAPTURE_POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
    }

    for required_name, generic_name in legacy_aliases.items():
        values = field_capture_settings_values()
        values[generic_name] = values.pop(required_name)

        with pytest.raises(ConfigurationError, match=f"{required_name} is required"):
            FieldCaptureSettings.from_env(values)

    endpoint_values = field_capture_settings_values()
    endpoint_values["S3_ENDPOINT_URL"] = endpoint_values.pop("FIELD_CAPTURE_S3_ENDPOINT_URL")
    assert FieldCaptureSettings.from_env(endpoint_values).s3.endpoint_url is None

    default_values = field_capture_settings_values()
    default_values.pop("FIELD_CAPTURE_S3_REGION")
    default_values["AWS_DEFAULT_REGION"] = "eu-west-1"
    default_values["FIELD_CAPTURE_POSTGRES_PORT"] = "6543"
    default_values["PGPORT"] = default_values.pop("FIELD_CAPTURE_POSTGRES_PORT")
    settings = FieldCaptureSettings.from_env(default_values)
    assert settings.s3.region == "us-west-2"
    assert settings.postgres.port == 5432


def test_better_auth_verifier_requires_a_valid_bearer_claim_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The verifier passes configured issuer/audience into cryptographic JWT decoding."""

    decode_calls: list[dict[str, object]] = []

    class FakeJwks:
        def __init__(self, url: str) -> None:
            assert url.endswith("/api/auth/jwks")

        def get_signing_key_from_jwt(self, token: str) -> object:
            assert token == "signed-token"
            return SimpleNamespace(key="public-key")

    def decode(token: str, key: str, **kwargs: object) -> dict[str, object]:
        assert token == "signed-token"
        assert key == "public-key"
        decode_calls.append(kwargs)
        return {"sub": "user_123", "exp": 1, "iat": 1}

    monkeypatch.setitem(
        __import__("sys").modules,
        "jwt",
        SimpleNamespace(PyJWKClient=FakeJwks, decode=decode),
    )
    identity = BetterAuthTokenVerifier(
        FieldCaptureSettings.from_env(field_capture_settings_values()).better_auth
    ).verify_header("Bearer signed-token")

    assert identity.user_id == "user_123"
    assert decode_calls == [
        {
            "algorithms": ["EdDSA"],
            "audience": "field-capture-api",
            "issuer": "https://map.example.test",
            "options": {"require": ["exp", "iat", "sub"]},
        }
    ]


def test_internal_canary_runtime_accepts_only_the_selected_model(
    tmp_path: Path,
) -> None:
    """The internal endpoint cannot be used to fetch a caller-selected Hugging Face model."""

    settings = CanarySettings.from_env({"FIELD_CAPTURE_STT_WORK_DIR": str(tmp_path)})

    assert settings.model == CANARY_QWEN_MODEL
    assert settings.segment_seconds == 35

    with pytest.raises(SttConfigurationError, match="FIELD_CAPTURE_STT_MODEL"):
        CanarySettings.from_env(
            {
                "FIELD_CAPTURE_STT_WORK_DIR": str(tmp_path),
                "FIELD_CAPTURE_STT_MODEL": "other/model",
            }
        )
