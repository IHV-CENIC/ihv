"""Field Capture media upload authorization and queue-processing regressions."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

import map.field_capture.storage as field_capture_storage
from tests.support.field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.contracts import PresignUploadRequest
from map.field_capture.persistence.media_job_projection import MediaProcessingJob
from map.field_capture.media_service import FieldCaptureMediaService
from map.field_capture.persistence.ownership import FieldCaptureNotFoundError
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import S3Presigner
from map.field_capture.worker import MediaWorker, MediaWorkerSettings
from common.s3.client import S3ClientRuntime


def test_s3_presigner_builds_shared_client_from_service_settings(monkeypatch) -> None:
    """Field Capture should translate its explicit credentials into the shared runtime."""

    captured: list[S3ClientRuntime] = []
    client = object()

    def fake_build_s3_client(runtime: S3ClientRuntime) -> object:
        """Capture the resolved runtime without constructing boto3 transport."""

        captured.append(runtime)
        return client

    monkeypatch.setattr(field_capture_storage, "_build_s3_client", fake_build_s3_client)
    settings = FieldCaptureSettings.from_env(field_capture_settings_values())

    presigner = S3Presigner(settings.s3)

    assert presigner._client is client
    assert len(captured) == 1
    runtime = captured[0]
    assert runtime.endpoint_url == settings.s3.endpoint_url
    assert runtime.region_name == settings.s3.region
    assert runtime.access_key_id == settings.s3.access_key_id
    assert runtime.secret_access_key == settings.s3.secret_access_key
    assert runtime.signature_version == "s3v4"


def test_media_worker_finalizes_photo_without_starting_stt() -> None:
    """Photo jobs drain from the durable queue without a needless GPU cold start."""

    class RecordingMediaJobs:
        completed: list[tuple[object, object]] = []

        def complete_media_job(self, job_id: object, transcript: object = None) -> None:
            self.completed.append((job_id, transcript))

        def fail_media_job(self, *_: object) -> None:
            raise AssertionError("a photo job must not fail")

    repository = SimpleNamespace(media_jobs=RecordingMediaJobs())
    worker = MediaWorker(
        settings=FieldCaptureSettings.from_env(field_capture_settings_values()),
        worker_settings=MediaWorkerSettings.from_env({}),
        repository=repository,  # type: ignore[arg-type]
        storage=SimpleNamespace(),  # type: ignore[arg-type]
    )
    job = MediaProcessingJob(
        job_id=uuid4(),
        media_id=uuid4(),
        bucket="ihv-cenic",
        object_key="IHV/SCOUT/user/session/media/photo.jpg",
        media_kind="photo",
        content_type="image/jpeg",
        content_length=42,
    )

    worker._process(job)

    assert repository.media_jobs.completed == [(job.job_id, None)]


def test_s3_presign_uses_server_owned_key_and_signed_content_type() -> None:
    """Client filenames cannot select an arbitrary S3 prefix or object key."""

    calls: list[dict[str, object]] = []

    class FakeS3:
        def generate_presigned_url(self, _: str, **kwargs: object) -> str:
            calls.append(kwargs)
            return "https://s3.example.test/signed"

    settings = FieldCaptureSettings.from_env(field_capture_settings_values())
    upload = S3Presigner(settings.s3, FakeS3()).create_upload(
        owner_id="user_123",
        parent_id=uuid4(),
        media_id=uuid4(),
        filename="../../grape-photo.jpg",
        content_type="image/jpeg",
        content_length=42,
    )

    assert upload.object_key.startswith("IHV/SCOUT/user_123/")
    assert upload.object_key.endswith("/grape-photo.jpg")
    assert calls[0]["Params"] and calls[0]["ExpiresIn"] == 900


def test_unauthorized_upload_parent_is_checked_before_s3_presigning() -> None:
    """A caller cannot obtain an S3 URL by guessing another user's event UUID."""

    class RejectingRepository:
        @property
        def media_records(self) -> "RejectingRepository":
            """Expose the direct media-record test double."""

            return self

        def require_owned_media_parent(self, *_: object) -> None:
            raise FieldCaptureNotFoundError("event")

    class RecordingPresigner:
        called = False

        def create_upload(self, **_: object) -> object:
            self.called = True
            raise AssertionError("unauthorized request must not be presigned")

    presigner = RecordingPresigner()
    request = PresignUploadRequest(
        event_id=uuid4(),
        filename="note.m4a",
        media_kind="audio",
        content_type="audio/mp4",
        content_length=42,
    )
    service = FieldCaptureMediaService(
        FieldCaptureSettings.from_env(field_capture_settings_values()),
        RejectingRepository(),
        presigner,  # type: ignore[arg-type]
    )

    with pytest.raises(FieldCaptureNotFoundError):
        service.presign_upload("user_123", request)
    assert presigner.called is False


def test_presigned_upload_exposes_all_signed_browser_headers() -> None:
    """The browser must receive every non-host header covered by the real signer."""
    from urllib.parse import parse_qs, urlsplit

    settings = FieldCaptureSettings.from_env(field_capture_settings_values())
    media_id = uuid4()
    upload = S3Presigner(settings.s3).create_upload(
        owner_id="user_123",
        parent_id=uuid4(),
        media_id=media_id,
        filename="photo.png",
        content_type="image/png",
        content_length=42,
    )
    signed = parse_qs(urlsplit(upload.url).query)["X-Amz-SignedHeaders"][0].split(";")
    assert {name.lower() for name in upload.headers} == set(signed) - {"host"}
    assert upload.headers == {
        "Content-Type": "image/png",
        "x-amz-meta-field-capture-owner": "user_123",
        "x-amz-meta-field-capture-media": str(media_id),
    }
