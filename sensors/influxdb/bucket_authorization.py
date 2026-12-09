"""Own the dedicated single-bucket InfluxDB authorizations that IHV tools create and reuse.

A dedicated authorization has one description and one permission on one bucket. This module
owns how the tools build its request, find its active copies, and check its scope. Each caller
keeps its own reuse policy. The PurpleAir provisioner recovers the first active token. The
operator-read rotation replaces every active copy. The public API provisioner accepts at most
one active copy.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class BucketAuthorization:
    """Describe one dedicated InfluxDB authorization for a single bucket permission.

    Attributes:
        description: InfluxDB description that identifies the dedicated authorization.
        action: Permission action that the authorization grants, ``"read"`` or ``"write"``.
        exact: Require the bucket permission to be the authorization's only permission.
    """

    description: str
    action: Literal["read", "write"]
    exact: bool = True

    def request_payload(self, *, org_id: str, bucket_id: str) -> dict[str, Any]:
        """Build the creation request that grants only this bucket permission.

        Args:
            org_id: InfluxDB organization that owns the bucket.
            bucket_id: Bucket that the new authorization can use.

        Returns:
            JSON body for ``POST /api/v2/authorizations``.
        """

        return {
            "description": self.description,
            "orgID": org_id,
            "permissions": [
                {
                    "action": self.action,
                    "resource": {"id": bucket_id, "type": "buckets"},
                }
            ],
        }

    def grants(self, authorization: Mapping[str, Any], *, bucket_id: str) -> bool:
        """Return whether one authorization grants this bucket permission.

        Args:
            authorization: Decoded InfluxDB authorization payload.
            bucket_id: Bucket that the authorization must grant.

        Returns:
            ``True`` when the permission is present and, when ``exact`` is true, is the
            authorization's only permission.
        """

        permissions = authorization.get("permissions")
        if not isinstance(permissions, list) or (self.exact and len(permissions) != 1):
            return False
        return any(
            isinstance(permission, dict)
            and permission.get("action") == self.action
            and isinstance(permission.get("resource"), dict)
            and permission["resource"].get("type") == "buckets"
            and permission["resource"].get("id") == bucket_id
            for permission in permissions
        )

    def active_matches(
        self,
        authorizations: object,
        *,
        bucket_id: str,
    ) -> Iterator[dict[str, Any]]:
        """Yield each active authorization with this description after its scope check.

        Args:
            authorizations: ``authorizations`` list from an InfluxDB discovery response.
            bucket_id: Bucket that each match must grant.

        Yields:
            Active authorizations that have this description and the required permission.

        Raises:
            ValueError: If the response has no list, or a match has a different scope.
        """

        if not isinstance(authorizations, list):
            raise ValueError("InfluxDB authorizations response has no authorization list")
        for authorization in authorizations:
            if (
                not isinstance(authorization, dict)
                or authorization.get("description") != self.description
                or authorization.get("status") == "inactive"
            ):
                continue
            self._require_scope(authorization, bucket_id=bucket_id, origin="Existing")
            yield authorization

    def require_created_scope(self, created: Mapping[str, Any], *, bucket_id: str) -> None:
        """Reject a created authorization that InfluxDB returned with a different scope.

        Args:
            created: Authorization returned by ``POST /api/v2/authorizations``.
            bucket_id: Bucket that the authorization must grant.

        Raises:
            ValueError: If the authorization does not grant only the requested scope.
        """

        self._require_scope(created, bucket_id=bucket_id, origin="Created")

    def _require_scope(
        self,
        authorization: Mapping[str, Any],
        *,
        bucket_id: str,
        origin: Literal["Existing", "Created"],
    ) -> None:
        """Raise when one authorization does not grant this bucket permission.

        Args:
            authorization: Decoded InfluxDB authorization payload.
            bucket_id: Bucket that the authorization must grant.
            origin: ``"Existing"`` or ``"Created"``, for the error message.

        Raises:
            ValueError: If the authorization does not grant the requested scope.
        """

        if not self.grants(authorization, bucket_id=bucket_id):
            raise ValueError(
                f"{origin} InfluxDB authorization {self.description!r} "
                "has unexpected permissions"
            )


__all__ = ["BucketAuthorization"]
