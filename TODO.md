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

- [x] Configure ChirpStack/MQTT to also output to Sage node H02A.
  - The canonical app is in `ihv-cenic1/sage-lorawan`; Sage ECR version `0.2.0` passed H02A
    dry-run job `5786`, which was suspended after verification.
  - Production job `5787` publishes live `0.2.0` measurements with units and canonical device
    label, block, slope, and coordinate metadata. Catalog-only version `0.2.1` refreshes the
    Sage Science Overview without changing the deployed runtime.
  - Tracker remains deliberately undeployed because the working measurement path does not
    require Sage LoRaWAN inventory registration.

## Pending Tasks

- [x] sensor stack issues: FPort 6 corruption appears in PostgreSQL, InfluxDB, ThingsBoard, and
      Sage. This should be fixed in the ChirpStack decoder so every downstream sink benefits.
      BatV = 7.2 appears 21 times in the main PostgreSQL/InfluxDB data and ThingsBoard. Sage
      merely republishes it. temp_DS18B20 = 327.6 is also upstream: PostgreSQL contains 2,505
      occurrences since September 1. ThingsBoard removes it through its
      [pre-save sanitizer](/Users/josephording/Downloads/ihv/dashboard/thingsboard/sensor_telemetry_sanitizer.js),
      and Sage 0.2.3 now does likewise. The remaining documented sentinels are filtered by
      ThingsBoard but would remain in the raw PostgreSQL/InfluxDB copies. Sage still needs
      equivalent safeguards.
  - [x] Apply and reread the guarded four-profile decoder transaction for all 14 assigned
        Dragino devices with empty queues and complete rollback snapshots.
  - [x] Deploy the shared external-sink sanitizer to the archive replay owner while preserving
        exact raw receipts; verify healthy containers, advancing counters, and zero failures.
  - [x] Observe 86 post-codec events with zero FPort 6, `BatV == 7.2`, or
        `temp_DS18B20 == 327.6` values and 23 explicit unavailable-probe flags.
  - [x] Publish and deploy Sage `0.2.5`, then prove the matching sentinel policy on H02A.
        Jenkins build `8` published the AMD64/ARM64 image; canary `5791` ran for 10 minutes 50
        seconds with 53 decoded uplinks and zero invalid sentinel measurements, runtime
        failures, or restarts. Production `5792` returned 110 initial records from 17 uplinks
        across 13 devices with complete identity metadata, four explicit false availability
        records, and no filtered sentinel values.

- [x] SAGE_NODE_AUTH_KEY added to .env; wire the Sage app to use the 'tracker' integration for
      the lora device data
  - H02A mounts the node-auth key from `django-token` and the dedicated read-only ChirpStack
    key from `ihv-cenic-chirpstack-api`; the long-running `0.2.5` Tracker reconciled and
    live-refreshed all 27 enabled devices with zero restarts.
  - A fresh exact comparison found 27 ChirpStack DevEUIs and 27 H02A Sage connections with no
    missing or extra devices, timestamp differences, or sensitive key/session/address fields.

- [x] Investigate and repair the failing `ihv-reference-ingest-nightly` CronJob and clear
      `IHVCronJobRunFailed`.
  - Excluded the node whose active GPU failures rejected both scheduled pod attempts, replaced
    malformed PDF Unicode surrogates before tokenization, and deployed the repaired immutable
    MCP image through the repository's Kaniko/archive/Skopeo build path.
  - Replacement Job `ihv-reference-ingest-repair-20260903174900` completed with
    `processed=6, skipped=532, failed=0`; persisted failures are empty, the collection is green
    with 14,704 points, and repeated direct alert queries return no firing or pending series.

- [x] Investigate and repair newly firing Prometheus alerts, newest first.
  - Traced the 03:39 UTC bridge/dead-man/CVAT failures to three pods stranded on
    `hcc-chase-shor-c4705.unl.edu`, and the earlier dead-man/CVAT stall to
    `gpn-fiona-mizzou-7.rnet.missouri.edu`.
  - Excluded both directly observed nodes from lightweight health Jobs and CVAT, deployed the
    manifests, and observed no failed replacement Jobs across the post-repair soak.
  - Made the independent email-bridge freshness query retain five minutes of last-success
    samples so the two one-minute kube-state-metrics gaps behind the 03:10 UTC false failure
    cannot rearm another notification.
  - Deployed the Mac monitor update and verified healthy public endpoints, rule evaluation,
    bridge freshness, zero firing IHV alerts, and no post-repair alert deliveries.

- [x] Investigate and repair Prometheus alerts from the last 24 hours, newest first.
  - Limited the 100-millicore Influx read proxy to one Nginx worker, rolled out both replicas,
    and reduced live memory from about 94% to less than 4% of the 64-MiB limit.
  - Released the exact orphaned Dagster report lease after proving its 12-hour Job was
    terminal, resumed the Mac nightly upload, and bounded future report leases to 13 hours.
  - Terminalized the network-partition run that had no Job or pod, then verified the next
    direct-ODM schedule created and completed a replacement run with the new lease policy.
  - Traced older sync, watchdog, scrape, and workload alerts to one recovered NRP network/Kafka
    incident; current Prometheus state, Kafka, InfluxDB, PurpleAir, and Weather.gov are
    healthy.

- [x] Share sequenced text-command response playback across sorter and map embedded-GPS tests,
      preserving exact commands and subprocess options, compact/CSV first responses, expanded
      telemetry fallbacks, return codes, warnings, track preference, and parsed GPS/altitude.

- [x] Share processed-path call recording across typed indexer entrypoint and runtime tests,
      preserving run contexts, paths, source identities, mtimes, processed results, callback
      identity, request wiring, loop output, and per-layer orchestration assertions.

- [x] Share deterministic ChirpStack event playback and queue-count behavior across EM500
      status and retained-history tests, preserving timeout checks, event order and payloads,
      enqueue capture, bounded-stream cancellation, decoded state, queue identity, and
      verification.

- [x] Share the in-memory Kubernetes alert-state store and recording environment factory across
      transition and annotation-owner tests, preserving JSON-copy isolation, ordered
      identities, deduplication, recovery, owner overrides, and logical-alert separation.

- [x] Share SRT GPS-footprint sidecar loading across sorted and unsorted metadata-report tests,
      preserving exact object-key validation, point order, timestamps, footprint coordinates,
      spatial assignments, split findings, and sorting candidates.

- [x] Share dashboard-payload preparation recording across ThingsBoard reconciliation tests,
      preserving prepared payload identity, existing-dashboard inputs, layout flags, save
      order, saved IDs, and per-test orchestration assertions.

- [x] Share queued typed-session request recording across ThingsBoard transport tests,
      preserving exact sessions, keyword arguments, response order, object/list validation,
      endpoint diagnostics, dashboard pages, and per-test call assertions.

- [x] Share psycopg connection/module recording across Field Capture and map Postgres runtime
      tests, preserving connection sequencing, exact keyword capture, UUID registration, and
      service-specific repository assertions while removing repeated fake-module setup.

- [x] Share the rclone-style filesystem move runner across sorted-prefix and processed-unsorted
      pre-upload reconciliation tests, preserving command capture, source/destination argument
      positions, opt-in destination-parent creation, file moves, and workflow assertions.

- [x] Share the successful external-extractor runner across sorted and unsorted media-report
      tests, preserving per-tool JSON, source-path echoing, completed-process fields, Rasterio
      injection, recorded outputs, and summary assertions while removing both identical fakes.

- [x] Normalize the InfluxDB resource-tuning test's manifest path with the current Ruff
      formatter so a clean `make lint` run no longer fails or mutates an unrelated file.

- [x] Share empty S3-listing command recording across AWS CLI resolution tests, preserving
      configured/PATH executable selection, global-option ordering, empty pagination, and exact
      command assertions while removing three identical local fakes.

- [x] Share UgCS route-boundary KML child-text mutation with the canonical ElementTree mutation
      owner, preserving element order, namespaces, text, KML output, manifests, and command
      behavior while removing the local helper.

- [x] Bind the INI and Nginx validation commands directly to the shared path-validation owner,
      preserving positional `argv`, ordered paths, concrete validators, descriptions, exception
      propagation, and exit statuses while removing the final `main` forwarders.

- [x] Bind the InfluxDB-token and Postgres-HTTP integration synchronizers directly to their
      shared command owner, preserving fresh parsers, positional `argv`, protocol policies,
      credentials, dry-run/apply behavior, error labels, JSON reports, and exit statuses.

- [x] Bind the boundary and summary UgCS route exporters directly to their shared CLI owner,
      preserving fresh command-specific parsers, positional `argv`, source resolution,
      operations, JSON reports, failures, and exit statuses while removing both wrappers.

- [x] Bind the five ElementTree KMZ commands directly to their shared CLI owner, preserving
      positional `argv`, defaults, command-specific arguments, mutation functions, error
      routing, operator messages, and exit statuses while removing the repeated wrappers.

- [x] Bind the GDD and Weather Station generator commands directly to the shared generated-
      dashboard CLI owner, preserving builder identity, module descriptions, arguments, JSON
      validation and output, exception behavior, and process status while removing both
      behavior-free wrappers.

- [x] Bind the EM300-DI and EM500-PP profile commands directly to the shared synchronization
      CLI owner, preserving each device contract, decoder validator, arguments, operational
      error handling, reports, and exit status while removing the remaining command wrappers.

- [x] Bind the local frame-extraction and scene-config submission commands directly to the
      shared Splat CLI owner, preserving positional `argv`, parser construction, handler
      results, and package/script execution while removing the final exact duplicate `main`
      wrappers.

- [x] Bind the GDD year-selector and multi-year widget provisioner commands directly to the
      shared CLI owner, preserving definitions, descriptions, arguments, JSON output, and exit
      status while removing the duplicate `main` wrappers.

- [x] Share MCP indexer `main` dispatch across the code, image, paper, and video entrypoints,
      preserving their parser construction, typed request mapping, summary format, and
      zero-exit contracts while removing repeated wrappers.

- [x] Refresh the superseded Sage forwarder staging-copy base image to the repository's
      reviewed, digest-pinned Python 3.14.7 Alpine image; validate the dependency installation
      without publishing or changing the canonical external Sage deployment.

- [x] Share successful generated-dashboard command exit handling across the four
      integer-returning dashboard entrypoints, preserving their exact argument, builder,
      output, exception, and zero-status contracts while removing repeated `main` wrappers.

- [x] Investigate the Prometheus alerts since 0000 today and fix the underlying live failures.

- [ ] Establish a clean repository Mypy baseline: add or route optional pandas, InfluxDB
      client, and Matplotlib typing support for the dashboard analytics modules, and resolve
      the redundant decoded-container casts in `scripts/json_helpers.py` without blanket
      ignores.

- [ ] we're using ConfigMaps to store runtime code, when the files should be in the container
      image; this is fine for dev/testing, but once the code is stable, we should bake it into
      the image and remove the ConfigMaps

- [ ] centralize the manifest of 'bad' cluster nodes; implement a periodic review of the list
      and remove nodes that have been fixed
