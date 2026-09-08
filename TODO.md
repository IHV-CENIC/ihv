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

- [x] Simplify folder sidecar collection while preserving extension and glob order. Verified
      129 complete candidate lists and 14 focused tests.

- [x] Count unique sidecar coordinates only after the stationary-warning threshold.

- [x] Share sidecar file loading before configured text parsing.

- [x] Stream unlabeled GPS coordinate matches during sidecar parsing.

- [x] Iterate GPS percent checkpoints without a temporary list.

- [x] Deduplicate sampled GPS indices with ordered dictionary keys.

- [x] Use the shared GPS coordinate validator directly in ExifTool parsing.

- [x] Normalize accepted ExifTool camera values once.

- [x] Let the altitude sample constructor infer ExifTool references.

- [x] Let the altitude sample constructor infer sidecar references.

- [x] Stream altitude sample values into summary validation.

- [x] Remove redundant missing-value guards from altitude provenance counts.

- [x] Normalize altitude provenance text once with the shared helper.

- [x] Share the valid-sample append step across altitude input forms.

- [x] Check single altitude references without temporary sets or count summation.

- [x] Select GPS summary endpoints without building point lists.

- [x] Derive extractor output totals from status counts.

- [x] Let the shared JSON loader handle missing dataset directories.

- [x] Remove temporary dictionaries from catalog query matching.

- [x] Avoid rebuilding the allowed-field set during catalog query validation.

- [x] Use the shared skipped-set helper directly in STAC registration.

- [x] Validate required dataset fields without a temporary dictionary.

- [x] Assemble dataset enrichment sections directly in order.

- [x] Share STAC asset-row construction across primary, attached, and derived assets.

- [x] Reuse the selected STAC collection ID for item links.

- [x] Remove redundant derivative summary collections and string conversions.

- [x] Share I360 output-row construction across the ordered file policy.

- [x] Reuse prepared review category order when rendering suggested actions.

- [x] Share GPS point aggregation across all review metadata sections.

- [x] Prepare storage file mappings once for raw and sorted locations.

- [x] Remove intermediate copies from candidate projection and readiness helpers.

- [x] Read candidate fields without copying the payload.

- [x] Remove the redundant exact-path suffix branch.

- [x] Share optional review bullet formatting.

- [x] Share review-row cell rendering.

- [x] Reuse route IDs during big-route classification.

- [x] Unpack runtime op configuration directly.

- [x] Derive ready-row totals from review counts.

- [x] Share the review source frequency index.

- [x] Reuse indexed big-route source sets for totals.

- [x] Remove the intermediate decision-row copy.

- [x] Share final intake payload assembly.

- [x] Apply report update mappings directly.

- [x] Share intake set summary counts.

- [x] Remove the scanner parent-key adapter.

- [x] Order capture groups directly by cached values.

- [x] Reuse destination counts for assignment membership.

- [x] Reuse prepared route sections in split verification.

- [x] Normalize split destination blocks once.

- [x] Reuse normalized identities when ordering merged records.

- [x] Extract I360 manifest labels once for summary counts.

- [x] Stream filtered merged findings into shared counters.

- [x] Stream validation values to the shared count owner.

- [x] Call shared grouping directly from intake batch assembly.

- [x] Discover metadata set paths without grouping objects.

- [x] Select capped media keys without a full sort.

- [x] Select bounded orphan samples without sorting all records.

- [x] Use the optional-state loader directly for Nextcloud audits.

- [x] Share validation-pair alert dispatch.

- [x] Derive orphan byte totals from retained audit records.

- [x] Reuse parsed watchdog restart counts.

- [x] Share variable-inventory data-key rendering.

- [x] Collect dashboard variable references in one traversal.

- [x] Collect authoritative repair keys uniquely.

- [x] Keep missing-key repair values scalar end to end.

- [x] Remove unreachable conflict planning from missing-key repairs.

- [x] Separate payload-repair reads from reconciliation.

- [x] Remove unused ordering from repair coverage checks.

- [x] Share sensor-store payload row collection.

- [x] Reuse scalar classification in sensor-store parity repair.

- [x] Use the shared atomic writer directly for PurpleAir history caches.

- [x] Move PurpleAir timestamp validation to the shared value owner.

- [x] Share Weather.gov request policy.

- [x] Consolidate Weather.gov measurement projection.

- [x] Derive PurpleAir metadata exclusions from field mappings.

- [x] Reuse strict string normalization in PurpleAir telemetry.

- [x] Share PurpleAir replay batch accounting.

- [x] Derive PurpleAir retries from the attempt index.

- [x] Consolidate PurpleAir dry-run credential guards.

- [x] Simplify maintainability audit classification.

- [x] Remove redundant network exception subclasses.

- [x] Consolidate nearest-block column projection.

- [x] Share PostGIS sensor metadata projection.

- [x] Reuse the inventory placeholder decision.

- [x] Make block inference read PostGIS coordinates directly.

- [x] Separate sensor inventory naming from workbook loading.

- [x] Simplify UgCS source selection guards.

- [x] Use the shared UgCS decimal formatter directly.

- [x] Clarify monitor confirmation counts.

- [x] Select unsorted intake date minima directly.

- [x] Derive BM25 document frequency from postings.
- [x] Consolidate watchdog service-check assembly.

- [x] Clarify watchdog restart evidence.

- [x] Remove redundant exception subclasses.

- [x] Remove redundant internal-bucket exclusions.

- [x] Separate Influx bridge value mapping.

- [x] Reuse validated Kafka plan evidence.

- [x] Separate Kafka durability state parsing.

- [x] Consolidate Dragino soil-profile dispatch.

- [x] Select capture timestamp bounds directly.

- [x] Simplify spatial report pair iteration.

- [x] Separate PostgreSQL payload-repair writes.

- [x] Reuse verified duplicate-cleanup inventories.

- [x] Simplify I360 build-context staging.

- [x] Give I360 output validation a runtime owner.

- [x] Simplify direct ODM candidate validation.

- [x] Reuse review-table candidate normalization.

- [x] Stream stitched I360 output hashing.

- [x] Share hierarchical paper chunk metadata.

- [x] Separate sensor-store frame readers.

- [x] Share point-assignment review evidence.

- [x] Separate sensor watchdog API ownership.

- [x] Simplify runtime provenance environment capture.

- [x] Separate metric-dashboard regression cases.

- [x] Share persisted UI-state record validation.

- [x] Share dataset-selection state updates.

- [x] Centralize Field Capture account-mode copy.

- [x] Share image-builder registry digest resolution.

- [x] Consolidate GPS sidecar format regressions.

- [x] Share Qdrant chunk-level count queries.

- [x] Share retained Milesight profile evidence checks.

- [x] Separate Dagster health authentication regressions.

- [x] Batch container version checks and separate build regressions.

- [x] Share sorted-mismatch conflict backups.

- [x] Separate split-candidate route regressions.

- [x] Split spatial-assignment regressions by policy.

- [x] Share map dataset processing-state updates.

- [x] Separate bridge PostgreSQL storage from synchronization.

- [x] Share the canonical Dragino numeric field schema.

- [x] Consolidate fleet-backfill numeric field rendering.

- [x] Share complete InfluxDB line rendering between PurpleAir and ChirpStack archive payloads.

- [x] Simplify the InfluxDB bridge repair loop. Separated per-hour execution from gap
      selection. Added PostgreSQL coverage for point budgets shared across hours.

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
