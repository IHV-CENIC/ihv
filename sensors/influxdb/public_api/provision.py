"""Provision the standby-only public read credential through a local port-forward."""

from __future__ import annotations

import json
import secrets
from urllib.request import Request, urlopen

from common.io import kubectl
from sensors.influxdb.management.bucket_authorization import BucketAuthorization

NAMESPACE = "nrp-thingsboard"
SECRET = "ihv-influx-public-read"
PUBLIC_READ_AUTHORIZATION = BucketAuthorization(
    description="IHV anonymous sanitized API standby read",
    action="read",
)


def _existing_alias_key() -> str | None:
    """Return the sensor alias key of the current public API Secret, if that Secret exists.

    Keeping the key keeps every public sensor alias stable across a token rotation.

    Returns:
        The decoded ``SENSOR_ALIAS_KEY``, or ``None`` when the Secret does not exist.

    Raises:
        ValueError: If the Secret exists without ``SENSOR_ALIAS_KEY``, or the value is not
            base64-encoded UTF-8 text.
        common.io.kubectl.KubectlError: If kubectl cannot read the Secret.
    """

    secret = kubectl.run_json(
        "get", "secret", SECRET, "--ignore-not-found", "-o", "json", namespace=NAMESPACE
    )
    if secret is None:
        return None
    return kubectl.decode_secret_values(
        secret, ("SENSOR_ALIAS_KEY",), reference=f"{NAMESPACE}/{SECRET}"
    )["SENSOR_ALIAS_KEY"]


def provision(host: str = "http://127.0.0.1:18086") -> None:
    """Keep credentials in memory and apply only one exact bucket-read permission."""
    admin = kubectl.secret_values(
        "nrp-thingsboard-influxdb-influxdb2-auth", ("admin-token",), namespace=NAMESPACE
    )["admin-token"]

    def api(path: str, body: object = None) -> dict:
        """Call the forwarded standby admin API without logging credentials."""
        request = Request(
            host + "/api/v2/" + path,
            data=json.dumps(body).encode() if body else None,
            headers={"Authorization": f"Token {admin}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    orgs = api("orgs")["orgs"]
    org = next(org for org in orgs if org["name"] == "Iron Horse Vineyards")
    bucket = next(
        bucket
        for bucket in api("buckets")["buckets"]
        if bucket["name"] == "ihv" and bucket["orgID"] == org["id"]
    )
    matches = list(
        PUBLIC_READ_AUTHORIZATION.active_matches(
            api("authorizations")["authorizations"], bucket_id=bucket["id"]
        )
    )
    if len(matches) > 1:
        raise ValueError("Multiple public read authorizations require operator review")
    if matches:
        auth = matches[0]
    else:
        auth = api(
            "authorizations",
            PUBLIC_READ_AUTHORIZATION.request_payload(
                org_id=org["id"], bucket_id=bucket["id"]
            ),
        )
        PUBLIC_READ_AUTHORIZATION.require_created_scope(auth, bucket_id=bucket["id"])
    alias = _existing_alias_key()
    if alias is None:
        alias = secrets.token_hex(32)
    manifest = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": SECRET, "namespace": NAMESPACE},
        "type": "Opaque",
        "stringData": {"INFLUX_PUBLIC_TOKEN": auth["token"], "SENSOR_ALIAS_KEY": alias},
    }
    kubectl.apply_manifest(json.dumps(manifest))
    print(
        "Standby authorization verified: one read permission for ihv. "
        "Public API Secret applied."
    )


if __name__ == "__main__":
    provision()
