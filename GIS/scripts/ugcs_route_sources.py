"""Load shared local or S3 JSON sources for UgCS route commands.

Boundary and summary entrypoints use this module for deterministic source discovery and one
shared payload contract. CLI argument policy lives in
:mod:`GIS.scripts.ugcs_route_source_arguments`.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from GIS.scripts.text_normalization import normalize_text
from scripts.s3_uri import parse_s3_uri


@dataclass(frozen=True)
class SourcePayload:
    """One UgCS export JSON payload and its source metadata.

    Attributes:
        name: Source filename used for stable ordering and output folders.
        uri: Local path or S3 URI used for evidence in generated artifacts.
        payload: Parsed UgCS JSON object.
    """

    name: str
    uri: str
    payload: Mapping[str, Any]


def load_local_sources(input_path: Path) -> list[SourcePayload]:
    """Load UgCS JSON source files from one local file or directory.

    Args:
        input_path: One JSON file or a directory whose direct ``*.json`` children are scanned.

    Returns:
        Mapping-valued sources in stable filename order, excluding hidden system sidecars.
    """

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
    """Load UgCS JSON source files directly from an S3 prefix.

    Args:
        s3_uri: Bucket and optional prefix containing UgCS JSON objects.
        endpoint_url: Optional S3-compatible endpoint override.
        aws_cli: AWS CLI executable used for listing and object reads.

    Returns:
        Mapping-valued sources in stable object-key order.

    Raises:
        RuntimeError: If an AWS CLI listing or object read fails.
        ValueError: If ``s3_uri`` is not a valid S3 URI.
    """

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


def load_sources(
    *,
    input_path: Path | None,
    s3_uri: str | None,
    endpoint_url: str | None,
    aws_cli: str = "aws",
) -> list[SourcePayload]:
    """Load UgCS payloads from exactly one configured source.

    Args:
        input_path: Local JSON file or directory, when local input was selected.
        s3_uri: S3 prefix, when remote input was selected.
        endpoint_url: Optional S3-compatible endpoint override.
        aws_cli: AWS CLI executable used for remote reads.

    Returns:
        Source payloads in deterministic filename or object-key order.

    Raises:
        ValueError: If both source kinds or neither source kind are configured.
    """

    if (input_path is None) == (s3_uri is None):
        raise ValueError("Exactly one of input_path or s3_uri is required")
    if input_path is not None:
        return load_local_sources(input_path)
    if s3_uri is None:
        raise ValueError("Exactly one of input_path or s3_uri is required")
    return load_s3_sources(
        s3_uri,
        endpoint_url=endpoint_url,
        aws_cli=aws_cli,
    )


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


__all__ = [
    "SourcePayload",
    "load_local_sources",
    "load_s3_sources",
    "load_sources",
]
