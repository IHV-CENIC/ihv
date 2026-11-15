<!-- working-on: Run the smallest same-day video 3DGS candidate end to end, then generate all three comparison candidates -->

# IHV - TODO Tasklist

## Pending

### Urgent

- [ ] the textbox filter in <https://map-ihv-cenic.nrp-nautilus.io/sources/> does nothing; add
      block and time-based filtering.

- [x] Restore readings API standby failure diagnostics. Record private failure phases, reasons,
      active attempts and latency. Retain runtime and request-duration metrics and warn on
      repeated liveness failures. The 183-case API scope, eight guards and six native vectors
      pass. Both API replicas load the source, three small readbacks pass, and Prometheus
      receives the new series and healthy rule. Keep the database container and restart count
      unchanged. See the
      [qualification](tmp/tasks/dev/influx-standby-restarts-2026-11-14/diagnosis.md).

- [/] SKIP: The readings API standby's initial HTTP stall has no established cause. Diagnose
  the two probe-triggered restarts from new recurrence evidence before selecting a database
  repair. Historical metrics show no OOM or sustained CPU or memory exhaustion. Private
  failure-phase and runtime diagnostics are now active. Preserve previous logs and correlate
  them with failed probes, query activity and exact container identities. Keep probes, limits,
  source downloads and scientific results unchanged without repair evidence. See the
  [diagnosis](tmp/tasks/dev/influx-standby-restarts-2026-11-14/diagnosis.md).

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
  activity records are requested. All 176 checked packets and 1,059 values match source
  decoding and public export. Recorded rain totals 3.825 mm and overlaps changes with opposite
  signs across probes. The data show rain coincidence, not one proven physical mechanism. No
  numerical correction is supported. Preserve source values, withheld history and Google
  reports. See the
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

- [x] Restore execution of the InfluxDB alert routing-label assertion. The assertion followed
      an unconditional `continue`. Check shared routing labels, inherited namespaces for the
      two generic memory alerts and explicit namespaces for the other alerts. All nine
      monitoring cases pass, including real Prometheus replay. No live policy change. See the
      [repair receipt](tmp/tasks/dev/influx-standby-restarts-2026-11-14/routing-assertion/verification.json).

- [/] Run the smallest same-day video 3DGS candidate end to end, then generate all three
  comparison candidates. Start with P on July 24 (32.22 GB). Then run B North on July 13 and
  July 24. Reuse existing Dagster, stitching, COLMAP, trainer and storage elements. Keep
  dataset choices and processing controls parameterized. Verify source identity, complete
  reconstructions, renders, output readback and comparison artifacts. Group P recordings
  0006–0008 as one continuous cross-grid flight. Use RGB only and exclude concurrent
  multispectral recordings. Preserve distinct mission variants. See the
  [active run record](tmp/tasks/splat/video-e2e-2026-11-13/README.md). The repaired P drone
  model passes the unchanged camera-coverage gate. Its first complete 20,000-step splat fails
  image quality: held-out PSNR is 10.1 dB, and renders lack detail. Diagnose camera/point
  conversion and training behavior before expanding cohorts or activating Dagster workers. Use
  verified GPU acceleration and the shared node exclusions with configurable pools. Keep CPU-only
  preparation off GPU hosts. Match CPU and memory requests to measured work. Keep hot I/O on
  local scratch and durable handoffs on the selected PVC. See the
  [Kubernetes performance record](tmp/tasks/splat/kubernetes-performance-2026-11-14/README.md). See the [quality diagnosis](tmp/tasks/splat/training-quality-2026-11-14/) and
  [runtime repairs](tmp/tasks/splat/runtime-compat-2026-11-14/README.md). Compare independent
  splats for the parallel and perpendicular portions of P's flight. Split inside clip 0006 at
  the verified direction change, retain 0007–0008 as perpendicular continuations, and preserve
  the full cross-grid baseline. Reuse cached features and matches, reconstruct each subset
  independently, and use identical training settings and comparison views. See the
  [direction experiment](tmp/tasks/splat/drone-direction-split-2026-11-14/). Replace fixed-time
  frame sampling with an existing adaptive selector. Start with approximately 90% estimated
  visual overlap and validate the estimate on native footage. Compare native ODM selection with
  the existing tracked-point extractor by training all four selector/direction combinations.
  Use the same held-out physical captures and 20,000-step training budget. Keep source frame
  indices, timing and physical-capture evaluation splits. Do not force equal frame counts or
  silently thin frames to meet a cap. Run extraction on CPU before allocating reconstruction
  GPUs. See the [selection qualification](tmp/tasks/splat/distance-frame-sampling-2026-11-14/).

- [ ] Extend the shared node exclusion registry with process and capability scope. Retain each
      exclusion's reason, evidence, review date and affected workload. Distinguish transient
      node faults from runtime or process incompatibilities, such as CUDA driver, GPU
      architecture, storage or network requirements. A node excluded for one process must
      remain eligible for other supported processes. Reuse the existing workload profiles and
      apply the richer policy to discovery, preflight and worker placement. Test that unrelated
      processes remain eligible and that confirmed faults still block affected jobs. The
      registry currently records reasons and workload profiles, but does not model these
      compatibility requirements explicitly.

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

- [/] SKIP: The deployed central query path and raw stored-value readback are unavailable.
  Investigate carriage-return omission in cloud text responses. Public Go CSV normalization
  reproduces the CRLF class, but one standalone carriage return remains unexplained. Verify the
  deployed image, parser version and escaped central values before selecting a repair. Preserve
  source text, local values and exact comparisons. See the
  [research and controls](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/resume-2026-11-14/cloud-text-research.md).

- [x] Verify hosted CI for the canonical Sage recovery records. Pipeline 92960 and its
      validation job pass for commit `004add1`. Both remotes hold the qualified records commit.
      No application source or image changes accompany the records. Keep central cloud-text
      access and recurrence diagnostics separate from completed local recovery. See the
      [CI receipt](tmp/tasks/dev/non-3dgs-resume-2026-11-14/README.md).

- [x] Add a bounded scheduler diagnostic collector for H02A. Capture stream error classes,
      scheduler images and runtime identities, queue counters, database memory and configured
      query access together. All 16 collector cases, lint, types and both reviews pass. The
      native read-only capture passes with stable identities and HTTP 200 query access. Exclude
      source values, log text, credentials and subscription URLs. Keep the isolated EOF cause
      and recurrence-only diagnosis separate. See the
      [collector qualification](tmp/tasks/dev/sage-scheduler-diagnostics-2026-11-14/README.md).

- [/] SKIP: Only an isolated scheduler subscription EOF is observed, without a known cause.
  Investigate a recurrence only from useful diagnostic evidence. The configured rule query
  works, and no rule-evaluation failure appears in the checked window. Preserve the first
  event's timestamp, error classes and hash. On recurrence, capture the scheduler image,
  subscription target class, runtime state and dependency health together. Do not change
  timeouts or retry a production stream without repair evidence. See the
  [diagnostic and bounded collector](tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

- [/] SKIP: The next authorized recovery boundary is needed. Recheck the 14 retained scratch
  attachment warnings at the next authorized recovery boundary. Require fresh tenant-visible
  evidence and a healthy alert evaluation before claiming clearance. Preserve the scratch claim
  and recovery hold. Do not create a consumer or delete CSI objects to silence the warnings.
  Retain the bounded Pod-list access failure until a complete consumer read succeeds. See the
  [follow-up record](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/summary.json).

### Maintenance

- [x] Repair VS Code extension configuration after the checkout move. Verify Ruff, Pylance,
      environment Mypy, both Python selections and Copilot storage after reload. Restore the
      GitHub mirror pull request list while preserving GitLab upstream and all 19 pinned tabs.
      See the [local record](tmp/tasks/dev/vscode-extension-repair-2026-11-14/README.md).

- [ ] Resolve the GitHub extension branch lookup warning with a GitLab upstream. The mirror
      pull request list works, but review and Copilot PR branch checks still select GitLab.
      Find a supported extension fix that preserves GitLab upstream and both push URLs. Keep
      this separate from the repaired editor paths. See the
      [diagnosis](tmp/tasks/dev/vscode-extension-repair-2026-11-14/README.md).

- [x] Verify the moved checkout and repair local development paths. Both Python environments,
      direnv, Git helpers and all seven linked worktrees pass. Create the local group workspace
      and restore 19 pinned tabs in order. Lint, frontend build and all test targets pass. See
      the [audit](tmp/tasks/dev/checkout-move-2026-11-14/audit.json).

## Deferred

- [/] SKIP: Exclusive writer and recovery activation evidence remain unqualified. Qualify
  direct-ODM recovery activation after the historical catalog reconciliation.
