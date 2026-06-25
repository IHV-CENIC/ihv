"""Shared UgCS route JSON source loading helpers."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from GIS.scripts.text_normalization import normalize_text


DEFAULT_SOURCE_S3_URI = "s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/"
DEFAULT_ENDPOINT_URL = "https://s3-west.nrp-nautilus.io"
UNSAFE_PATH_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class SourcePayload:
    """One UgCS export JSON payload and its source metadata."""

    name: str
    uri: str
    payload: Mapping[str, Any]


def parse_s3_uri(uri: str) -> tuple[str, str]:
    """Parse an ``s3://`` URI into bucket and prefix components."""
    value = uri.strip()
    if not value.lower().startswith("s3://"):
        raise ValueError(f"Not an s3:// URI: {uri}")
    body = value[5:]
    bucket, _, prefix = body.partition("/")
    if not bucket:
        raise ValueError(f"Missing bucket in S3 URI: {uri}")
    return bucket, prefix.strip("/")


def safe_path_component(value: str, *, fallback: str = "unnamed") -> str:
    """Return a readable filesystem-safe path component."""
    text = normalize_text(value)
    text = text.replace("/", " - ")
    text = UNSAFE_PATH_CHARS_RE.sub("-", text)
    text = WHITESPACE_RE.sub(" ", text).strip(" .-_")
    return text or fallback


def load_local_sources(input_path: Path) -> list[SourcePayload]:
    """Load UgCS JSON source files from one local file or directory."""
    paths = [input_path] if input_path.is_file() else sorted(input_path.glob("*.json"))
    sources: list[SourcePayload] = []
    for path in paths:
        if _should_ignore_source_name(path.name):
            continue
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, Mapping):
            sources.append(SourcePayload(name=path.name, uri=str(path), payload=payload))
    return sources


def load_s3_sources(
    s3_uri: str,
    *,
    endpoint_url: str | None,
    aws_cli: str = "aws",
) -> list[SourcePayload]:
    """Load UgCS JSON source files directly from an S3 prefix."""
    bucket, prefix = parse_s3_uri(s3_uri)
    sources: list[SourcePayload] = []
    for key in _list_s3_json_keys(
        bucket,
        prefix,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
    ):
        name = Path(key).name
        uri = f"s3://{bucket}/{key}"
        payload = _read_s3_json(uri, endpoint_url=endpoint_url, aws_cli=aws_cli)
        if isinstance(payload, Mapping):
            sources.append(SourcePayload(name=name, uri=uri, payload=payload))
    return sources


def _list_s3_json_keys(
    bucket: str,
    prefix: str,
    *,
    endpoint_url: str | None,
    aws_cli: str,
) -> list[str]:
    """Return non-hidden JSON object keys below an S3 prefix."""
    keys: list[str] = []
    continuation_token: str | None = None
    while True:
        command = _aws_base_command(aws_cli, endpoint_url)
        command.extend(["s3api", "list-objects-v2", "--bucket", bucket])
        if prefix:
            command.extend(["--prefix", prefix])
        if continuation_token:
            command.extend(["--continuation-token", continuation_token])
        payload = _run_json_command(command)
        for item in payload.get("Contents") or []:
            if not isinstance(item, Mapping):
                continue
            key = normalize_text(item.get("Key"))
            if key.lower().endswith(".json") and not _should_ignore_source_name(
                Path(key).name
            ):
                keys.append(key)
        if not payload.get("IsTruncated"):
            break
        continuation_token = normalize_text(payload.get("NextContinuationToken")) or None
        if continuation_token is None:
            break
    return sorted(keys)


def _read_s3_json(
    uri: str,
    *,
    endpoint_url: str | None,
    aws_cli: str,
) -> Any:
    """Read one JSON object from S3 using the AWS CLI."""
    command = _aws_base_command(aws_cli, endpoint_url)
    command.extend(["s3", "cp", uri, "-"])
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(f"Failed to read {uri}: {message}")
    return json.loads(proc.stdout)


def _aws_base_command(aws_cli: str, endpoint_url: str | None) -> list[str]:
    """Build an AWS CLI command prefix."""
    command = [aws_cli]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    return command


def _run_json_command(command: Sequence[str]) -> dict[str, Any]:
    """Run a command and decode its JSON object output."""
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown command failure"
        raise RuntimeError(message)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("Command JSON output was not an object")
    return payload


def _should_ignore_source_name(name: str) -> bool:
    """Return whether a source filename is an ignored system sidecar."""
    return name.startswith(".") or name.startswith("._")
