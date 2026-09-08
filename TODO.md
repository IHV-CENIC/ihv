# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See the Dragino and SenseCAP guardrails
  in [dashboard/CHIRPSTACK.md](dashboard/CHIRPSTACK.md).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.

- Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting, and
  PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a recent
  locally stored record.

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract from Seeed or replace both
  devices with models offering persistent offline buffering.

- Decide the RAK seismic prototype’s status. If it remains part of the fleet, make it join
  successfully and implement a persistent firmware ring buffer containing original timestamps,
  sequence IDs, payloads, bounded replay, and acknowledgement-based deletion. Otherwise remove
  it from the production inventory. wx
- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

- [ ] Reduce the legacy prose debt that `make prose` now measures. Fifteen of thirty-six
      tracked Markdown files score above 2.5, and eight hold em dashes that this repository
      prohibits. The worst files are `map/SCALEODM.md` at 4.77, `TODO.md` at 4.73,
      `dashboard/CHIRPSTACK.md` at 4.22, and `dashboard/thingsboard/UPGRADE.md` at 4.04.
      `map/SORTING.md` holds 61 em dashes and `mcp/IHV Background Research Overview.md`
      holds 39. The gate compares against a base, so it accepts this debt today and only
      rejects new debt. Score one file with
      `python3 scripts/dev/_vendor/asd_ste100/ste-lint.py <file>`.

- [x] Document the InfluxDB runtime programs.

  Added docstrings to the sixteen functions that had none, across `watchdog.py` (nine),
  `reconcile_standby.py` (three), `snapshot_metadata.py` (two), `bridge.py`, and
  `metadata_payload.py`. Each one states the caller-visible contract, including the exit status
  of every program entry point and the reason `watchdog.flux()` stays separate from the shared
  client.

  No user-facing documentation was inaccurate, so `README.md` files were left alone.
  `restore_drill.sh` already carried its purpose header.

- [ ] Consider a bound InfluxDB server object for the runtime client. `host` and `token` travel
      together at every callsite, so binding them once would remove the threaded `TOKEN`. The
      names `api` and `runtime_support` also do not say InfluxDB, and both kept their earlier
      callers' vocabulary.

  Keep `watchdog.flux()` separate. It posts `application/vnd.flux`, accepts CSV, waits 120
  seconds, and returns decoded text. `api()` sends and decodes JSON with a 60-second wait.
  Merging them needs four more parameters and makes the shared client shallower.

- [x] Consolidate the InfluxDB runtime programs onto one shared support module.

  Added `dashboard/influxdb/runtime/runtime_support.py` with the operator log line, the
  whole-second UTC stamp, and one InfluxDB HTTP API client. Removed three copies of the log
  line and both earlier clients. `bridge.py` used a `logging` logger, not the print line.
  Registered the new file in `image-sources.txt`.

  Dropped the `raw` and `timeout` options. `check_health()` passed `raw=True` and then decoded
  the bytes itself, so it now takes the decoded mapping. No caller ever set `timeout`.

  Fixed an unclosed `HTTPError` response inherited from `reconcile_standby.py`. It leaked a
  file object whose `ResourceWarning` failed an unrelated test under `pytest -W error`.

  The two earlier clients disagreed about `Content-Type`, so no single client can preserve
  both. The shared client sends it only with a request body, which keeps the watchdog behavior
  and changes six standby reconciliation GETs.

  `direnv exec . make all` passed with 3,107 general Python tests and 95 Dagster tests. Local
  PostgreSQL is absent, so 17 recovery tests skipped, as they did before this change.

- [x] Audit the subsystem documentation for accuracy.

- [x] Audit the repository-level documentation for accuracy.

- [/] Extend the S3-backed Kubernetes failure logging described in
  `scripts/FAILURE_LOGGING_IMPLEMENTATION.md`. Add a non-email alert channel, such as Slack or
  a dashboard webhook, beside the existing SMTP alerts. Add a log retention policy that cleans
  up old bundles. Collect failure-rate metrics and give them a viewing surface.

  Implemented the optional HTTPS webhook with separate transition state. Added the S3 lifecycle
  preview and apply command, plus HTML and JSON failure-bundle rate reports. The live read-only
  preview found 322 bundles, including nine in the trailing seven days. No lifecycle policy was
  present. The local HTTPS failure and recovery test passed.

  `direnv exec . make all` passed with 2,922 general Python tests and 95 Dagster tests. The
  report passed browser inspection. Both review axes found no implementation blockers.

  Remaining: select the webhook destination and production retention period. Configure the
  receiver and verify external delivery. Production workloads now use the updated shared
  failure runtime image. Review the live lifecycle preview before applying retention. Then
  verify the stored policy and later expiration. The report is an on-demand snapshot of
  captured failures, not a failed-run percentage. Local evidence is in
  `tmp/task-failure-logging/`.
