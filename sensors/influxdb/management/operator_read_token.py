"""Own least-privilege InfluxDB operator-read authorization and local config policy."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from common.io.private_files import require_owner_only, write_private_text
from sensors.influxdb.management.bucket_authorization import BucketAuthorization


OPERATOR_READ_AUTHORIZATION = BucketAuthorization(
    description="IHV repository operator readback",
    action="read",
)
PRIMARY_QUERY_PATH = "/primary/api/v2/query"


def matching_authorization_ids(
    authorizations: object,
    *,
    bucket_id: str,
) -> list[str]:
    """Return active dedicated authorization IDs after validating their exact scope."""

    matches: list[str] = []
    for authorization in OPERATOR_READ_AUTHORIZATION.active_matches(
        authorizations, bucket_id=bucket_id
    ):
        authorization_id = authorization.get("id")
        if not isinstance(authorization_id, str) or not authorization_id:
            raise ValueError("Existing operator-read authorization has no ID")
        matches.append(authorization_id)
    return matches


def config_with_read_token(config: dict[str, Any], token: str) -> dict[str, Any]:
    """Replace obsolete session credentials with one dedicated read token."""

    if not token or any(character in token for character in "\r\n\0"):
        raise ValueError("InfluxDB read token must be one non-empty line")
    updated = deepcopy(config)
    auth = updated.setdefault("auth", {})
    if not isinstance(auth, dict):
        raise ValueError("InfluxDB auth configuration must be a mapping")
    auth.pop("username", None)
    auth.pop("password", None)
    auth["token_read"] = token
    updated["query_path"] = PRIMARY_QUERY_PATH
    return updated


def write_private_config(path: Path, config: dict[str, Any]) -> None:
    """Atomically write an owner-only InfluxDB credentials document."""

    if path.exists():
        require_owner_only(path, "InfluxDB credentials file")
    write_private_text(path, yaml.safe_dump({"influxdb": config}, sort_keys=False))


__all__ = [
    "OPERATOR_READ_AUTHORIZATION",
    "PRIMARY_QUERY_PATH",
    "config_with_read_token",
    "matching_authorization_ids",
    "write_private_config",
]
