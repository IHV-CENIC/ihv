"""Same-origin CVAT launcher for dense vineyard video candidates."""

from __future__ import annotations

from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request as UrlRequest, urlopen

from common.s3.client import is_missing_object_error

from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from kubernetes import client
from pydantic import BaseModel, Field

from vision.semantic_launcher import controller, jobs, yolo_control, kubernetes_runtime as kube
from vision.semantic_launcher.storage import BUCKET, client as s3_client
from vision.semantic_launcher.contracts import (
    PROFILE,
    SOURCE_ROOTS,
    inspection_id,
    run_id,
    selected_streams,
    validate_source_key,
)

FRONTEND = Path(__file__).with_name("index.html")
YOLO_FRONTEND = Path(__file__).with_name("yolo.html")
PROFILE_DIR = Path("/profile")


PROFILE_PARAMETERS = ("prompts.json", "labels.json")


def _profile_paths() -> dict[str, Path]:
    """Return the mounted run parameters and the image-owned worker.

    The profile ConfigMap holds parameters only. The worker code ships in the
    digest-pinned launcher image, and each GPU Job checks it against its hash.

    Returns:
        The path of each parameter file and of ``worker.py``.

    Raises:
        ValueError: If the launcher image is not pinned by digest.
    """
    jobs.require_pinned_launcher(jobs.IMAGE)
    paths = {name: PROFILE_DIR / name for name in PROFILE_PARAMETERS}
    return {**paths, "worker.py": Path(jobs.IMAGE_WORKER_PATH)}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    controller.start_reconciler()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.get("/healthz")
def healthz():
    try:
        paths = _profile_paths()
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not all(path.is_file() for path in paths.values()):
        raise HTTPException(503, "semantic profile is not mounted")
    return {"status": "ok"}


def user_for(request: Request) -> dict:
    cookie = request.headers.get("cookie", "")
    if not cookie:
        raise HTTPException(401, "Sign in to CVAT first")
    api = os.environ.get("CVAT_BACKEND_URL", "http://cvat-backend-service:8080")
    headers = {
        "Cookie": cookie,
        "Accept": "application/vnd.cvat+json",
        "Host": os.environ.get("CVAT_PUBLIC_HOST", "cvat-ihv-cenic.nrp-nautilus.io"),
    }
    upstream = UrlRequest(f"{api}/api/users/self", headers=headers)
    try:
        with urlopen(upstream, timeout=8) as response:
            user = json.load(response)
    except (HTTPError, TimeoutError, OSError, ValueError) as exc:
        raise HTTPException(401, "CVAT session could not be verified") from exc
    if not user.get("id") or not user.get("is_active"):
        raise HTTPException(403, "An active CVAT account is required")
    membership_url = f"{api}/api/memberships?org=IHVCENIC&page_size=100"
    try:
        with urlopen(UrlRequest(membership_url, headers=headers), timeout=8) as response:
            memberships = json.load(response).get("results", [])
    except (HTTPError, TimeoutError, OSError, ValueError) as exc:
        raise HTTPException(403, "CVAT organization membership could not be verified") from exc
    allowed = any(
        item.get("user", {}).get("id") == user["id"]
        and item.get("is_active") is True
        and item.get("role") in ("owner", "maintainer")
        for item in memberships
    )
    if not allowed:
        raise HTTPException(403, "An IHV CVAT owner or maintainer account is required")
    return user


def mutation_user(request: Request) -> dict:
    user = user_for(request)
    origin = request.headers.get("origin")
    expected = os.environ.get("CVAT_PUBLIC_ORIGIN", "https://cvat-ihv-cenic.nrp-nautilus.io")
    cookie_token = request.cookies.get("csrftoken", "")
    header_token = request.headers.get("x-csrftoken", "")
    if (
        origin != expected
        or not cookie_token
        or not hmac.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(403, "CVAT CSRF check failed")
    return user


def source_identity(key: str) -> dict:
    validate_source_key(key)
    try:
        obj = s3_client().head_object(Bucket=BUCKET, Key=key)
    except ClientError as exc:
        if is_missing_object_error(exc):
            raise HTTPException(404, "Selected source was not found") from exc
        raise
    return {
        "key": key,
        "etag": obj["ETag"],
        "size": obj["ContentLength"],
        "modified": obj["LastModified"].isoformat(),
    }


class SourceRequest(BaseModel):
    key: str


class LaunchRequest(BaseModel):
    inspection_id: str
    streams: list[int]
    profile: str = PROFILE
    # A new pass starts a run after a finished one when the model or profile revision changed.
    new_pass: bool = False


class ControlsRequest(BaseModel):
    parallelism: int | None = Field(default=None, ge=1, le=16)
    paused: bool | None = None
    retry: str | None = None


@app.get("/dense-video/")
def page(request: Request):
    user_for(request)
    return FileResponse(FRONTEND)


@app.get("/dense-video/yolo/")
def yolo_page(request: Request):
    user_for(request)
    return FileResponse(YOLO_FRONTEND)


@app.get("/dense-video/api/yolo")
def yolo_status(request: Request):
    user_for(request)
    return [yolo_control.status(role) for role in ("semantic", "instance")]


class YoloControlRequest(BaseModel):
    running: bool


@app.patch("/dense-video/api/yolo/{role}")
def yolo_scale(request: Request, role: str, body: YoloControlRequest):
    mutation_user(request)
    try:
        return yolo_control.set_running(role, body.running)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/dense-video/api/me")
def me(request: Request):
    user = user_for(request)
    return {"id": user["id"], "username": user.get("username")}


@app.get("/dense-video/api/browse")
def browse(request: Request, prefix: str = SOURCE_ROOTS[0], continuation: str | None = None):
    user_for(request)
    if (
        not prefix.startswith(SOURCE_ROOTS)
        or not prefix.endswith("/")
        or ".." in prefix.split("/")
    ):
        raise HTTPException(400, "Browse within a sorted or unsorted source folder")
    args = {"Bucket": BUCKET, "Prefix": prefix, "Delimiter": "/", "MaxKeys": 500}
    if continuation:
        args["ContinuationToken"] = continuation
    page = s3_client().list_objects_v2(**args)
    return {
        "prefix": prefix,
        "folders": [item["Prefix"] for item in page.get("CommonPrefixes", [])],
        "videos": [
            {"key": item["Key"], "bytes": item["Size"]}
            for item in page.get("Contents", [])
            if item["Key"].lower().endswith((".mp4", ".insv"))
        ],
        "next": page.get("NextContinuationToken"),
    }


@app.post("/dense-video/api/inspections")
def create_inspection(request: Request, body: SourceRequest):
    mutation_user(request)
    try:
        identity = source_identity(body.key)
        identifier = inspection_id(identity["key"], identity["etag"], identity["size"])
        controller.create_inspection(identity, identifier)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": identifier, "source": identity, **controller.inspection_status(identifier)}


@app.get("/dense-video/api/inspections/{identifier}")
def get_inspection(request: Request, identifier: str):
    user_for(request)
    if len(identifier) != 20 or any(char not in "0123456789abcdef" for char in identifier):
        raise HTTPException(400, "Invalid inspection ID")
    return controller.inspection_status(identifier)


@app.get("/dense-video/api/inspections/{identifier}/preview/{ordinal}")
def preview(request: Request, identifier: str, ordinal: int):
    user_for(request)
    manifest = controller.inspection_manifest(identifier)
    if manifest is None or ordinal < 0 or ordinal >= len(manifest["streams"]):
        raise HTTPException(404, "Stream preview is unavailable")
    key = manifest["streams"][ordinal]["preview_key"]
    return Response(
        s3_client().get_object(Bucket=BUCKET, Key=key)["Body"].read(),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.post("/dense-video/api/runs")
def launch(request: Request, body: LaunchRequest):
    mutation_user(request)
    inspection = controller.inspection_manifest(body.inspection_id)
    if inspection is None:
        raise HTTPException(404, "Inspect the selected video first")
    try:
        if body.profile != PROFILE:
            raise ValueError("Choose the vineyard 11-label profile")
        streams = selected_streams(
            body.streams, [item["ordinal"] for item in inspection["streams"]]
        )
        existing = controller.active_run_for(body.inspection_id, streams, body.profile)
        if existing and not (
            body.new_pass and existing["state"] in controller.FINISHED_STATES
        ):
            return existing
        contents = {name: path.read_bytes() for name, path in _profile_paths().items()}
        hashes = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
        files = {name: contents[name] for name in PROFILE_PARAMETERS}
        s3 = s3_client()
        model_etag = s3.head_object(Bucket=BUCKET, Key=jobs.MODEL_KEY)["ETag"]
        runtime_etag = s3.head_object(Bucket=BUCKET, Key=jobs.RUNTIME_KEY)["ETag"]
        revision_source = {
            "files": hashes,
            "launcher_image": jobs.IMAGE,
            "gpu_image": jobs.GPU_IMAGE,
            "model_etag": model_etag,
            "runtime_etag": runtime_etag,
            "worker_source": jobs.IMAGE_WORKER_SOURCE,
        }
        revision = hashlib.sha256(
            json.dumps(revision_source, sort_keys=True).encode()
        ).hexdigest()
        identifier = run_id(body.inspection_id, streams, revision, body.profile)
        if existing and existing["id"] == identifier:
            # Nothing changed since the finished pass, so reopen it.
            return existing
        spec = {
            "id": identifier,
            "inspection_id": body.inspection_id,
            "source": inspection["source"],
            "streams": list(streams),
            "profile": body.profile,
            "revision": revision,
            "profile_hashes": hashes,
            "launcher_image": jobs.IMAGE,
            "gpu_image": jobs.GPU_IMAGE,
            "model_etag": model_etag,
            "runtime_etag": runtime_etag,
            "worker_source": jobs.IMAGE_WORKER_SOURCE,
        }
        controller.create_run(spec, files)
        controller.reconcile(identifier)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ClientError as exc:
        raise HTTPException(503, "SAM3 model or runtime is unavailable in S3") from exc
    return controller.status(identifier)


@app.get("/dense-video/api/runs")
def runs(request: Request):
    user_for(request)
    maps = client.CoreV1Api().list_namespaced_config_map(
        jobs.NAMESPACE, label_selector="app.kubernetes.io/name=semantic-launcher"
    )
    result = []
    for item in maps.items:
        name = kube.config_map_name(item)
        if name.startswith("semantic-run-"):
            result.append(controller.status(name.removeprefix("semantic-run-")))
    return result


@app.get("/dense-video/api/runs/{identifier}")
def run(request: Request, identifier: str):
    user_for(request)
    return controller.status(identifier)


@app.patch("/dense-video/api/runs/{identifier}/controls")
def controls(request: Request, identifier: str, body: ControlsRequest):
    mutation_user(request)
    change = body.model_dump(exclude_none=True)
    try:
        controller.update_controls(identifier, change)
        controller.reconcile(identifier)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return controller.status(identifier)
