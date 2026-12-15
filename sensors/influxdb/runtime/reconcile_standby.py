#!/usr/bin/env python3
"""
Keep the standby InfluxDB a usable failover target.

Replication streams only carry *writes*. Anything that lives in the metadata
store - a new bucket, a new user, a new token - never reaches the standby on
its own. So a bucket created on the primary after the standby was seeded has no
replication stream at all and is silently unprotected, which is the failure
mode this whole exercise exists to prevent.

This reconciles the parts that can be reconciled safely:
  * a bucket on the primary but not the standby is created there
  * a bucket with no replication stream gets one
and reports the parts that cannot be copied automatically (users, tokens),
because their secrets are only recoverable from a metadata snapshot.

Standard library only.
"""

import os
import sys

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.runtime.runtime_support import api, log
else:
    from runtime_support import api, log

PRIMARY = os.getenv("PRIMARY_HOST", "http://nrp-thingsboard-influxdb-influxdb2:80")
STANDBY = os.getenv("STANDBY_HOST", "http://influxdb-standby:80")
TOKEN = os.environ["INFLUX_TOKEN"]
ORG_NAME = os.getenv("INFLUX_ORG", "Iron Horse Vineyards")
REMOTE_NAME = os.getenv("REMOTE_NAME", "standby-southeast")
DRY_RUN = os.getenv("DRY_RUN", "false").lower() == "true"

drift = 0


def org_id(host):
    """Return the identifier of ``ORG_NAME`` on one server.

    Args:
        host: Scheme and authority of the InfluxDB server.

    Returns:
        The organization identifier.

    Raises:
        RuntimeError: If that server has no organization with this name.
    """

    for o in api(host, "/api/v2/orgs", TOKEN)["orgs"]:
        if o["name"] == ORG_NAME:
            return o["id"]
    raise RuntimeError(f"org {ORG_NAME!r} not found on {host}")


def buckets(host, oid):
    """Return the user buckets of one organization, keyed by name.

    Names that start with an underscore are internal to InfluxDB and are left out,
    because they are never replicated.

    Args:
        host: Scheme and authority of the InfluxDB server.
        oid: Organization identifier to list.

    Returns:
        Each bucket payload, keyed by bucket name.
    """

    out = {}
    for b in api(host, f"/api/v2/buckets?orgID={oid}&limit=100", TOKEN)["buckets"]:
        if not b["name"].startswith("_"):
            out[b["name"]] = b
    return out


def main():
    """Reconcile the standby with the primary and report the drift that remains.

    Creates a missing bucket on the standby, then a missing replication stream for
    it. Users and tokens are only reported, because their secrets cannot be read
    back and are recoverable only from a metadata snapshot. ``DRY_RUN`` reports
    every difference without writing.

    Returns:
        Nothing. The process exits with status 1 when the remote is not configured.
    """

    global drift
    p_oid, s_oid = org_id(PRIMARY), org_id(STANDBY)
    p_buckets, s_buckets = buckets(PRIMARY, p_oid), buckets(STANDBY, s_oid)
    log(f"primary buckets: {sorted(p_buckets)}")
    log(f"standby buckets: {sorted(s_buckets)}")

    # 1. mirror missing buckets onto the standby
    for name, b in p_buckets.items():
        if name in s_buckets:
            continue
        drift += 1
        log(f"DRIFT: bucket {name!r} missing on standby")
        if DRY_RUN:
            continue
        created = api(
            STANDBY,
            "/api/v2/buckets",
            TOKEN,
            method="POST",
            body={
                "orgID": s_oid,
                "name": name,
                "retentionRules": b.get("retentionRules", []),
            },
        )
        s_buckets[name] = created
        log(f"  created {name!r} on standby as {created['id']}")

    # 2. every primary bucket needs a replication stream to the standby
    remotes = api(PRIMARY, f"/api/v2/remotes?orgID={p_oid}", TOKEN).get("remotes", [])
    remote = next((r for r in remotes if r["name"] == REMOTE_NAME), None)
    if not remote:
        log(f"FATAL: remote {REMOTE_NAME!r} not configured on primary")
        sys.exit(1)

    reps = api(PRIMARY, f"/api/v2/replications?orgID={p_oid}", TOKEN).get("replications", [])
    replicated = {r["localBucketID"] for r in reps}
    for name, b in p_buckets.items():
        if b["id"] in replicated:
            continue
        drift += 1
        log(f"DRIFT: bucket {name!r} has no replication stream")
        if DRY_RUN or name not in s_buckets:
            continue
        api(
            PRIMARY,
            "/api/v2/replications",
            TOKEN,
            method="POST",
            body={
                "name": f"{name}-repl",
                "orgID": p_oid,
                "remoteID": remote["id"],
                "localBucketID": b["id"],
                "remoteBucketID": s_buckets[name]["id"],
            },
        )
        log(f"  replication stream created for {name!r}")

    # 3. users and tokens cannot be copied - their secrets are not readable
    p_users = {u["name"] for u in api(PRIMARY, "/api/v2/users", TOKEN)["users"]}
    s_users = {u["name"] for u in api(STANDBY, "/api/v2/users", TOKEN)["users"]}
    missing = p_users - s_users
    if missing:
        drift += len(missing)
        log(f"DRIFT: users on primary but not standby: {sorted(missing)}")
        log(
            "  (not auto-created: password hashes are only recoverable from a "
            "metadata snapshot; failover should restore one)"
        )

    n_reps = len(
        api(PRIMARY, f"/api/v2/replications?orgID={p_oid}", TOKEN).get("replications", [])
    )
    log(
        f"summary: {len(p_buckets)} bucket(s), {n_reps} replication stream(s), "
        f"drift items: {drift}"
    )


if __name__ == "__main__":
    main()
