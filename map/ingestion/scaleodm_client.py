"""Build ScaleODM task requests and create NodeODM-compatible tasks.

This module owns the ScaleODM HTTP transport, request payload shape, and adaptation of planned
OpenDroneMap jobs into S3-backed task requests. Execution-report orchestration lives in
``map.ingestion.scaleodm_submission``.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


DEFAULT_ORTHOPHOTO_RESOLUTION = 0.1


class ScaleODMError(RuntimeError):
    """Raised when ScaleODM rejects or cannot answer a task-creation request."""


@dataclass(frozen=True)
class ScaleODMTaskRequest:
    """Describe one S3-backed task to create in ScaleODM."""

    name: str
    read_s3_path: str
    write_s3_path: str
    options: tuple[tuple[str, object], ...]
    s3_endpoint: str | None = None
    s3_region: str | None = None

    def payload(self) -> dict[str, object]:
        """Return the JSON request body expected by ScaleODM."""

        payload: dict[str, object] = {
            "name": self.name,
            "readS3Path": self.read_s3_path,
            "writeS3Path": self.write_s3_path,
            "options": json.dumps(
                [{"name": name, "value": value} for name, value in self.options]
            ),
        }
        if self.s3_endpoint:
            payload["s3Endpoint"] = self.s3_endpoint
        if self.s3_region:
            payload["s3Region"] = self.s3_region
        return payload


class ScaleODMClient:
    """Small stdlib-only client for creating internal NodeODM-compatible tasks."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        opener: Callable[..., Any] = urlopen,
    ) -> None:
        """Configure task creation against one absolute ScaleODM HTTP endpoint.

        Args:
            base_url: Absolute HTTP(S) URL for the ScaleODM service.
            timeout: Maximum seconds to wait for each API response.
            opener: Injectable URL opener used by tests.

        Raises:
            ValueError: If ``base_url`` is not an absolute HTTP(S) URL.
        """

        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("ScaleODM URL must be an absolute http(s) URL")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._opener = opener

    def create_task(self, task: ScaleODMTaskRequest) -> dict[str, Any]:
        """Create one S3-backed ScaleODM task and return its response payload.

        Args:
            task: S3-backed task request to create.

        Returns:
            JSON object returned by ScaleODM after validating its task UUID.

        Raises:
            ScaleODMError: If the API fails or omits a task UUID.
        """

        response = self._request_json("POST", "/task/new", task.payload())
        task_id = response.get("uuid")
        if not isinstance(task_id, str) or not task_id:
            raise ScaleODMError("ScaleODM response did not contain a task UUID")
        return response

    def _request_json(
        self,
        method: str,
        path: str,
        payload: Mapping[str, object] | None = None,
    ) -> dict[str, Any]:
        """Send one JSON request and normalize transport/API failures."""

        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw = response.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ScaleODMError(
                f"ScaleODM {method} {path} failed with HTTP {exc.code}: {detail}"
            ) from exc
        except URLError as exc:
            raise ScaleODMError(f"ScaleODM {method} {path} failed: {exc.reason}") from exc

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ScaleODMError(f"ScaleODM {method} {path} returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise ScaleODMError(f"ScaleODM {method} {path} returned a non-object JSON payload")
        return result


def build_scaleodm_task_request(job: Mapping[str, Any]) -> ScaleODMTaskRequest:
    """Build a ScaleODM request from one planned OpenDroneMap derivative job.

    Args:
        job: Planned derivative job containing source, destination, ID, and asset-class fields.

    Returns:
        S3-backed ScaleODM task request with source-appropriate processing options.

    Raises:
        ValueError: If a required job field or configured resolution is invalid.
    """

    source_uri = _required_text(job, "source_uri")
    destination_uri = _required_text(job, "destination_uri")
    job_id = _required_text(job, "job_id")
    asset_class = str(job.get("source_asset_class") or "")
    options: tuple[tuple[str, object], ...]
    if asset_class == "drone_multispectral":
        options = (
            ("radiometric-calibration", "camera"),
            ("orthophoto-resolution", _orthophoto_resolution()),
        )
    else:
        options = (("fast-orthophoto", True),)
    return ScaleODMTaskRequest(
        name=_safe_task_name(job_id),
        read_s3_path=_s3_directory(source_uri),
        write_s3_path=_s3_directory(destination_uri),
        options=options,
        s3_endpoint=os.getenv("MAP_SCALEODM_S3_ENDPOINT") or None,
        s3_region=os.getenv("MAP_SCALEODM_S3_REGION") or None,
    )


def _required_text(job: Mapping[str, Any], key: str) -> str:
    """Read one non-empty text field from a derivative row."""

    value = str(job.get(key) or "").strip()
    if not value:
        raise ValueError(f"ScaleODM derivative job is missing {key}")
    return value


def _orthophoto_resolution() -> float:
    """Return the configurable multispectral ODM output-resolution request."""

    raw = os.getenv(
        "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION",
        str(DEFAULT_ORTHOPHOTO_RESOLUTION),
    ).strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(
            "MAP_SCALEODM_ORTHOPHOTO_RESOLUTION must be a positive number"
        ) from exc
    if value <= 0:
        raise ValueError("MAP_SCALEODM_ORTHOPHOTO_RESOLUTION must be a positive number")
    return value


def _safe_task_name(job_id: str) -> str:
    """Convert an IHV job ID into a ScaleODM shell-safe project name."""

    normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", job_id).strip("-._")
    return f"ihv-{normalized or 'odm-job'}"[:120]


def _s3_directory(uri: str) -> str:
    """Normalize an S3 object/prefix URI to the directory form ScaleODM expects."""

    if not uri.startswith("s3://"):
        raise ValueError(f"ScaleODM paths must use s3:// URIs: {uri}")
    return uri.rstrip("/") + "/"


__all__ = [
    "ScaleODMClient",
    "ScaleODMError",
    "ScaleODMTaskRequest",
    "build_scaleodm_task_request",
]
