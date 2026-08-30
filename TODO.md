# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See
  [CHIRPSTACK.md (line 482)](/Users/josephording/Downloads/ihv/CHIRPSTACK.md:482).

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
  it from the production inventory.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage. This is the only
  immediate way to survive a failure of the sole gateway without replacing every unsupported
  endpoint.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

- configure chirpstack/mqtt to also output to sage node

## Pending Tasks

- [x] Reuse one ChirpStack device-profile resource owner while retaining profile-management and
      EM300 audit policies.

- [x] Reuse one ChirpStack application-integration list owner while retaining inventory and
      EM300 audit presentation policy.

- [x] Reuse one public ChirpStack tenant-resource read across history, profile, and EM300 audit
      projections.

- [x] Reuse one ChirpStack complete-device read owner while retaining inventory target
      validation and EM300 token-collision policy.

- [x] Reuse one per-application ChirpStack device-list owner while retaining inventory,
      profile-assignment, and EM300 audit policies.

- [x] Reuse one tenant-scoped ChirpStack application-list owner while retaining device,
      integration, and EM300 audit policies.

- [x] Reuse one ChirpStack tenant-fetch lifecycle while retaining history-probe name output and
      profile-sync identity output.

- [x] Reuse one ChirpStack device-queue count owner while retaining recovery and
      profile-management callers.

- [x] Investigate and stop the alert burst received during the last 10 hours.

- [x] Reuse one Dagster freshness CLI classification lifecycle while retaining token- and
      schedule-specific subjects and policy functions.

- [x] Reuse one pgSTAC JSON-cell read lifecycle while retaining public collection/item SQL and
      key-parameter contracts.

- [x] Reuse one Influx history numeric conversion owner while retaining exact-integer and
      finite-float validation plus their caller-facing diagnostics.

- [x] Reuse one GDD chart data-key constructor for template cloning, post-processing, settings
      validation, axis assignment, and chart-type policy while retaining the public temperature
      and materialized-GDD builders.

- [x] Reuse one UgCS route-export command lifecycle for argument/source resolution, export
      execution, JSON reporting, and success status while retaining boundary- and
      summary-specific data policies.

- [x] Right-size ThingsBoard core, rule-engine, and primary InfluxDB reservations from the NRP
      utilization report plus multi-day Prometheus peaks while retaining JVM, query, and HPA
      headroom; leave stateful services with workload-significant peaks unchanged.

- [x] Replace repeated KMZ parser construction with the shared command parser factory while
      retaining command-specific arguments and reporting.

- [x] Centralize path-oriented development-validator command execution while preserving each
      validator's parsing and diagnostic policy.

- [x] Reuse strict timezone-qualified RFC 3339 parsing across packaged runtime evidence readers
      while retaining caller-specific fail-closed and diagnostic policy.

- [x] Centralize aware-datetime RFC 3339 rendering in `scripts.time_helpers` while preserving
      UTC normalization, precision, and standalone ConfigMap packaging boundaries.

- [x] Centralize Unix-millisecond RFC 3339 rendering in `scripts.time_helpers` while preserving
      report-specific timestamp precision and optional-value policy.

- [x] Centralize whole-second UTC timestamp rendering in `scripts.time_helpers` while
      preserving each caller's timestamp fields and override policy.

- [x] Finish compatible JSON-report command-runner adoption in ChirpStack integration sync,
      ATMOS InfluxDB backfill, and the ThingsBoard public-transport audit while retaining their
      mutation, exception, and post-report diagnostic policies.

- [x] Reuse the shared JSON-report command lifecycle across Milesight reliability, status,
      history, local-history verification, and profile synchronization CLIs while retaining
      their dry-run and completeness policies.

- [x] Centralize JSON-report command execution for the ChirpStack runtime audits while
      preserving their command-specific collection, handled errors, output paths, and exit
      status policies.

- [x] Stop retrying CronJobs from producing false terminal-failure Prometheus alerts.

- [x] Mirror the `map-dagster-run-pod-health` image into the IHV project registry, pin it by
      digest, deploy it with `IfNotPresent`, and verify recovery.

- [x] Prevent transient kube-state-metrics gaps from rearming CronJob failure emails and retain
      a durable audit record for every alert delivery.

- [x] Deploy the external Mac Studio monitor's 420-second bridge-freshness threshold after
      `ihv-mac-studio.localdomain` resolves again, then verify LaunchAgent state and one
      healthy observation.

- [x] Replace the legacy VS Code default interpreter with explicit Python Environments projects
      for the repository root and `map`.
