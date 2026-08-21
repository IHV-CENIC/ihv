"""Own least-privilege InfluxDB operator-read authorization and local config policy."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import yaml  # type: ignore[import-untyped]


AUTHORIZATION_DESCRIPTION = "IHV repository operator readback"
PRIMARY_QUERY_PATH = "/public/api/v2/query"


def has_exact_bucket_read_permission(
    authorization: dict[str, Any],
    bucket_id: str,
) -> bool:
    """Return whether an authorization can read only the requested bucket."""

    permissions = authorization.get("permissions")
    if not isinstance(permissions, list) or len(permissions) != 1:
        return False
    permission = permissions[0]
    if not isinstance(permission, dict) or permission.get("action") != "read":
        return False
    resource = permission.get("resource")
    return (
        isinstance(resource, dict)
        and resource.get("type") == "buckets"
        and resource.get("id") == bucket_id
    )


def matching_authorization_ids(
    authorizations: object,
    *,
    bucket_id: str,
) -> list[str]:
    """Return active dedicated authorization IDs after validating their exact scope."""

    if not isinstance(authorizations, list):
        raise ValueError("InfluxDB authorizations response has no authorization list")
    matches: list[str] = []
    for authorization in authorizations:
        if not isinstance(authorization, dict):
            continue
        if authorization.get("description") != AUTHORIZATION_DESCRIPTION:
            continue
        if authorization.get("status") == "inactive":
            continue
        if not has_exact_bucket_read_permission(authorization, bucket_id):
            raise ValueError("Existing operator-read authorization has unexpected permissions")
        authorization_id = authorization.get("id")
        if not isinstance(authorization_id, str) or not authorization_id:
            raise ValueError("Existing operator-read authorization has no ID")
        matches.append(authorization_id)
    return matches


def authorization_payload(*, org_id: str, bucket_id: str) -> dict[str, Any]:
    """Build the exact single-bucket read authorization request."""

    return {
        "description": AUTHORIZATION_DESCRIPTION,
        "orgID": org_id,
        "permissions": [
            {
                "action": "read",
                "resource": {"id": bucket_id, "type": "buckets"},
            }
        ],
    }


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

    if path.exists() and path.stat().st_mode & 0o077:
        raise PermissionError(f"InfluxDB credentials are not owner-only: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temporary_file:
        temporary = Path(temporary_file.name)
        yaml.safe_dump(
            {"influxdb": config},
            temporary_file,
            sort_keys=False,
        )
    try:
        temporary.chmod(0o600)
        temporary.replace(path)
        path.chmod(0o600)
    finally:
        temporary.unlink(missing_ok=True)


__all__ = [
    "AUTHORIZATION_DESCRIPTION",
    "PRIMARY_QUERY_PATH",
    "authorization_payload",
    "config_with_read_token",
    "has_exact_bucket_read_permission",
    "matching_authorization_ids",
    "write_private_config",
]
