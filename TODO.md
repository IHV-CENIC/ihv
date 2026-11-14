<!-- working-on: Run the smallest same-day video 3DGS candidate end to end, then generate all three comparison candidates -->

# IHV - TODO Tasklist

## Pending

### Urgent

- [x] Compare soil-sensor responses across rainfall events after October 31 and during the
      previous winter and spring. Check 19 recorded storms and 20 soil-water channels, with
      matching temperature and conductivity. Sixteen onsets pass the rain-coverage screen.
      Verify repeated decreases at P upslope and F downslope channel 2. Keep probe, season and
      response window separate. All 36 complete input files match their hashes. Eight numerical
      controls and all 20 original October 31 comparisons pass. Preserve source values, quality
      exclusions, dormant-device scope and Google reports. Historical matric coverage remains
      incomplete. See the [comparison](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- [/] SKIP: Historical matric exports fail the duplicate-identity assertion before saving
  complete fields. Investigate only from retained evidence or the next needed export. The
  capture now saves rejected rows and duplicate counts before it fails. Do not rerun a long
  query without a new need. Do not deduplicate or infer missing values. The completed soil
  comparison reports this gap. See the
  [comparison limits](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- [/] SKIP: Local logger command, cut and timing readbacks are needed. Diagnose incomplete
  matric-temperature responses and recover only supported values. Scheduled radio bodies remain
  limited to ten or eleven bytes. A nonpersistent LoRaWAN test identifies B North as TEROS22
  firmware 1.00 and returns a complete 17.4-degree temperature with verified legacy and CRC6
  checksums. The documented LoRaWAN interface cannot dump saved command, DATACUT and timing
  settings. Obtain those settings through a supported local or separate diagnostic path before
  a one-unit capture repair. Leave unrecoverable temperatures missing and preserve quality
  flags. See the [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md) and
  [wire review](tmp/tasks/sensors/teros22-decoder-review-2026-11-11/README.md).

- [/] SKIP: Four local configuration readbacks and one-unit bench qualification are needed.
  Diagnose the existing TEROS22 logger and decoder setup, then prepare the capture fix before
  configuring and deploying new matric sensors. The offline candidate, exact-base codec, packet
  verifier, commissioning procedure and rollback requirements are prepared. All 104 focused
  tests, types and both reviews pass. Replay preserves values and quality flags across 821
  retained packets. No live codec, logger setting or source data changes. Obtain all four
  installed-setting readbacks, verify power and radio capacity, pass release qualification and
  prove complete scheduled capture on one unit before activation. Commission each new unit
  before deployment. Preserve missing-temperature flags, calibration uncertainty and Google
  reports. See the [commissioning procedure](sensors/chirpstack/TEROS22_COMMISSIONING.md) and
  [preparation evidence](tmp/tasks/sensors/teros22-fix-preparation-2026-11-12/README.md).

- [/] SKIP: Physical inspection and a reference comparison are needed. Investigate PurpleAir
  A/B particulate disagreement. The 324 checked live samples match all four public PM2.5
  estimate fields exactly. Channel B was downgraded in five October 17 observations, with
  confidence of 16 to 18 percent. On-device and cloud values also disagree. Correction and
  installation-condition validation require physical inspection and a reference comparison.
  Keep both channels and estimate variants separate. Local agreement limits and figures are
  retained without Google report edits. See the
  [diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md).

- [/] SKIP: The remaining physical cause needs independent evidence from the event. Explain the
  October 31 soil-moisture changes under confirmed site history. The user confirms no
  installation changes, no irrigation and no sensor calibration since installation. No further
  activity records are requested.

  All 176 checked packets and 1,059 values match source decoding and public export. Recorded
  rain totals 3.825 mm and overlaps changes with opposite signs across probes. The data show
  rain coincidence, not one proven physical mechanism. No numerical correction is supported.
  Preserve source values, withheld history and Google reports. See the
  [site-history clarification](tmp/tasks/sensors/soil-site-history-2026-11-12/README.md) and
  [original diagnosis](tmp/tasks/sensors/soil-step-2026-11-12/README.md).

- [/] SKIP: Fresh NFC reads and colocated reference measurements are needed. Investigate
  persistent CO2 offsets before interpreting slope effects. All 223 checked packets, including
  all eight minima, match independent payload decoding and public values. P remains -103 ppm
  across 1,005 paired hours. August NFC records do not establish November settings or
  calibration history. Exposure validation and supported correction require fresh NFC reads and
  a colocated reference comparison for P, B North and F. Preserve original values and Google
  reports. See the [diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md).

- [/] SKIP: Exact installed-timer readbacks are needed. Diagnose unequal report counts hidden
  by nearly complete hourly coverage. Add shared observation-count tables to both report paths
  and preserve existing values and quality exclusions. All 17,911 selected public values match
  retained archive reports. All three sink ledgers are complete for that cohort. Frame counters
  contain 6,199 unobserved positions. Fresh gateway controls and dated received-frame
  exceptions prevent a universal RF-loss claim. Exact installed-timer readback and unique
  RF-versus-forwarding attribution remain unverified. No supported setting change is
  identified. Retain count and sampling-sensitivity evidence without Google report edits. See
  the [implementation and diagnosis](tmp/tasks/sensors/report-counts-2026-11-12/README.md).

### Priority

- [/] Run the smallest same-day video 3DGS candidate end to end, then generate all three
  comparison candidates. Start with P on July 24 (32.22 GB). Then run B North on July 13 and
  July 24. Reuse existing Dagster, stitching, COLMAP, trainer and storage elements. Keep
  dataset choices and processing controls parameterized. Verify source identity, complete
  reconstructions, renders, output readback and comparison artifacts. Group P recordings
  0006–0008 as one continuous cross-grid flight. Use RGB only and exclude concurrent
  multispectral recordings. Preserve distinct mission variants. See the
  [active run record](tmp/tasks/splat/video-e2e-2026-11-13/README.md). Restore chronological
  matching for held-out frames and qualify the trainer's CUDA extension before training. The
  repaired P drone model passes the unchanged source-coverage gate. Use the qualified GPU mapper
  by default; keep CPU-only preparation off GPUs. Integrate the shared workload node exclusions
  and configurable placement pools before training submission. See
  the [prepared runtime repairs](tmp/tasks/splat/runtime-compat-2026-11-14/README.md).

- [ ] Extend the shared node exclusion registry with process and capability scope. Retain each
      exclusion's reason, evidence, review date and affected workload. Distinguish transient node
      faults from runtime or process incompatibilities, such as CUDA driver, GPU architecture,
      storage or network requirements. A node excluded for one process must remain eligible for
      other supported processes. Reuse the existing workload profiles and apply the richer policy
      to discovery, preflight and worker placement. Test that unrelated processes remain eligible
      and that confirmed faults still block affected jobs. The registry currently records reasons
      and workload profiles, but does not model these compatibility requirements explicitly.

- [x] Scaffold same-day drone and Insta360 3DGS generation and overlap combination in Dagster.
      Discover low-altitude video candidates from incoming and sorted reports. Keep larger date
      deltas disabled until same-day trials pass. Record training and alignment gates before
      merging. The scaffold writes pending worker requests and reproduces all 19 current
      block/day candidates. See the [workflow guide](splat/DAGSTER_VIDEO_WORKFLOW.md) and
      [candidate list](tmp/tasks/splat/dagster-video-scaffold-2026-11-13/evidence/dual-3dgs-candidates.md).

- [ ] Qualify native Dagster video 3DGS workers and activate the scaffold. Build and verify the
      code-location image. Measure planning memory before enabling the sensors. Select one
      same-day sensor area. Qualify source readback, Insta360 stitching, frame preparation,
      exact GPU images, baseline and joint outputs, alignment, export readback and
      cancellation. Preserve source videos and splats. Keep publication withheld until the
      required evidence passes.

- [ ] Qualify frame selection for partial-field drone routes before 3DGS training. GPS points
      inside a field can be transit footage. Select clip intervals and camera views that
      actually cover the sensor rows. Keep the full source lineage and compare recording
      breaks.

- [ ] Compare InfiniSplat v3, Horizon-GS and SkySplat with the qualified 3DGS baseline. Verify
      each input contract, runtime, weights and export quality. Record InfiniSplat project
      registration before organizational activation. Keep larger capture-date differences
      disabled until same-day visual trials pass. See the
      [backend notes](splat/DAGSTER_VIDEO_WORKFLOW.md).

- [x] Qualify and roll out Sage Tracker 0.2.7. Native canary and production startup reconcile
      all 27 devices. Before, canary and production audits retain all 27 connection IDs and
      hardware links without extra registrations. Production records 45 live updates with zero
      warnings, errors or restarts at the final check. Preserve credentials, settings, the
      stable MQTT session and unchanged forwarder. Remove both owned helpers and retain
      immutable 0.2.5 rollback. See the
      [rollout record](tmp/tasks/dev/sage-tracker-027-2026-11-13/README.md).

- [x] Restore H02A rule evaluation after the node InfluxDB OOM loop. The database keeps its
      image and PVC with the qualified memory repair. Queries and scheduling work. The patched
      loader is ready, and independent source-to-local proof verifies 142 fresh observations.
      The rule checker has zero restarts and no observed scheduler errors. Historical backfill
      remains separate. See the
      [fresh delivery record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/fresh-delivery.md)
      and [original repair](tmp/tasks/dev/sage-rule-dependency-2026-11-12/README.md).

- [x] Restore the H02A rule checker's existing read-only InfluxDB credential. Its actual
      configured query returns HTTP 200 with fresh observations. The checker retains the
      verified read-only authorization. The patched loader retains its existing read/write
      Secret and is ready with fresh destination proof. No database authorization changes. See
      the
      [fresh delivery record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/fresh-delivery.md)
      and [credential repair](tmp/tasks/dev/sage-influx-auth-2026-11-12/README.md).

- [x] Contain unsafe H02A loader acknowledgements. The exact deployed image acknowledges
      synthetic records after a rejected database write. Pause only that loader at zero
      replicas. Native readback confirms its Pod is absent and 408,716 records remain queued,
      with no consumer or unacknowledged deliveries. Preserve the database, production Sage,
      Tracker and bucket retention. See the
      [containment record](tmp/tasks/dev/h02a-loader-capacity-2026-11-13/README.md).

- [x] Prepare and qualify an exact-base H02A loader safety patch. All 11 actual-image tests
      pass for rejected writes, invalid batches, acknowledgements and bounded prefetch. The
      patch preserves original fields and applies without fuzz to the verified source hash.
      Keep the live loader paused until native capacity, retention and delivery gates pass. See
      the [candidate record](tmp/tasks/dev/h02a-loader-safety-2026-11-13/README.md).

- [x] Qualify the patched H02A loader with the native broker and database. All failure cases
      preserve exact redelivery. Successful writes retain full tags, values and timestamps.
      Native prefetch stays at 250, and measured memory fits 100 MiB. Remove all synthetic
      resources and preserve the production queue and workloads. Keep full recovery in
      progress. See the
      [qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/native-qualification.md).

- [x] Qualify durable queue preservation for H02A recovery. All 15 focused tests and the native
      25-message pilot pass. Require verified durable bodies, complete AMQP properties and
      receipts before source acknowledgement. Sync all directory links and enforce deadlines.
      Keep production transfer, backfill and fresh ingestion required. See the
      [archive qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-qualification.md).

- [x] Preserve and classify the complete H02A backlog before recovery. All 431,205 original
      messages and body bytes match the verified durable archive. The full census identifies
      431,158 ChirpStack measurements and 47 Sage scheduler events. Keep newer arrivals queued,
      preserve original timestamps and AMQP properties, and remove the owned helper. No purge
      or retention change. Backfill and fresh ingestion remain required. See the
      [preservation record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-preservation.md).

- [x] Qualify a real-data H02A backfill pilot. All 1,000 observations pass exact value,
      stored-tag and nanosecond readback. Eight actual-image regressions cover readback
      escaping, empty tags and true conflicts. Per-batch storage and memory checks pass.
      Preserve all raw originals and remove the helper. Full backfill and fresh ingestion
      remain required. See the
      [real-data pilot](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/real-pilot.md).

- [x] Activate the qualified H02A loader with one bounded consumer. The mounted source matches
      the reviewed patch. The waiting queue is empty, prefetch is 250, and startup has zero
      warnings, errors or restarts. Preserve credentials, resources, database and retention.
      Keep backfill and fresh ingestion proof required. See the
      [activation record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/activation.md).

- [x] Verify fresh H02A local ingestion against independent source records. All 142
      observations from 16 ChirpStack events match exact original values, nanosecond timestamps
      and source identity. The existing read-only query credential works. Remove the
      verification helper. The primary loader remains ready with one bounded consumer and no
      observed errors or restarts. Keep historical backfill required. See the
      [fresh delivery record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/fresh-delivery.md).

- [x] Trace the public Sage text-readback path and test its normalization behavior. The
      public API uses an Influx Go client whose CSV reader converts CRLF to LF. Three synthetic
      controls pass. Recheck the same 142-record cloud cohort and 16 source events. Six changed
      values contain CRLF; one contains a standalone carriage return. The reader mechanism alone
      does not explain all seven. Keep deployed-version and central stored-value proof required.
      See the [research](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/cloud-text-research.md).

- [/] SKIP: The deployed central query path and raw stored-value readback are unavailable.
  Investigate carriage-return omission in cloud text responses. Public Go CSV normalization
  reproduces the CRLF class, but one standalone carriage return remains unexplained. Verify
  the deployed image, parser version and escaped central values before selecting a repair.
  Preserve source text, local values and exact comparisons. See the
  [research and controls](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/cloud-text-research.md).

- [x] Reconcile the H02A backfill memory stop and verify containment. The first run completes
      exact checks for 101,686 records. A bounded 64-record resumption also stops at the
      unchanged memory guard. Remove both helpers and verify the healthy primary loader, empty
      queue and zero OOM events. Save measured capacity before future guard failures. Five
      cursor and three diagnostic regressions pass. Preserve all originals and keep full
      recovery blocked. See the
      [stop record](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/stop-record.md).

- [x] Qualify an H02A memory strategy before remaining backlog replay. Profile index and
      query allocations, then qualify indexed exact readback with `GOGC=50`. All 250 read-only
      control records match with zero writes. The new container's lifetime peak is 1.525 GB,
      below the unchanged 3 GiB stop. Preserve the image, PVC, two-day retention and 4 GiB hard
      limit. Fix application readiness before CLI checks and bind checks to deliberate new
      runtime identities. Keep full backfill required. See the
      [qualification](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/diagnosis.md).

- [x] Recover the H02A local InfluxDB loader from batches beyond retention. Complete exact
      readback for all 8,955 remaining source records under the unchanged limits. The full
      ledger accounts for all 431,205 originals: 110,641 receive cumulative database
      verification and 320,564 remain archived outside the live window. This is not a current
      database point count. Verify 104 fresh observations from 13 independent source events
      with complete effective tags, exact values and nanosecond times. The queue is empty, and
      all helpers are removed. Keep all raw originals, two-day retention and the 5 GB claim.
      See the
      [recovery result](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

- [x] Verify hosted CI for the canonical Sage recovery records. Pipeline 92960 and its
      validation job pass for commit `004add1`. Both remotes hold the qualified records commit.
      No application source or image changes accompany the records. Keep central cloud-text
      access and recurrence diagnostics separate from completed local recovery. See the
      [CI receipt](tmp/tasks/dev/non-3dgs-resume-2026-11-14/README.md).

- [/] SKIP: Only an isolated scheduler subscription EOF is observed, without a known cause.
  Investigate a recurrence only from useful diagnostic evidence. The configured rule query
  works, and no rule-evaluation failure appears in the checked window. Preserve the first
  event's timestamp, error classes and hash. On recurrence, capture the scheduler image,
  subscription target class, runtime state and dependency health together. Do not change
  timeouts or retry a production stream without repair evidence. See the
  [diagnostic and bounded collector](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

- [x] Verify H02A cloud validation and destination delivery. Fresh readback returns 46
      production 0.2.5 measurements with complete source identity. A previously empty
      one-minute window now returns 36 records. The earlier availability gap no longer
      reproduces, and its cause remains unknown. Add a bounded, value-free delivery check with
      failure diagnostics and HTTP regression tests. Preserve queues and the separate loader
      recovery. See the
      [delivery record](tmp/tasks/dev/sage-cloud-delivery-2026-11-13/README.md).

- [x] Qualify the native live Sage 0.2.6 canary. The published ARM64 digest runs for 664.5
      uninterrupted seconds, with 62 decoded uplinks and 478 dry-run measurements.
      Subscription, filtering and runtime gates pass with zero warnings, errors or restarts.
      Delete only the owned Pod and clear only its MQTT session. Production and Tracker remain
      on 0.2.5. See the [canary record](tmp/tasks/dev/sage-canary-2026-11-12/README.md).

- [x] Diagnose and fix the two empty decoded-uplink rejections before the next Sage activation.
      Both archived events are SDI-12 device 4 FPort 6 objects that the codec deliberately
      leaves empty. Canonical commit `ecbb0d2` moves the existing unsupported-port filter
      before scalar validation in candidate 0.2.7. Both exact rejections now filter normally.
      Both nearby FPort 2 outputs retain exact hashes. All 40 tests, lint, native image build
      and CLI smoke pass, with both reviews clear. Preserve source data, codecs, timestamps and
      the zero-error gate. See the
      [repair record](tmp/tasks/dev/sage-empty-uplinks-2026-11-13/README.md).

- [x] Publish qualified Sage candidate 0.2.7. Hosted pipeline 92826 and Jenkins build 10
      succeed for reviewed source `ecbb0d2`. Both published architectures pass CLI,
      unsupported-port behavior and all six source-hash checks. Keep 0.2.5 and 0.2.6 registry
      digests unchanged. Production and Tracker remain on 0.2.5. See the
      [publication record](tmp/tasks/dev/sage-publication-2026-11-13/README.md).

- [x] Activate Sage 0.2.7 after the user accepts the clean 3,019-second live canary. Preserve
      its original unmet two-event coverage result and the explicit acceptance. Suspend job
      5792 and prove native goal withdrawal and old-writer absence before submitting job 5871.
      The exact published image is the sole API and runtime writer, with zero restarts,
      warnings or errors. Fresh readback verifies 112 records from 12 events across nine
      devices, with source identity, expected units and no invalid sentinels. Preserve the
      stable MQTT session, suspended 0.2.5 rollback and unchanged Tracker. Local loader
      recovery remains separate. See the
      [activation record](tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

- [x] Publish the qualified Sage Python 3.14 update as version 0.2.6. Jenkins build 9 succeeds
      from reviewed source `df193ac`. Hosted pipeline 92751 passes. Independent registry reads
      confirm AMD64 and ARM64 manifests. Both published images pass CLI checks and match all
      six application source files. Keep the accepted 0.2.5 image and running workloads
      unchanged. Production activation still needs a new passing live canary. See the
      [verified publication](tmp/tasks/dev/sage-publication-2026-11-12/authenticated-resume/README.md).

- [x] Qualify the installed checksum audit. Both content reports pass: 507,794 raw files and
      242,892 sorted files match. The authenticated watchdog is healthy. Independent hashes
      confirm the reviewed exact-base uploader and official rclone 1.76.0.

  The audit starts November 11 at 09:05 Pacific through the existing LaunchAgent. It completes
  November 12 at 16:42 Pacific. Keep rollback copies, media and upload state. Preserve
  schedules, filters, deletion guards and the separate archive recovery gates.

  Both reports contain only matching prefixes. Their hashes remain in local evidence. The final
  log has zero errors. No process restarts or manual replay occur. See the
  [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/checksum/README.md).

- [x] Review the duplicated Cc response-shape guard in public and notebook quality consumers.
      Share the shape check through the parser and preserve both device policies and quality
      labels. All 103 focused tests pass. The full gate passes 6,500 main and 152 Dagster
      tests. Both public API replicas load the new source. All 48 fixed HTTP cohort rows retain
      exact values and quality flags. Keep the old immutable source map for rollback. See the
      [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/cc-quality/README.md).

- [x] Update the base image and README release status in the authored canonical Sage
      repository. Commit `36bec2d` uses the pinned IHV Python 3.14.7 Alpine base and the
      retained 0.2.5 record. Fix the HTTP response cleanup exposed by Python 3.14. Preserve
      existing retry and auth rules. The dependency install, all 36 tests, lint, native ARM64
      build and CLI smoke checks pass. Both reviews have no remaining blocker. Keep the retired
      in-tree application absent. The source update remains unpublished. Qualify both release
      platforms and a new canary before production activation. See the
      [qualification](tmp/tasks/dev/todo-sweep-2026-11-12/sage/README.md).

- [x] Clear the Studio archive delivery backlog and verify delivery by sink. On November 13 at
      10:34 Pacific, all three sinks have 651,749 delivered rows and zero outstanding rows. The
      fresh authenticated watchdog is healthy. Both selected events pass independent reads in
      all three sinks. All ten Studio containers remain unchanged. Reuse the completed matching
      checksum audit. No restart, manual replay or setting change. See the
      [qualified snapshot](tmp/ihv-health-evidence/backlog-2026-11-13/README.md).

- [/] SKIP: The next authorized recovery boundary is needed. Recheck the 14 retained scratch
  attachment warnings at the next authorized recovery boundary. Require fresh tenant-visible
  evidence and a healthy alert evaluation before claiming clearance. Preserve the scratch claim
  and recovery hold. Do not create a consumer or delete CSI objects to silence the warnings.
  Retain the bounded Pod-list access failure until a complete consumer read succeeds. See the
  [follow-up record](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/summary.json).

### Maintenance

## Deferred

- [/] SKIP: Exclusive writer and recovery activation evidence remain unqualified. Qualify
  direct-ODM recovery activation after the historical catalog reconciliation.
