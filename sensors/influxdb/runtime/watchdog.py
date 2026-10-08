#!/usr/bin/env python3
"""
InfluxDB watchdog for nrp-thingsboard.

The 2026-07-24 outage ran for six days before anyone noticed. Every piece of
redundancy added since is useless if a failure goes unobserved, so this checks
the things that actually indicate trouble - above all whether new data is still
arriving, which is the signal that was missing last time.

Checks:
  1. primary reachable and its bolt is a valid, non-zeroed boltdb
  2. standby reachable
  3. replication streams draining, queues not near their cap
  4. a recent, verified metadata snapshot exists on both pools
  5. INGEST FRESHNESS - newest point per bucket is not older than a threshold
  6. bridge watermark is advancing (Timescale is still being mirrored)

Failures are reported as Kubernetes Events, a non-zero exit (so the Job shows
as Failed), and optionally a webhook POST.

Uses the runtime image's InfluxDB and PostgreSQL clients for bridge progress checks.
"""

import os
import sys
import json
import gzip
import urllib.request
import urllib.parse
import ssl
from datetime import datetime, timezone, timedelta

from influxdb_client import InfluxDBClient

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from . import bridge, bridge_store
    from .active_field_sources import active_fields
    from .field_freshness import field_query, freshness_problems
    from .metadata_payload import MAX_METADATA_BYTES, fetch_metadata, verify_bolt
    from .runtime_support import api, log, utc_second_stamp
else:
    import bridge
    import bridge_store
    from active_field_sources import active_fields
    from field_freshness import field_query, freshness_problems
    from metadata_payload import MAX_METADATA_BYTES, fetch_metadata, verify_bolt
    from runtime_support import api, log, utc_second_stamp

PRIMARY = os.getenv("PRIMARY_HOST", "http://nrp-thingsboard-influxdb-influxdb2:80")
STANDBY = os.getenv("STANDBY_HOST", "http://influxdb-standby:80")
TOKEN = os.getenv("INFLUX_TOKEN", "")
MODE = os.getenv("WATCHDOG_MODE", "all")
ORG = os.getenv("INFLUX_ORG", "Iron Horse Vineyards")
SNAP_DIRS = [
    d for d in os.getenv("SNAP_DIRS", "/snap-cephfs/meta,/snap-central/meta").split(",") if d
]

INGEST_MAX_AGE_MIN = int(os.getenv("INGEST_MAX_AGE_MINUTES", "60"))
SNAP_MAX_AGE_MIN = int(os.getenv("SNAP_MAX_AGE_MINUTES", "45"))
QUEUE_WARN_FRAC = float(os.getenv("QUEUE_WARN_FRAC", "0.5"))
WEBHOOK = os.getenv("ALERT_WEBHOOK_URL", "").strip()

NAMESPACE = os.getenv("POD_NAMESPACE", "nrp-thingsboard")
BRIDGE_MAX_AGE_MIN = int(os.getenv("BRIDGE_MAX_AGE_MINUTES", "30"))

problems: list[str] = []
notes: list[str] = []


def fail(m):
    """Record one problem and print it, so the run ends non-zero and reports why.

    Args:
        m: Operator text describing what failed.
    """

    problems.append(m)
    log(f"PROBLEM: {m}")


def ok(m):
    """Record one passing check for the closing summary.

    Args:
        m: Operator text describing what passed.
    """

    notes.append(m)
    log(f"ok: {m}")


def flux(host, query):
    """Run one Flux query and return the raw CSV response.

    This stays separate from ``runtime_support.api``. Flux posts
    ``application/vnd.flux``, accepts CSV, and waits longer than a metadata call.

    Args:
        host: Scheme and authority of the InfluxDB server.
        query: Flux program to run against ``ORG``.

    Returns:
        The decoded CSV response body.

    Raises:
        urllib.error.URLError: If the server is unreachable or rejects the query.
    """

    req = urllib.request.Request(
        f"{host}/api/v2/query?org={urllib.parse.quote(ORG)}",
        method="POST",
        headers={
            "Authorization": f"Token {TOKEN}",
            "Content-Type": "application/vnd.flux",
            "Accept": "application/csv",
        },
        data=query.encode(),
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode()


# ---------------------------------------------------------------- checks


def check_health():
    """Require a passing health report from both the primary and the standby.

    The endpoint needs no token. A failure records the server that did not answer.
    """

    for name, host in (("primary", PRIMARY), ("standby", STANDBY)):
        try:
            h = api(host, "/health", token=None)
            if h.get("status") == "pass":
                ok(f"{name} healthy")
            else:
                fail(f"{name} health status={h.get('status')}")
        except Exception as e:
            fail(f"{name} unreachable: {e}")


def check_bolt():
    """Require the primary's live metadata payload to pass the Bolt checks.

    The 2026-07-24 outage presented as a zeroed Bolt file, so this reads the real
    payload rather than trusting that the server answers at all.
    """

    try:
        bolt = fetch_metadata(PRIMARY, TOKEN)["kv"]
        verify_bolt(bolt)
        ok(f"primary bolt payload checks passed ({len(bolt)} bytes)")
    except Exception as e:
        fail(f"could not read primary metadata: {e}")


def check_replication():
    """Require replication streams that exist, answer well, and are not near their cap.

    A full queue drops writes silently, so a queue past ``QUEUE_WARN_FRAC`` fails
    the run while it is still recoverable.
    """

    try:
        orgs = api(PRIMARY, "/api/v2/orgs", TOKEN)["orgs"]
        oid = next(o["id"] for o in orgs if o["name"] == ORG)
        reps = api(PRIMARY, f"/api/v2/replications?orgID={oid}", TOKEN).get("replications", [])
        if not reps:
            fail("no replication streams configured")
            return
        for r in reps:
            name = r["name"]
            code = r.get("latestResponseCode")
            remaining = r.get("remainingBytesToBeSynced", 0)
            qsize = r.get("currentQueueSizeBytes", 0)
            qmax = r.get("maxQueueSizeBytes", 1)
            if code is not None and code not in (0, 200, 204):
                fail(
                    f"replication {name}: last response {code} - "
                    f"{r.get('latestErrorMessage', '')[:120]}"
                )
            elif qsize > qmax * QUEUE_WARN_FRAC:
                # a full queue silently drops writes, so warn well before the cap
                fail(
                    f"replication {name}: queue {qsize}/{qmax} "
                    f"bytes past {QUEUE_WARN_FRAC:.0%}"
                )
            else:
                ok(f"replication {name}: {remaining} bytes behind, queue {qsize}/{qmax}")
    except Exception as e:
        fail(f"replication check failed: {e}")


def check_snapshots():
    """Require a recent, verified metadata snapshot in every configured pool.

    Each newest snapshot must carry its ``OK`` marker, sit within
    ``SNAP_MAX_AGE_MIN``, and hold Bolt bytes that still pass verification. The
    stored bytes are decompressed and checked, because an existing file proves
    nothing about its contents.
    """

    now = datetime.now(timezone.utc)
    for d in SNAP_DIRS:
        try:
            snaps = sorted(x for x in os.listdir(d) if x.endswith("Z"))
            if not snaps:
                fail(f"{d}: no metadata snapshots at all")
                continue
            newest = snaps[-1]
            if not os.path.exists(os.path.join(d, newest, "OK")):
                fail(f"{d}: newest snapshot {newest} has no OK marker")
                continue
            age = now - datetime.strptime(newest, "%Y-%m-%dT%H%M%SZ").replace(
                tzinfo=timezone.utc
            )
            if age > timedelta(minutes=SNAP_MAX_AGE_MIN):
                fail(f"{d}: newest snapshot is {int(age.total_seconds() / 60)} min old")
                continue
            # actually open it, do not just trust that a file exists
            with gzip.open(os.path.join(d, newest, "kv.gz"), "rb") as fh:
                blob = fh.read(MAX_METADATA_BYTES + 1)
            verify_bolt(blob)
            ok(f"{d}: {len(snaps)} snapshots, newest {newest} verified")
        except Exception as e:
            fail(f"{d}: snapshot check failed: {e}")


def check_ingest():
    """The check that was missing in July: is data still arriving at all?"""
    try:
        orgs = api(PRIMARY, "/api/v2/orgs", TOKEN)["orgs"]
        oid = next(o["id"] for o in orgs if o["name"] == ORG)
        available_buckets = {
            b["name"]
            for b in api(PRIMARY, f"/api/v2/buckets?orgID={oid}&limit=100", TOKEN)["buckets"]
            if not b["name"].startswith("_")
        }
        configured_buckets = [
            name.strip() for name in os.getenv("INGEST_BUCKETS", "").split(",") if name.strip()
        ]
        buckets = configured_buckets or sorted(available_buckets)
        missing_buckets = sorted(set(buckets) - available_buckets)
        if missing_buckets:
            fail("configured ingest buckets missing: " + ", ".join(missing_buckets))
            buckets = [name for name in buckets if name in available_buckets]
        now = datetime.now(timezone.utc)
        for b in buckets:
            if b == "ihv":
                sources = active_fields()
                response = flux(PRIMARY, field_query(b, sources))
                failures = freshness_problems(
                    response,
                    sources,
                    now=datetime.now(timezone.utc),
                    max_age_minutes=INGEST_MAX_AGE_MIN,
                )
                for problem in failures:
                    fail(problem)
                if not failures:
                    ok(f"ingest {b}: all {len(sources)} active fields are current")
                continue
            # Try 24h window first (safe from type-conflict shards in older range)
            for window_h in (24, 168):
                try:
                    csv = flux(
                        PRIMARY,
                        f'''
from(bucket: "{b}")
  |> range(start: -{window_h}h)
  |> filter(fn: (r) => r["_measurement"] != "")
  |> keep(columns: ["_time"])
  |> max(column: "_time")
''',
                    )
                    break  # query succeeded, use these results
                except Exception as e:
                    if window_h == 168:
                        # Both windows failed - log and skip this bucket
                        fail(f"ingest {b}: query failed ({e})")
                        csv = None
                        break
                    csv = None  # try wider window
            if csv is None:
                continue
            stamps = []
            for line in csv.splitlines():
                parts = line.split(",")
                for p in parts:
                    p = p.strip()
                    if p.startswith("20") and "T" in p and p.endswith("Z"):
                        try:
                            stamps.append(datetime.fromisoformat(p.replace("Z", "+00:00")))
                        except ValueError:
                            pass
            if not stamps:
                fail(f"ingest {b}: no data in the last {window_h}h")
                continue
            age_min = (now - max(stamps)).total_seconds() / 60
            if age_min > INGEST_MAX_AGE_MIN:
                fail(
                    f"INGEST STALLED {b}: newest point is {int(age_min)} min old "
                    f"(threshold {INGEST_MAX_AGE_MIN})"
                )
            else:
                ok(f"ingest {b}: newest point {int(age_min)} min old")
    except Exception as e:
        fail(f"ingest check failed: {e}")


def check_bridge():
    """Require persisted progress for every target currently discovered on primary."""
    try:
        with InfluxDBClient(url=PRIMARY, token=TOKEN, org=ORG, timeout=120_000) as client:
            targets = bridge.discover_targets(client)
        if not targets:
            fail("bridge: no targets discovered on primary")
            return
        states = bridge_store.progress_states()
        now = datetime.now(timezone.utc)
        maximum_age = timedelta(minutes=BRIDGE_MAX_AGE_MIN)
        for target in targets:
            state = states.get(tuple(target))
            if state is None:
                fail(f"bridge {target.label}: missing watermark")
                continue
            watermark, updated_at, advanced_at = state
            if any(stamp is None or stamp > now + timedelta(minutes=5) for stamp in state):
                fail(f"bridge {target.label}: invalid progress timestamps")
            elif now - updated_at > maximum_age or now - advanced_at > maximum_age:
                fail(f"bridge {target.label}: watermark has stopped advancing")
            elif now - watermark > maximum_age:
                ok(f"bridge {target.label}: catching up with recent persisted progress")
            else:
                ok(f"bridge {target.label}: watermark current")
    except Exception as error:
        fail(f"bridge progress check failed: {error}")


# ---------------------------------------------------------------- reporting


def emit_event(reason, message, etype):
    """Best effort Kubernetes Event so failures surface in kubectl/dashboards."""
    try:
        sa = "/var/run/secrets/kubernetes.io/serviceaccount"
        with open(f"{sa}/token") as fh:
            tok = fh.read()
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        now = utc_second_stamp(datetime.now(timezone.utc))
        body = {
            "metadata": {"generateName": "influx-watchdog-"},
            "involvedObject": {
                "kind": "Service",
                "namespace": NAMESPACE,
                "name": "nrp-thingsboard-influxdb-influxdb2",
            },
            "reason": reason,
            "message": message[:900],
            "type": etype,
            "source": {"component": "influx-watchdog"},
            "firstTimestamp": now,
            "lastTimestamp": now,
            "count": 1,
        }
        req = urllib.request.Request(
            f"https://{host}:{port}/api/v1/namespaces/{NAMESPACE}/events",
            method="POST",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
        )
        ctx = ssl.create_default_context(cafile=f"{sa}/ca.crt")
        # The cluster CA omits AKI. Keep CA and hostname checks on Python 3.14.
        ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
        urllib.request.urlopen(req, timeout=20, context=ctx).read()
        log(f"k8s event emitted: {reason}")
    except Exception as e:
        log(f"(could not emit k8s event: {e})")


def post_webhook(text):
    """Send one alert to the optional webhook, and never fail the run for it.

    Args:
        text: Alert body to deliver.
    """

    if not WEBHOOK:
        return
    try:
        req = urllib.request.Request(
            WEBHOOK,
            method="POST",
            data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=20).read()
        log("webhook notified")
    except Exception as e:
        log(f"(webhook failed: {e})")


def main():
    """Run the selected checks and exit non-zero on any problem.

    WATCHDOG_MODE selects service, snapshots, or all (the compatibility default).
    Snapshot-only runs need no database token. Invalid configuration fails before
    any remote request or filesystem check.

    A failing run emits a Kubernetes Event and an optional webhook alert, so the
    Job shows as Failed and the problem surfaces outside the pod log.

    Returns:
        Nothing. The process exits with status 1 when any check failed.
    """

    if MODE not in {"all", "service", "snapshots"}:
        fail(f"unsupported WATCHDOG_MODE: {MODE}")
    elif MODE in {"all", "service"} and not TOKEN:
        fail("INFLUX_TOKEN is required for service checks")
    elif MODE in {"all", "snapshots"} and not SNAP_DIRS:
        fail("SNAP_DIRS must select at least one snapshot directory")
    else:
        if MODE in {"all", "service"}:
            check_health()
            check_bolt()
            check_replication()
            check_ingest()
            check_bridge()
        if MODE in {"all", "snapshots"}:
            check_snapshots()

    log(f"--- {len(notes)} ok, {len(problems)} problem(s) ---")
    if problems:
        summary = "InfluxDB watchdog FAILED:\n" + "\n".join(f"- {p}" for p in problems)
        emit_event("InfluxWatchdogFailed", summary, "Warning")
        post_webhook(summary)
        sys.exit(1)
    emit_event("InfluxWatchdogPassed", f"all {len(notes)} checks passed", "Normal")


if __name__ == "__main__":
    main()
