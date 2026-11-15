# IHV - TODO Tasklist

## Pending

### Urgent

- [x] Move ihv-cenic/ihv/coder to a standalone repo ihv-cenic/coder. Preserve its history,
      operator settings and stopped runtime. Verify standalone tests and delegated root
      commands. See the [qualification](tmp/tasks/dev/extract-coder-2026-11-14/README.md).

- [x] Move ihv-cenic/ihv/mcp to a standalone repo ihv-cenic/mcp. Preserve its filtered history,
      ignored local state and live workloads. Keep retrieval sources, tests and image recipes
      with their owner. Declare shared IHV dependencies in local imports and image contexts.
      Update both workspace paths. Track the later container-layout migration in
      [MCP tasks](../mcp/TODO.md). See the
      [qualification](tmp/tasks/dev/extract-mcp-2026-11-14/README.md).

- [x] Restore the Capture Sources textbox filter and add block and capture-date filtering.
      Normalize case, spaces and path separators. Retain filter selections through refresh.
      Verify exact public assets and browser behavior after the frontend rollout. See the
      [qualification](tmp/tasks/map/sources-filter-2026-11-14/README.md).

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
      exclusions, dormant-device scope and Google reports. Separate historical matric source
      capture is now complete. Calibration and framing exclusions remain. The existing rainfall
      analysis is unchanged. See the
      [comparison](tmp/tasks/sensors/rain-recurrence-2026-11-12/README.md).

- [x] Capture complete historical matric source responses with full source-tag identity. Save
      all 125 windows and 757,142 source rows without deduplication. Retain four collisions
      under the simpler public identity. Both decoded fields have 750,761 readings. Verify all
      250 file hashes, source provenance and interval coverage. Keep unit and calibration
      exclusions. A 6,371-row framing-sensitive cohort remains with TEROS22 qualification.
      Source values, parser rules and Google reports are unchanged. See the
      [source export](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md).

- [/] SKIP: Local logger command, cut and timing readbacks are needed. Diagnose incomplete
  matric-temperature responses and recover only supported values. Scheduled radio bodies remain
  limited to ten or eleven bytes. A nonpersistent LoRaWAN test identifies B North as TEROS22
  firmware 1.00 and returns a complete 17.4-degree temperature with verified legacy and CRC6
  checksums. The documented LoRaWAN interface cannot dump saved command, DATACUT and timing
  settings. Obtain those settings through a supported local or separate diagnostic path before
  a one-unit capture repair. Leave unrecoverable temperatures missing and preserve quality
  flags. Qualify the 6,371-row source-framing cohort before changing parser rules or
  interpreting those values. See the
  [source control](tmp/tasks/dev/four-blockers-2026-11-15/matric-report.md),
  [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md) and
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

- [x] Add bounded diagnostics for public gallery delivery failures. Capture independent page,
      script, proxied manifest and direct-origin results without source bodies. Preserve HTTP
      status, MIME type, latency, byte count and hashes. Keep gallery rollout and upstream
      repair separate from diagnostic qualification.

3DGS tasks are tracked in [splat/TODO.md](splat/TODO.md).

- [x] Extend the shared node exclusion registry with process and capability scope. Retain each
      exclusion's reason, evidence, review date and affected workload. Distinguish transient
      node faults from runtime or process incompatibilities, such as CUDA driver, GPU
      architecture, storage or network requirements. A node excluded for one process must
      remain eligible for other supported processes. Reuse the existing workload profiles and
      apply the richer policy to discovery, preflight and worker placement. Test that unrelated
      processes remain eligible and that confirmed faults still block affected jobs. See the
      [qualification](tmp/tasks/k8s/process-node-policy-2026-11-14/README.md).

- [/] SKIP: Central deployment identity and escaped stored-value access remain unavailable.
  Match the actual backend, database and parser before activating the prepared CSV adapter. The
  pinned-source candidate passes all 54 upstream and regression tests plus the full race run. A
  native nine-value Flux fixture preserves string bytes, native types, metadata and nanosecond
  timestamps through the real Go client. Require exact central source-record comparisons and
  deployed readback. Preserve source text and local values. See the
  [adapter qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md).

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

- [/] Diagnose recurring HTTP/2 goals-stream errors. The qualified diagnostic image is active
  with one verified native runtime and the original rollout strategy restored. Reader, parser,
  retry behavior, deadlines, rule settings and credentials are preserved. Eleven captured
  `http2.StreamError` failures occur near 60 seconds, each after one accepted 882-byte event.
  Capture the protocol error code and compare endpoint behavior before choosing a repair.
  Initial event acceptance does not prove continuous goal delivery. See the
  [activation and fresh audit](tmp/tasks/dev/skip-wait-audit-2026-11-15-r2/README.md) and
  [source qualification](tmp/tasks/dev/scheduler-reader-diagnostics-2026-11-15/README.md).

- [/] SKIP: The Pacific scratch filesystem fails to mount read-only. A fresh inspection Pod
  attaches the volume, but CSI MountDevice returns DeadlineExceeded and an existing-operation
  error. The inspection code never starts, so no fresh file inventory is available. The owned
  Pod is removed and the claim UID, full spec and Bound state are preserved. Keep the retained
  data and recovery hold. Reconcile the filesystem mount failure before another inspection. The
  prior three attachment warnings do not establish file contents or active use. See the
  [native mount attempt](tmp/tasks/storage/scratch-inspection-2026-11-15/README.md) and
  [earlier warning recheck](tmp/tasks/dev/four-blockers-2026-11-15/scratch-report.md).

### Maintenance

- [x] Repair VS Code extension configuration after the checkout move. Verify Ruff, Pylance,
      environment Mypy, both Python selections and Copilot storage after reload. Restore the
      GitHub mirror pull request list while preserving GitLab upstream and all 19 pinned tabs.
      See the [local record](tmp/tasks/dev/vscode-extension-repair-2026-11-14/README.md).

- [/] SKIP: No supported extension setting redirects branch checks while retaining the GitLab
  upstream. Resolve the GitHub extension branch lookup warning with a GitLab upstream. The
  mirror pull request list works, but review and Copilot PR branch checks still select GitLab.
  Find a supported extension fix that preserves GitLab upstream and both push URLs. Keep this
  separate from the repaired editor paths. See the
  [diagnosis](tmp/tasks/dev/vscode-extension-repair-2026-11-14/README.md) and
  [current disposition](tmp/tasks/dev/github-branch-warning-2026-11-14/README.md).

- [x] Verify the moved checkout and repair local development paths. Both Python environments,
      direnv, Git helpers and all seven linked worktrees pass. Create the local group workspace
      and restore 19 pinned tabs in order. Lint, frontend build and all test targets pass. See
      the [audit](tmp/tasks/dev/checkout-move-2026-11-14/audit.json).

## Deferred

- [/] SKIP: A selected recovery journal and native activation proof remain unqualified. Qualify
  direct-ODM recovery after historical catalog reconciliation. No matching Job or scratch
  consumer is active. Select a digest-bound journal and verify native bytes, geometry, coverage
  and exclusive publication before activation. Preserve the recovery hold. Follow the
  [maintained recovery owner](ingestion/README.md#publish-verified-recovery-cogs) and
  [fresh audit](tmp/tasks/dev/skip-wait-audit-2026-11-15-r2/README.md).
