"""Submit planned OpenDroneMap products to the internal ScaleODM service."""

from __future__ import annotations

import copy
import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from scripts.json_helpers import write_json

DEFAULT_ORTHOPHOTO_RESOLUTION = 0.1


class ScaleODMError(RuntimeError):
    """Raised when ScaleODM rejects or cannot answer a request."""


@dataclass(frozen=True)
class ScaleODMTaskRequest:
    """Describe one S3-backed task submitted to ScaleODM."""

    name: str
    read_s3_path: str
    write_s3_path: str
    options: tuple[tuple[str, object], ...]
    processing_mode: str = "standard"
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
    """Small stdlib-only client for the internal NodeODM-compatible API."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        opener: Callable[..., Any] = urlopen,
    ) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("ScaleODM URL must be an absolute http(s) URL")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._opener = opener

    def create_task(self, task: ScaleODMTaskRequest) -> dict[str, Any]:
        """Create one S3-backed ScaleODM task and return its response payload."""

        response = self._request_json("POST", "/task/new", task.payload())
        task_id = response.get("uuid")
        if not isinstance(task_id, str) or not task_id:
            raise ScaleODMError("ScaleODM response did not contain a task UUID")
        return response

    def task_info(self, task_id: str) -> dict[str, Any]:
        """Return the current status payload for a submitted task."""

        return self._request_json("GET", f"/task/{task_id}/info")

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
    """Build a ScaleODM request from one planned OpenDroneMap derivative job."""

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


def build_scaleodm_submission_report(
    report: Mapping[str, Any],
    *,
    client: ScaleODMClient | None = None,
    apply: bool = False,
    submitted_at: str | None = None,
) -> dict[str, Any]:
    """Plan or submit all pending OpenDroneMap jobs in a derivative report.

    The default is a no-side-effect plan.  Applying requires a client and only touches jobs
    whose planned tool is ``opendronemap``.  Existing task IDs are preserved so rerunning the
    command against its output report does not submit duplicate workflows.
    """

    if apply and client is None:
        raise ValueError("an HTTP client is required when apply=True")

    result = copy.deepcopy(dict(report))
    jobs = [dict(job) for job in result.get("derivative_jobs", [])]
    counts = {
        "already_submitted_count": 0,
        "eligible_job_count": 0,
        "failed_count": 0,
        "planned_count": 0,
        "skipped_count": 0,
        "submitted_count": 0,
    }
    for job in jobs:
        if not _is_scaleodm_job(job):
            continue
        counts["eligible_job_count"] += 1
        metadata = dict(job.get("scaleodm") or {})
        if metadata.get("task_id"):
            counts["already_submitted_count"] += 1
            metadata.setdefault("backend", "scaleodm")
            metadata.setdefault("status", "submitted")
            job["scaleodm"] = metadata
            continue

        try:
            task = build_scaleodm_task_request(job)
        except (KeyError, TypeError, ValueError) as exc:
            metadata.update(
                {
                    "backend": "scaleodm",
                    "error": str(exc),
                    "status": "failed",
                }
            )
            counts["failed_count"] += 1
            job["scaleodm"] = metadata
            continue

        metadata.update(
            {
                "backend": "scaleodm",
                "request": task.payload(),
                "status": "planned" if not apply else "submitting",
            }
        )
        if not apply:
            counts["planned_count"] += 1
            job["scaleodm"] = metadata
            continue

        try:
            response = client.create_task(task)  # type: ignore[union-attr]
        except ScaleODMError as exc:
            metadata.update({"error": str(exc), "status": "failed"})
            counts["failed_count"] += 1
        else:
            metadata.update(
                {
                    "api_url": client.base_url,  # type: ignore[union-attr]
                    "status": "submitted",
                    "submitted_at": submitted_at or _utc_now(),
                    "task_id": response["uuid"],
                }
            )
            counts["submitted_count"] += 1
        job["scaleodm"] = metadata

    result["derivative_jobs"] = jobs
    summary = dict(result.get("summary") or {})
    summary["scaleodm_execution"] = {
        "apply": apply,
        "backend": "scaleodm",
        **counts,
    }
    result["summary"] = summary
    return result


def write_scaleodm_submission_report(
    report_path: str | Path,
    output_path: str | Path,
    *,
    scaleodm_url: str | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Read, plan or submit, and write a ScaleODM execution report."""

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    client = ScaleODMClient(scaleodm_url) if apply and scaleodm_url else None
    result = build_scaleodm_submission_report(report, client=client, apply=apply)
    write_json(Path(output_path), result, create_parents=True, sort_keys=True)
    return result


def _is_scaleodm_job(job: Mapping[str, Any]) -> bool:
    """Return whether a derivative row is an OpenDroneMap submission."""

    return (
        job.get("product_name") == "odm"
        and job.get("required_tool") == "opendronemap"
        and job.get("status", "planned") == "planned"
    )


def _required_text(job: Mapping[str, Any], key: str) -> str:
    """Read one non-empty text field from a derivative row."""

    value = str(job.get(key) or "").strip()
    if not value:
        raise ValueError(f"ScaleODM derivative job is missing {key}")
    return value


def _orthophoto_resolution() -> float:
    """Return the configurable multispectral ODM output-resolution request.

    A small positive request keeps ODM from downscaling input imagery while still allowing its
    GSD cap to select a physically supported output resolution. Set
    ``MAP_SCALEODM_ORTHOPHOTO_RESOLUTION`` to a larger value for future lower-resolution runs.
    """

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


def _utc_now() -> str:
    """Return a UTC timestamp suitable for an execution report."""

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


__all__ = [
    "ScaleODMClient",
    "ScaleODMError",
    "ScaleODMTaskRequest",
    "build_scaleodm_submission_report",
    "build_scaleodm_task_request",
    "write_scaleodm_submission_report",
]
