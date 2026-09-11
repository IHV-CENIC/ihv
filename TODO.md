# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep only logs and historical data in `tmp/`.

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.
  - Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting,
    and PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a
    recent locally stored record.

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract.

- The RAK seismic prototype is inactive, pending future deployment. Exclude it from
  active-fleet delivery, RF-loss and recovery completion criteria. Configure its current
  credentials, verify joining and telemetry, and validate persistent buffering before
  deployment.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

<!-- working-on: packet-storage-diagnostics -->

- [/] Share packet-permanent storage diagnostics through one standalone payload. Preserve the
  common query, device filtering, output fields, and detailed renamed-device errors.

- [x] Share Field Capture domain-error translation at the HTTP boundary. Preserve guarded
      operation scopes, exception causes, stable 404 details, and route-specific upload
      statuses.

- [x] Share row verification and reporting across the three containment storage payloads.
      Preserve SQL selection, output fields, failure boundaries, and standalone remote
      delivery.

- [x] Share block-polygon fixtures across classifier, metadata-report, and split-candidate
      tests. Preserve coordinates, polygon order, and fresh mutable values for each call.

- [x] Repair the containment review snapshot’s eight stale Python source paths. Read maintained
      sibling sources while keeping historical evidence and snapshot output under `tmp/`.

- [x] Share transport-hardening origin inventory across both namespaces. Preserve kubectl
      arguments, JSON traversal order, matched paths, and exact output.

- [x] Share synthetic delivery-validation payload construction for the external monitor and
      archive watchdog. Preserve identities, reason text, diagnostic details, and isolated
      delivery.

- [x] Share packet-progress telemetry readback, profile assertions, and report output. Preserve
      both start-time sources, device order, query bounds, and report destinations.

- [x] Share private stderr persistence across containment storage and rotation failures.
      Preserve creation and truncation, mode-0600 tightening, exact text, and reporting order.

- [x] Share identical containment SSH arguments across seven callers. Preserve binding,
      identity file, connection options, remote commands, and filename entrypoints.

- [x] Repair four remaining containment scripts that read removed `tmp/` Python sources. Use
      maintained rotation, preflight, inventory, and ledger files while preserving remote
      payloads, command order, and failure behavior.

- [x] Consolidate containment storage-verification launchers and repair missing source paths.
      Read maintained diagnostics instead of removed `tmp/` Python files; preserve SSH input,
      report paths, timeout, exit status, and private error-file permissions.

- [x] Share duplicated credential-containment health assurance. Preserve the SSH command,
      service assertions, report destinations, credential checks, and output order.

- [x] Consolidate PurpleAir live and historical request fields into one shared contract.
      Preserve field order, request URLs, cache schemas, and source validation.

- [x] Share repeated read-only media-extraction fields across cache and record option
      contracts. Preserve each view’s required fields, assignment guards, and report/cache
      behavior.

- [x] Share validated source-edit preview and apply output across documentation and literal
      formatting tools. Preserve validation before writes, diff text, file order, and counts.

- [x] Share repair-value readback across collision and restoration diagnostics. Preserve query
      parameters, equality counts, conflict reports, and restored-value completeness
      assertions.

- [x] Share latest payload readback across fleet-recovery and rollout diagnostics. Keep
      lookback, frame matching, value comparisons, fleet assertions, and output order.

- [x] Consolidate duplicated Direct ODM read-only context contracts. Preserve assignment guards
      and the narrower retry and registration views.

- [x] Share sensor payload canonical-value SQL between digest and detailed reads. Keep source
      filters, value encoding, multiset digests, and query parameters unchanged.

- [x] Share GDD fixed-history timewindow construction across dashboard and comparison widgets.
      Preserve season bounds, aggregation, visibility settings, and generated payloads.

- [x] Repair the reconciliation image context and Dockerfile after package moves. The exported
      context lacks `dashboard/`, `scripts/`, and required `ingestion/` sources. Use current
      package paths and verify the entrypoint from the staged payload.

- [x] Use shared streaming file hashes for sensor recovery artifacts and approval checks. Keep
      exact digests, report-state guards, and mismatch errors.

- [x] Share AWS CLI JSON retries between the S3 deletion audit and restoration verifier. Keep
      five attempts, backoff timing, parsing failures, and caller-specific diagnostics.

- [x] Share the durable-lock verification contract between tests and the installed-lock
      diagnostic. Keep timing assertions and verification against the selected installed
      module.

- [x] Share guarded profile-sync arguments between Dragino and Milesight commands. Keep help
      text, defaults, and the snapshot/report requirement before apply.

- [x] Use the shared SSH report transfer in candidate-content verification. Keep its input and
      report paths, stderr handling, and nonzero-exit error.

- [x] Share byte-range sampling across S3 copy and local/remote content verification. Keep
      sample size, ordering, overlap, zero-size behavior, and remote execution support.

- [x] Share the remote candidate scan command-line inputs and SSH report transfer. Keep each
      scan program, stderr policy, output-directory rule, and summary format.

- [x] Share the remaining namespace cleanup resource-selection sequence. Keep the resumed
      service reread, resource guards, and exact request order.

- [x] Share snapshot and guarded-deletion reporting in the namespace cleanup scripts. Preserve
      private snapshots, deletion preconditions, and action-log ordering.

- [x] Share the Atmos recovery value comparison between replay and verification. Keep numeric
      tolerances, boolean handling, and exact string comparison.

- [x] Share ETag normalization across the remaining recovery commands. Keep exact case for S3
      fingerprints and lowercase MD5 values for local recovery.

- [x] Repair the optional coverage setup in `tests/README.md`. The example names the retired
      `scripts/` tree and needs `pytest-cov`, which is absent from the current environment.
      Document the required test environment and use the current source owners.

- [x] Share JSON report reads and writes across storage recovery tools. Keep object errors,
      report bytes, and temporary-file rules. Split the large version-restore command by
      responsibility.

- [x] Share Python source paths with the three remaining analysis tools that use these filters.
      Keep test-use counts, scan limits, and invalid-source rules.

- [x] Share tracked Python paths across the audit, analysis tools, and Mypy. Keep test filters,
      Git order, and missing-file rules.

- [x] Audit the code moved from `tmp/`, organize it by owner, and remove obsolete or redundant
      files. Keep only logs and historical data in `tmp/`. Remove or redact secrets,
      credentials, and sensitive data from all retained source. Check every moved file against
      maintained code before deciding to delete it or keep its unique functionality.
  - [x] Convert useful diagnostics and comparisons to reusable tools with explicit inputs.
        Prometheus, BM25, gateway terrain analysis, documentation edits, and Dagster admission
        checks now accept inputs. Numeric, type-contract, and notebook cases have regression
        tests. Cron probes and retries now preview jobs. Recovery checks use exact alert
        identities. Review and aggregate checks pass. Seven images are published with matching
        manifest pins.
  - [x] Move ingestion code to `ingestion/` and Dagster code to `ingestion/dagster/`.
  - [x] Move sensor code to `sensors/`. Keep `sensors/dashboard/` focused on dashboard content.
  - [x] Keep general Kubernetes manifests, configuration, and scripts in `k8s/`. Keep
        subsystem-specific manifests in their owner's `k8s/` directory and remove duplicates.
  - [x] Retire the root `scripts/` directory. Move unique tools to their owners and remove
        obsolete or redundant files. Verify all updated callers and build contexts.

- [ ] Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the
      SDI-12 and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical
      measurement keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with
      duplicate and conflict rejection. Do not issue 0x31 history requests until this is
      complete; the current risk is recording recovered observations as new data. See the
      Dragino and SenseCAP guardrails in [sensors/CHIRPSTACK.md](sensors/CHIRPSTACK.md).

- [ ] Diagnose repeated CVAT worker liveness timeouts. A direct annotation-worker probe passed
      in 9.413 seconds against a ten-second limit. Check probe startup cost and current restart
      rates before changing health limits.

- [ ] Complete the platform repairs identified by the September 10 probes: node image
      content/transfer failure, Northwestern DNS/network loss, runtime instability, southeast
      Ceph slow operations, and the per-CronJob scheduling gap. Scoped exclusions are in place;
      obtain platform logs and rerun the probes before closing these causes. See the
      [platform follow-up](k8s/monitoring/incidents/2026-09-10-platform-followup.md).

- [ ] Complete the namespace inventory for `ihv-jupyterlab` and `ihv-llm` with authorized read
      access. Current Kubernetes requests return HTTP 403.

- [ ] Confirm that the old gateway process on `nautilus1.sox.net` has stopped, then remove Pod
      `thingsboard-native-gateway-55b4cbc68b-xdlvv`, stuck terminating since August 30. The
      namespace cleanup removed 29 obsolete objects and preserved storage. See the
      [cleanup audit](k8s/monitoring/incidents/2026-09-10-namespace-cleanup.md).

- [ ] Verify the September 11 Dagster event-tailer mitigation under representative demand. A
      real PostgreSQL replay reproduced a missed late commit. The configured reread recovers it
      without duplicates. Confirm the next operator report completes. Identify the Mac archive
      container restart and obtain southeast Ceph logs for the replication timeout. See the
      [September 11 investigation](k8s/monitoring/incidents/2026-09-11-alert-recovery.md).

- [ ] Close the remaining September 10 platform alert causes. Obtain image-pull, Ceph, DNS, and
      CronJob controller logs for the recorded windows. Review the new node exclusions by
      September 17. Reassess PostgreSQL memory under representative demand. Backup recovery,
      idle NodeODM suspension, PostgreSQL CPU sizing, and the deployed Dagster health fix are
      complete. Mac alerts matched credential maintenance, and fresh local checks passed. See
      the [alert investigation](k8s/monitoring/incidents/2026-09-10-alert-causes.md).

- [ ] Replace or renew the archive verifier key before `2026-10-10T15:25:32.157000+00:00`. Its
      current permissions remain tenant-admin. Implement strict read-only verification through
      an operation and device allowlist before claiming reduced permissions. Preserve
      credential identity checks and verified replay. See the credential transport review.

- [ ] Make the collector-token maintenance helper resumable before reuse. Reconcile old/new
      server and Secret states while keeping incomplete producers suspended. The September 10
      cutover completed for both collectors; this is failure-recovery hardening for the helper
      in `tmp/task-credential-containment/rotate-collector-tokens.py`.

- [ ] Diagnose the combined credential inventory helper's remote timeouts before reuse. Three
      runs stopped before any remote output. Separate SSH, input, database and exact
      remote-stage probes passed. The cause is unproven. Scripts and evidence are in
      `tmp/task-credential-containment/`.

- [/] generate a list of sensors (including their 'nice' labels and block/slope) that are
  dropping packets due to rf signal issues; give a brief summary of things we have done to
  mitigate these issues, and how effective they have been; give a brief list of additional
  steps we could take to improve without adding new hardware.

  The September 6–9 report covers 25 active devices. See the
  [sensor RF report](sensors/chirpstack/sensor-rf-summary-2026-09-09.md) for 12 likely RF-loss
  candidates, labels, trial results, and recommendations. Each quad counts as one device.

  Attribution remains open. Obtain Kona receiver/forwarder logs to exclude loss before primary
  broker acceptance. Of 1,141 candidate gaps, 1,140 are absent from the gateway archive.
  ChirpStack rejected the remaining packet after reception.

- [ ] Audit ThingsBoard time-range boundaries in `thingsboard_telemetry_window_reads.py` and
      callers. Equal start/end timestamps returned no data for a known stored point; a window
      from one millisecond before to one millisecond after returned it. Correct the
      inclusive-bound contract and add a meaningful regression before using exact-point reads
      as overwrite guards. The ATMOS recovery preflight limitation is in the incident.

- [ ] Recheck utilization after resource changes over a fresh 72-hour window. Preserve database
      cache performance. Measure a representative GPU embedding run and S3 sync. Restore
      kubelet metrics for the five pods on `v100-cc-star-01.noc.ucsb.edu`. See the
      [resource sizing review](k8s/monitoring/incidents/2026-09-09-resource-sizing.md). Review
      the temporary Influx standby node selector after the Ceph mount timeout on
      `bw6600-02.ts.fresnostate.edu` is resolved.

- [ ] Reassess TimescaleDB memory after historical replay finishes. Its memory request and
      limit are now 16 GiB to preserve cache performance. Reduce resources only if sustained
      idle capacity warrants it. Per the user, allocations at or below 1 CPU and 2 GB RAM are
      exempt from utilization penalties.

- [ ] Resolve the cause of the 2026-09-09 archive dead-man scheduling gap. The last Job
      completed at 15:26:32 UTC. The next Job was created at 15:43:33 UTC. Scheduling
      recovered, but the controller cause is unproven. Obtain platform controller logs for that
      window. See [incident evidence](k8s/monitoring/incidents/2026-09-09-memory-deadman.md).

- [ ] Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
      counter, FPort, raw payload, and receive metadata. This prevents another situation where
      only sink-arrival timestamps survive and canonical backfill becomes impossible. Much of
      this work has been done, confirm the implementation and complete any remaining steps.

- [x] create jupyter notebook for exporting sensor data
  - [x] support filtering in various ways, such as by date range, sensor type, block, etc.
  - [x] support different export formats: CSV, JSON, and Excel.
  - [x] pull from public-readable source so this can be run without needing authentication.

  The Sensor Data profile is deployed in JupyterHub release 27. Its pinned image includes the
  notebook and all dependencies. A full run in the user server exported 64,179 observations to
  CSV, JSON, and Excel, with matching row counts and no warnings. The notebook and exporter
  hashes match the checkout. Outputs and the executed notebook remain in the user's persistent
  home. Evidence is in `tmp/task-sensor-export/hub-execution-summary.json`.
  `direnv exec . make all` passed: 3,128 general tests, 17 skips, and 120 Dagster tests.
  Standards and Intent reviews found no blockers.

- [x] Audit the subsystem documentation for accuracy.

- [x] Audit the repository-level documentation for accuracy.
