"""Shared configuration and auth helpers for InfluxDB operator scripts."""

from __future__ import annotations

import base64
import csv
import io
import ssl
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts import config_loading
from scripts.config_placeholders import is_placeholder


build_ssl_context = config_loading.build_ssl_context


def load_config(path: Path) -> dict[str, Any]:
    """Load and return the InfluxDB credentials/configuration section from YAML."""
    return config_loading.load_config_section(path, "influxdb")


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


def api_flux_query(
    *,
    base_url: str,
    config: dict[str, Any],
    headers: dict[str, str],
    query: str,
    ssl_context: ssl.SSLContext | None,
) -> str:
    """Execute a Flux query and return the annotated CSV response body."""
    params: dict[str, str] = {}
    org_id = config.get("org_id")
    org = config.get("org")
    if isinstance(org_id, str) and not is_placeholder(org_id):
        params["orgID"] = org_id
    elif isinstance(org, str) and not is_placeholder(org):
        params["org"] = org
    else:
        raise ValueError("InfluxDB config requires org_id or org for query inspection")

    request = Request(
        f"{base_url}/api/v2/query?{urlencode(params)}",
        data=query.encode("utf-8"),
        headers={
            **headers,
            "Accept": "application/csv",
            "Content-Type": "application/vnd.flux",
        },
        method="POST",
    )
    with urlopen(request, context=ssl_context) as response:
        return response.read().decode("utf-8")


def measurement_names(
    *,
    base_url: str,
    bucket_name: str,
    config: dict[str, Any],
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    range_start: str,
) -> list[str]:
    """Return the distinct measurement names observed in one bucket."""
    query = f'''
import "influxdata/influxdb/schema"

schema.measurements(bucket: "{bucket_name}", start: {range_start})
'''.strip()
    payload = api_flux_query(
        base_url=base_url,
        config=config,
        headers=headers,
        query=query,
        ssl_context=ssl_context,
    )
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
