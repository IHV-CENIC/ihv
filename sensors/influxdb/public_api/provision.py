"""Provision the standby-only public read credential through a local port-forward."""

from __future__ import annotations

import base64
import json
import secrets
import subprocess
from urllib.request import Request, urlopen

from sensors.influxdb.bucket_authorization import BucketAuthorization

NAMESPACE = "nrp-thingsboard"
SECRET = "ihv-influx-public-read"
PUBLIC_READ_AUTHORIZATION = BucketAuthorization(
    description="IHV anonymous sanitized API standby read",
    action="read",
)


def provision(host: str = "http://127.0.0.1:18086") -> None:
    """Keep credentials in memory and apply only one exact bucket-read permission."""
    raw = subprocess.check_output(
        [
            "kubectl",
            "-n",
            NAMESPACE,
            "get",
            "secret",
            "nrp-thingsboard-influxdb-influxdb2-auth",
            "-o",
            "json",
        ]
    )
    admin = base64.b64decode(json.loads(raw)["data"]["admin-token"]).decode()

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
    old = subprocess.run(
        [
            "kubectl",
            "-n",
            NAMESPACE,
            "get",
            "secret",
            SECRET,
            "--ignore-not-found",
            "-o",
            "json",
        ],
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    alias = (
        base64.b64decode(json.loads(old)["data"]["SENSOR_ALIAS_KEY"]).decode()
        if old.strip()
        else secrets.token_hex(32)
    )
    manifest = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": SECRET, "namespace": NAMESPACE},
        "type": "Opaque",
        "stringData": {"INFLUX_PUBLIC_TOKEN": auth["token"], "SENSOR_ALIAS_KEY": alias},
    }
    subprocess.run(
        ["kubectl", "apply", "-f", "-"],
        input=json.dumps(manifest),
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print(
        "Standby authorization verified: one read permission for ihv. "
        "Public API Secret applied."
    )


if __name__ == "__main__":
    provision()
