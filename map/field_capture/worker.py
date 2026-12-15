"""Scale-to-zero worker that drains durable PostGIS jobs through the internal STT Service."""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from map.field_capture.persistence.media_job_projection import MediaProcessingJob
from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings
from map.field_capture.storage import S3Presigner
from common.config.environment import bounded_int_env


class MediaWorkerError(RuntimeError):
    """Raised when an object cannot be processed by the private media worker."""


@dataclass(frozen=True)
class MediaWorkerSettings:
    """Bounded poll, lease, and cold-start retry values for a KEDA-managed worker."""

    poll_seconds: int
    lease_seconds: int
    stt_ready_timeout_seconds: int

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "MediaWorkerSettings":
        """Read worker-only values without widening the public API configuration contract."""

        values = os.environ if environ is None else environ
        return cls(
            poll_seconds=bounded_int_env(
                "FIELD_CAPTURE_WORKER_POLL_SECONDS",
                default=5,
                minimum=1,
                maximum=60,
                environ=values,
                error_type=MediaWorkerError,
            ),
            lease_seconds=bounded_int_env(
                "FIELD_CAPTURE_WORKER_LEASE_SECONDS",
                default=900,
                minimum=60,
                maximum=4 * 3600,
                environ=values,
                error_type=MediaWorkerError,
            ),
            stt_ready_timeout_seconds=bounded_int_env(
                "FIELD_CAPTURE_STT_READY_TIMEOUT_SECONDS",
                default=600,
                minimum=30,
                maximum=1800,
                environ=values,
                error_type=MediaWorkerError,
            ),
        )


@dataclass
class MediaWorker:
    """Claim one job at a time so one GPU STT pod remains sufficient for this first slice."""

    settings: FieldCaptureSettings
    worker_settings: MediaWorkerSettings
    repository: FieldCaptureRepository
    storage: S3Presigner

    def run_forever(self) -> None:
        """Drain direct queue-owner jobs until KEDA scales this Deployment to zero.

        Each queue operation resolves the connection-bound owner anew so the aggregate
        repository can reconnect before a later lease, claim, completion, or failure update.
        """

        while True:
            self.repository.media_jobs.requeue_stale_media_jobs(
                self.worker_settings.lease_seconds
            )
            job = self.repository.media_jobs.claim_next_media_job()
            if job is None:
                time.sleep(self.worker_settings.poll_seconds)
                continue
            self._process(job)

    def _process(self, job: MediaProcessingJob) -> None:
        """Complete one media job, transcribing it when it carries audio.

        A photo needs no transcript, so it completes immediately. Any failure marks the
        job failed rather than leaving it claimed forever.
        """

        try:
            if job.media_kind == "photo":
                self.repository.media_jobs.complete_media_job(job.job_id)
                return
            transcript = self._transcribe(job)
            self.repository.media_jobs.complete_media_job(job.job_id, transcript)
        except Exception as exc:
            self.repository.media_jobs.fail_media_job(job.job_id, _safe_error(exc))

    def _transcribe(self, job: MediaProcessingJob) -> str:
        """Download one recording and return its transcript.

        The downloaded size is checked against the recorded length, so a truncated
        download is never transcribed as if it were complete.

        Raises:
            MediaWorkerError: If the download is incomplete or the transcript fails.
        """

        with tempfile.TemporaryDirectory() as temporary_dir:
            filename = Path(job.object_key).name or "recording"
            media_path = Path(temporary_dir) / filename
            self.storage.download_file(job.bucket, job.object_key, media_path)
            if media_path.stat().st_size != job.content_length:
                raise MediaWorkerError(
                    "downloaded object size did not match the queued media record"
                )
            return self._request_transcript(media_path, job.content_type)

    def _request_transcript(self, media_path: Path, content_type: str) -> str:
        """Send one recording to the speech service, waiting for it to become ready.

        The service loads a model on start, so the request retries until the configured
        readiness deadline rather than failing the job on a cold start.
        """

        import requests

        deadline = time.monotonic() + self.worker_settings.stt_ready_timeout_seconds
        while True:
            try:
                response = self._post_media(media_path, content_type)
            except requests.RequestException as exc:
                last_error: Exception = exc
            else:
                outcome = _transcript_or_retry_reason(response)
                if isinstance(outcome, str):
                    return outcome
                last_error = outcome
            if time.monotonic() >= deadline:
                raise MediaWorkerError(
                    "internal STT service did not become ready in time"
                ) from last_error
            time.sleep(self.worker_settings.poll_seconds)

    def _post_media(self, media_path: Path, content_type: str) -> Any:
        """Send one recording to the speech service and return its response.

        Args:
            media_path: Downloaded recording.
            content_type: Media type recorded for the upload.

        Returns:
            The service response, whatever status it carries.

        Raises:
            requests.RequestException: If the request itself could not complete.
        """

        import requests

        headers = (
            {"Authorization": f"Bearer {self.settings.stt.api_key}"}
            if self.settings.stt.api_key
            else {}
        )
        with media_path.open("rb") as media:
            return requests.post(
                self.settings.stt.url,
                data={"model": self.settings.stt.model, "response_format": "json"},
                files={"file": (media_path.name, media, content_type)},
                headers=headers,
                timeout=(10, self.settings.stt.timeout_seconds),
            )


def _transcript_or_retry_reason(response: Any) -> str | MediaWorkerError:
    """Classify one speech-service response as a transcript or a reason to retry.

    The three status classes mean different things. A client error is the service
    refusing this recording, so the job fails immediately and never retries. A server
    error is usually a model still loading, so it becomes a retry reason. A success
    must still carry text, because a response without it cannot be stored.

    Args:
        response: Speech-service response.

    Returns:
        The transcript, or the error explaining why the caller should retry.

    Raises:
        MediaWorkerError: If the service refused the recording, or answered with a
            body that is not JSON carrying a text transcript.
    """

    if 400 <= response.status_code < 500:
        raise MediaWorkerError(
            f"STT service rejected the media with HTTP {response.status_code}"
        )
    if response.status_code >= 500:
        return MediaWorkerError(f"STT service returned {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise MediaWorkerError("STT response was not valid JSON") from exc
    transcript = payload.get("text")
    if not isinstance(transcript, str):
        raise MediaWorkerError("STT response did not contain a text transcript")
    return transcript


def main() -> None:
    """Run the private worker process controlled by KEDA's PostgreSQL queue scaler."""

    settings = FieldCaptureSettings.from_env()
    repository = FieldCaptureRepository.from_settings(settings.postgres)
    try:
        MediaWorker(
            settings=settings,
            worker_settings=MediaWorkerSettings.from_env(),
            repository=repository,
            storage=S3Presigner(settings.s3),
        ).run_forever()
    finally:
        repository.close()


def _safe_error(error: Exception) -> str:
    """Persist a bounded operational summary without retaining endpoint response bodies."""

    if isinstance(error, MediaWorkerError):
        return str(error)
    return f"{type(error).__name__}: media processing failed"


if __name__ == "__main__":
    main()
