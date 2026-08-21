"""Own shared InfluxDB request setup and JSON/Flux transport for operator probes."""

from __future__ import annotations

import base64
import csv
import io
import json
import ssl
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts import config_loading
from scripts.config_loading import load_config_section
from scripts.config_placeholders import is_placeholder
from scripts.service_urls import normalize_influxdb_base_url


INFLUXDB_CREDENTIALS_PATH = Path("dashboard/influxdb-credentials.secret.yaml")
INFLUXDB_QUERY_PATHS = ("/api/v2/query", "/public/api/v2/query")


@dataclass(frozen=True)
class InfluxRequestContext:
    """Carry one authenticated InfluxDB request contract across a probe run.

    Attributes:
        base_url: Normalized InfluxDB API base URL.
        config: Loaded InfluxDB configuration, including organization selection.
        headers: Authentication headers for API calls.
        auth_mode: Auth path selected for the probe, such as ``"token"`` or ``"session"``.
        ssl_context: TLS context configured for the target endpoint.
    """

    base_url: str
    config: dict[str, Any]
    headers: dict[str, str]
    auth_mode: str
    ssl_context: ssl.SSLContext | None


def load_config(path: Path) -> dict[str, Any]:
    """Load and return the InfluxDB credentials/configuration section from YAML."""
    return load_config_section(path, "influxdb")


def basic_auth_header(config: dict[str, Any]) -> str:
    """Build the HTTP Basic Authorization header from the configured credentials."""
    auth = config.get("auth") or {}
    username = auth.get("username")
    password = auth.get("password")
    if isinstance(username, str) and isinstance(password, str):
        if not is_placeholder(username) and not is_placeholder(password):
            raw = f"{username}:{password}".encode("utf-8")
            basic = base64.b64encode(raw).decode("ascii")
            return f"Basic {basic}"
    raise ValueError("No usable InfluxDB username/password found for session bootstrap")


def build_auth_headers(config: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Choose token auth when available and otherwise return Basic-auth bootstrap headers."""
    auth = config.get("auth") or {}
    token_read = auth.get("token_read")
    if isinstance(token_read, str) and not is_placeholder(token_read):
        return {"Authorization": f"Token {token_read}"}, "token"
    return {"Authorization": basic_auth_header(config)}, "basic-bootstrap"


def signin_session_headers(
    *,
    base_url: str,
    config: dict[str, Any],
    ssl_context: ssl.SSLContext | None,
) -> tuple[dict[str, str], str]:
    """Exchange Basic auth credentials for an InfluxDB session cookie."""
    request = Request(
        f"{base_url}/api/v2/signin",
        headers={"Authorization": basic_auth_header(config)},
        method="POST",
    )
    with urlopen(request, context=ssl_context) as response:
        cookie = response.headers.get("Set-Cookie")
    if not cookie:
        raise ValueError("InfluxDB signin succeeded but did not return a session cookie")
    return {"Cookie": cookie.split(";", 1)[0]}, "session"


def load_request_context(config_path: Path) -> InfluxRequestContext:
    """Load config and establish the authenticated request contract for one probe run.

    Args:
        config_path: Path to the InfluxDB credentials configuration.

    Returns:
        Normalized URL, auth headers, selected auth mode, TLS context, and original config.

    Raises:
        ValueError: If the configured authentication cannot establish a usable session.
    """
    config = load_config(config_path)
    base_url = normalize_influxdb_base_url(str(config.get("url", "")))
    headers, auth_mode = build_auth_headers(config)
    ssl_context = config_loading.build_ssl_context(config)
    if auth_mode == "basic-bootstrap":
        headers, auth_mode = signin_session_headers(
            base_url=base_url,
            config=config,
            ssl_context=ssl_context,
        )
    return InfluxRequestContext(
        base_url=base_url,
        config=config,
        headers=headers,
        auth_mode=auth_mode,
        ssl_context=ssl_context,
    )


def organization_query_params(config: dict[str, Any]) -> dict[str, str]:
    """Return the InfluxDB organization query parameters from one probe configuration.

    Args:
        config: Loaded InfluxDB configuration with ``org_id`` or ``org`` selection.

    Returns:
        Query parameters using the explicit organization ID when available, otherwise its name.

    Raises:
        ValueError: If neither a usable organization ID nor organization name is configured.
    """
    org_id = config.get("org_id")
    org = config.get("org")
    if isinstance(org_id, str) and not is_placeholder(org_id):
        return {"orgID": org_id}
    if isinstance(org, str) and not is_placeholder(org):
        return {"org": org}
    raise ValueError("InfluxDB config requires org_id or org for query inspection")


def query_path(config: dict[str, Any]) -> str:
    """Return the configured allowlisted Flux query endpoint."""

    path = config.get("query_path", INFLUXDB_QUERY_PATHS[0])
    if path not in INFLUXDB_QUERY_PATHS:
        raise ValueError(f"Unsupported InfluxDB query path: {path!r}")
    return str(path)


def api_json_request(
    request_context: InfluxRequestContext,
    path: str,
    *,
    method: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Issue an authenticated InfluxDB request and return its JSON object response.

    Args:
        request_context: Authenticated request setup for the current probe run.
        path: API path, optionally including encoded query parameters.
        method: HTTP method used for the request.
        payload: Optional JSON object encoded as the request body.

    Returns:
        Decoded JSON object returned by the InfluxDB API.

    Raises:
        ValueError: If the InfluxDB response is not a JSON object.
    """
    data = None
    headers = {**request_context.headers, "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(
        f"{request_context.base_url}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urlopen(request, context=request_context.ssl_context) as response:
        decoded = json.loads(response.read().decode("utf-8"))
    if not isinstance(decoded, dict):
        raise ValueError("InfluxDB JSON response is not an object")
    return decoded


def api_get_json(request_context: InfluxRequestContext, path: str) -> dict[str, Any]:
    """Issue a JSON GET request using the shared InfluxDB request contract."""
    return api_json_request(request_context, path, method="GET")


def api_empty_request(
    request_context: InfluxRequestContext,
    path: str,
    *,
    method: str,
) -> int:
    """Issue an authenticated request whose successful response has no JSON body."""

    request = Request(
        f"{request_context.base_url}{path}",
        headers=request_context.headers,
        method=method,
    )
    with urlopen(request, context=request_context.ssl_context) as response:
        return response.status


def api_flux_query(
    request_context: InfluxRequestContext,
    query: str,
) -> str:
    """Execute a Flux query and return its annotated CSV response body.

    Args:
        request_context: Authenticated request setup for the current probe run.
        query: Flux source text to submit.

    Returns:
        Annotated CSV response body.

    Raises:
        ValueError: If the request context has no usable InfluxDB organization selection.
    """
    params = organization_query_params(request_context.config)

    request = Request(
        f"{request_context.base_url}{query_path(request_context.config)}?{urlencode(params)}",
        data=query.encode("utf-8"),
        headers={
            **request_context.headers,
            "Accept": "application/csv",
            "Content-Type": "application/vnd.flux",
        },
        method="POST",
    )
    with urlopen(request, context=request_context.ssl_context) as response:
        return response.read().decode("utf-8")


def measurement_names(
    request_context: InfluxRequestContext,
    *,
    bucket_name: str,
    range_start: str,
) -> list[str]:
    """Return the distinct measurement names observed in one bucket.

    Args:
        request_context: Authenticated request setup for the current probe run.
        bucket_name: Bucket to inspect for measurement names.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Sorted distinct measurement names observed in the requested window.
    """
    query = f'''
import "influxdata/influxdb/schema"

schema.measurements(bucket: "{bucket_name}", start: {range_start})
'''.strip()
    payload = api_flux_query(request_context, query)
    return parse_annotated_csv_values(payload, ["_value"])


def parse_annotated_csv_values(payload: str, columns: list[str]) -> list[str]:
    """Extract distinct non-empty values from selected annotated-CSV columns."""
    data_lines = [line for line in payload.splitlines() if line and not line.startswith("#")]
    if not data_lines:
        return []

    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    values: list[str] = []
    for row in reader:
        for column in columns:
            value = row.get(column)
            if value:
                values.append(value)
                break

    return sorted(set(values))
