# IHV - TODO Tasklist

## Pending

### Urgent

- [/] WAIT: Physical inspection and a reference comparison are needed. Investigate PurpleAir
  A/B particulate disagreement. The 324 checked live samples match all four public PM2.5
  estimate fields exactly. Channel B was downgraded in five October 17 observations, with
  confidence of 16 to 18 percent. On-device and cloud values also disagree. Correction and
  installation-condition validation require physical inspection and a reference comparison.
  Keep both channels and estimate variants separate. Local agreement limits and figures are
  retained without Google report edits. See the
  [diagnosis](tmp/tasks/sensors/purpleair-channel-agreement-2026-11-12/README.md).

- [/] WAIT: Four local configuration readbacks and one-unit bench qualification are needed.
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

- [x] Diagnose and recover the three PurpleAir report gaps. Restore 582 original live
      observations from ThingsBoard and 36 marked ten-minute cloud averages. Primary and
      standby each match all 14,580 expected field values. All fifteen public channels match
      all 618 source observations and regain all 58 empty hourly bins. Preserve original
      values, averaging provenance and Google reports. Track uptime units and durable sink
      diagnostics separately. See the
      [recovery](tmp/tasks/sensors/purpleair-gap-2026-11-11/README.md).

- [x] Resolve B North's matric-potential framing omissions during peak November wetting. Both
      API replicas run the reviewed framing repair. Each matric field matches all 47,133
      retained observations and quality flags, restoring 205 B North rows while preserving all
      46,928 original values. The wetting window regains 194 rows and 17 clock-hour bins. Local
      wetting comparisons pass. Preserve calibration uncertainty, incomplete-temperature
      exclusions and Google reports. See the
      [qualification](tmp/tasks/sensors/matric-cr-framing-2026-11-11/README.md).

- [/] WAIT: Local logger command, cut and timing readbacks are needed. Diagnose incomplete
  matric-temperature responses and recover only supported values. Scheduled radio bodies remain
  limited to ten or eleven bytes. A nonpersistent LoRaWAN test identifies B North as TEROS22
  firmware 1.00 and returns a complete 17.4-degree temperature with verified legacy and CRC6
  checksums. The documented LoRaWAN interface cannot dump saved command, DATACUT and timing
  settings. Obtain those settings through a supported local or separate diagnostic path before
  a one-unit capture repair. Leave unrecoverable temperatures missing and preserve quality
  flags. See the [remote proof](tmp/tasks/sensors/teros22-lora-probe-2026-11-11/README.md) and
  [wire review](tmp/tasks/sensors/teros22-decoder-review-2026-11-11/README.md).

- [x] Fix and verify the public API's ATMOS escaped-line-ending decoder. Both replicas run the
      strict repair. All 16 weather fields match 120,025 retained raw observations each,
      including all 44,998 restored observations per field. Original values remain unchanged.
      The user limits this task to API confirmation and requests no Google Doc report edits.
      Report refresh is outside this task's completion claim. See the
      [API verification](tmp/tasks/sensors/atmos-framing-2026-11-11/README.md).

- [/] WAIT: Dated field, irrigation, calibration and installation records are needed. Explain
  the simultaneous soil-moisture steps around October 31 at 23:00 Pacific. All 176 checked live
  packets and 1,059 soil values match the source and public export. Corrected rain totals 3.825
  mm and overlaps the mixed-direction changes. The next rain also overlaps the 72-hour
  comparison window. Physical attribution and correction require dated field, irrigation,
  calibration and installed-configuration records. Preserve soil values, withheld history and
  Google reports. See the [diagnosis](tmp/tasks/sensors/soil-step-2026-11-12/README.md).

- [/] WAIT: Fresh NFC reads and colocated reference measurements are needed. Investigate
  persistent CO2 offsets before interpreting slope effects. All 223 checked packets, including
  all eight minima, match independent payload decoding and public values. P remains -103 ppm
  across 1,005 paired hours. August NFC records do not establish November settings or
  calibration history. Exposure validation and supported correction require fresh NFC reads and
  a colocated reference comparison for P, B North and F. Preserve original values and Google
  reports. See the [diagnosis](tmp/tasks/sensors/co2-offset-2026-11-12/README.md).

- [/] WAIT: Exact installed-timer readbacks are needed. Diagnose unequal report counts hidden
  by nearly complete hourly coverage. Add shared observation-count tables to both report paths
  and preserve existing values and quality exclusions. All 17,911 selected public values match
  retained archive reports. All three sink ledgers are complete for that cohort. Frame counters
  contain 6,199 unobserved positions. Fresh gateway controls and dated received-frame
  exceptions prevent a universal RF-loss claim. Exact installed-timer readback and unique
  RF-versus-forwarding attribution remain unverified. No supported setting change is
  identified. Retain count and sampling-sensitivity evidence without Google report edits. See
  the [implementation and diagnosis](tmp/tasks/sensors/report-counts-2026-11-12/README.md).

### Priority

- [x] Verify and correct PurpleAir historical uptime units before replaying counters. History
      preserves seconds while the verified live-minute conversion remains unchanged. Source
      controls cover ten-minute, hourly and daily history. The immutable native image restores
      exactly 36 held uptime fields. All three stores match those counters and preserve every
      original field in the interval. Full tests, types and both reviews pass. Preserve
      collector settings and Google reports. Audit older stored counters separately below. See
      the [qualification](tmp/tasks/sensors/purpleair-uptime-2026-11-12/README.md).

- [x] Diagnose ThingsBoard remote-JavaScript timeouts and qualify reliable historical
      ingestion. Retained logs and the live graph show the pre-storage JavaScript gate. The
      exact timeout cause remains unproven. Qualify the existing canonical telemetry API
      through native three-record and full 500-record controls. All original fields and current
      latest readings match. No services, rules, credentials or deadlines change. Retain the
      failed preflight and original delivery failures. Both reviews and all 39 controls pass.
      See the [qualification](tmp/tasks/sensors/thingsboard-js-delivery-2026-11-12/README.md).

- [x] Refresh canonical replay guards after native Pod readiness. Create the fresh proof after
      the exact Pod reports readiness. Repeat all three store checks and latest-value checks,
      then revalidate the running Pod before credential handoff. Preserve every original
      deadline. Pass 54 controls, both reviews and a native private-socket preflight. The
      native control corrects three counters in each writable sink. All three stores preserve
      every other field and current latest readings. Retain the original failed Job without
      replay. See the
      [qualification](tmp/tasks/sensors/canonical-ready-guard-2026-11-12/README.md).

- [x] Audit and correct pre-existing PurpleAir historical uptime counters from supported source
      values. All 12,983 counters match original API seconds in all three stores. Preserve
      every original timestamp, averaging interval and other field value. The final audit
      verifies 675,116 other field values, the typed global inventory, all 612 original
      live-tail values and latest readings. Actual native Job and Pod settings match. Keep the
      original partial-delivery failures and transient login failures without a cause claim.
      Collector settings and Google reports remain unchanged. See the
      [complete qualification](tmp/tasks/sensors/purpleair-legacy-uptime-2026-11-12/canonical-ready-resume/README.md).

- [x] Add durable per-sink PurpleAir collection diagnostics before failed Pods expire. Retain
      source hashes, execution identities, request timing and independent sink outcomes. Keep
      accepted submissions distinct from verified delivery. The native failed-sink control and
      independent S3 bundle read pass. A natural scheduled success matches all original fields
      in three stores. All focused controls, full tests, types and both reviews pass. Preserve
      cadence, deadlines, retries, resources and credentials. Keep historical outage and
      JavaScript timeout causes unproven. Google reports remain unchanged. See the
      [qualification](tmp/tasks/sensors/purpleair-diagnostics-2026-11-12/README.md).


- [x] Handle entirely missing report metadata under warning-strict CSV analysis. Normalize the
      three text metadata columns before their existing fallbacks. Both regressions, all ten
      reporting tests and the 2,950,393-row analysis pass with warnings as errors. Preserve
      source rows, numerical values and quality exclusions. Plots and tables pass. See the
      [repair record](tmp/tasks/sensors/report-metadata-types-2026-11-11/README.md).

- [x] Investigate and fix Central alert-audit backup staleness. Exclude the failing runtime
      node only from Central backups. The corrected-template recovery completes at 14:04:36
      Pacific. Independent reads verify its private archive and receipt. The controller clears
      the stale active reference, and fresh metrics confirm zero active Jobs and no stale
      alert. Preserve the original Pod and complete expired-Job evidence. See the
      [recovery](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md).

- [x] Verify the next natural Central alert-audit backup after November 11 at 14:21 Pacific.
      The scheduled Job completes at 14:21:22 with exit zero on an allowed node. Independent
      exact-version reads verify its private 305,110-byte archive and receipt. Controller and
      Prometheus success times match. The active count is zero and the stale alert is absent.
      Keep placement and backup policy unchanged. See the
      [verification](tmp/tasks/storage/alert-audit-central-natural-2026-11-11/README.md).

- [x] Keep `gp-argo.usd.edu` excluded from Central backups and remove node administration from
      our queue. Natural backup and private readback checks pass. No affected tenant workload
      remains blocked. Node repair belongs to cluster support. Add a concise support item under
      Urgent only when a current tenant blocker remains. See the
      [scope decision](k8s/monitoring/incidents/2026-11-11-alert-audit-central-recovery.md).

- [x] Check stack health and audit alerts. Complete the November 11 tenant audit. Retain active
      faults and separate recovery requirements. See the
      [audit record](tmp/ihv-health-evidence/audit-2026-11-11/README.md).

- [x] Diagnose the failed Studio checksum audit from November 8. Both S3 roots fail before
      content comparison with `is a file not a directory`. Current root controls pass. The
      historical server response remains unknown. Preserve the failed audit and recovery gates.
      See the [diagnosis](tmp/tasks/storage/checksum-diagnosis-2026-11-11/README.md).

- [/] WAIT: The existing checksum audit and authenticated watchdog must pass. Make
  checksum-audit S3 roots explicit directories and qualify the installed audit. Reproduce
  root-file classification with native rclone. Preserve copy mode, filters, delete guards and
  audit thresholds. Keep installation and full content proof separate. See the
  [diagnosis](tmp/tasks/storage/checksum-diagnosis-2026-11-11/README.md). The existing audit
  process is live and advancing. Wait for both terminal content reports and the authenticated
  watchdog. Do not restart it or weaken these gates.

- [x] Restore East coordinated CVAT backup freshness after checking missing failure evidence.
      The guarded retry completes at 09:40 Pacific on November 11. Exact-version East bundle
      and receipt readbacks pass. Both custom alerts clear. All 140 controller and claim
      specifications remain unchanged. No original failure bundle exists in the checked archive
      prefixes. Keep its cause unproven. See the
      [recovery record](tmp/tasks/storage/cvat-east-backup-2026-11-11/README.md).

- [x] Add durable failure logging to coordinated CVAT backups before Pod garbage collection.
      Activate the shared token-free command capture after 56 focused checks, the full gate and
      a private native failure control pass. Preserve all seven live producer files and the
      other 139 controller and claim specifications. See the
      [logging record](tmp/tasks/storage/cvat-backup-failure-logging-2026-11-11/README.md).

- [x] Verify the first natural coordinated CVAT backup with durable failure logging. The
      November 11 at 22:47 Pacific schedule completes at 22:52:17 with exit zero and no
      restart. Independent exact-version reads verify both private receipts and the encrypted
      bundle. The qualified logging package is active. Fresh controller and Prometheus success
      times match, and no custom backup alert is active. Keep application restore separate. See
      the [natural result](tmp/tasks/storage/cvat-natural-2026-11-11/README.md).

- [x] Exclude Haosu-15 only from coordinated CVAT backups and retire node diagnosis. The
      guarded placement update and live review-input delta pass. No current affected tenant
      workload remains blocked, so no Urgent support item is needed. Preserve the unexplained
      control timeout, passing alternate control, all existing review dates and other scopes.
      The full local gate and both reviews pass. Verify the next natural backup separately. See
      the [placement record](tmp/tasks/storage/cvat-backup-haosu-scope-2026-11-11/README.md).

- [/] SKIP: Physical shutdown proof requires the node owner. Inspect the old terminating
  ThingsBoard gateway Pod and confirm its shutdown state. Two replacement Pods are Ready.
  Preserve the old Pod until fresh tenant evidence supports a guarded disposition. See the
  [audit record](tmp/ihv-health-evidence/audit-2026-11-11/README.md). Physical shutdown remains
  unknown and requires node-owner evidence. Node administration is outside user scope. Both
  tenant replacements are Ready. Preserve the old Pod and escalate only a current tenant
  blocker.

- [x] Verify the public Alertmanager health route and the Studio external monitor
      configuration. Confirm public HTTP 404 and the missing URL override. All three
      Alertmanager process scrapes pass. Preserve the distinction between public reachability
      and service health. See the
      [verification](tmp/tasks/k8s/alertmanager-route-2026-11-11/README.md).

- [x] Restore a verified tenant-accessible external Alertmanager health probe. Validate
      matching ready and process inventories with fresh public Prometheus samples. Preserve
      explicit HTTP overrides and reject unrelated HTTP 200 responses. Five natural Studio runs
      pass all five checks. The existing confirmation policy clears the failure state. Keep
      direct API reachability and delivery proof separate. See the
      [probe record](tmp/tasks/k8s/alertmanager-health-probe-2026-11-11/README.md).

- [x] Review retained failed Jobs and recurring probe or transport failures from November 11.
      Complete the bounded 26-Job review. All 23 remaining cohort Jobs have a later schedule
      success. Retain observed DNS, timeout, connection and checksum signatures. Keep missing
      or unclassified causes open. Preserve direct-ODM holds and resource settings. See the
      [failure review](tmp/tasks/k8s/retained-failure-review-2026-11-11/README.md).

- [x] Inspect missing monitoring diagnostics and classify the short East audit-backup response.
      Confirm a runtime log-retrieval error rather than application output. Inspect twelve
      exact failed templates and eight additional empty archive prefixes. Recover no historical
      diagnostic. Keep original causes unknown and logging gaps separate. See the
      [availability check](tmp/tasks/k8s/missing-failure-evidence-2026-11-11/README.md).

- [x] Add bounded durable failure diagnostics to the five direct monitoring owners. Activate
      the immutable Python package after 73 focused checks, the full local gate and five native
      controls pass. Independent reads verify all twenty private artifact versions. Preserve
      original application commands, images, deadlines, resources, roles and alert policy. The
      archive Secret mirrors three existing keys without rotation. See the
      [qualification](tmp/tasks/k8s/direct-monitoring-failure-diagnostics-2026-11-11/README.md).

- [x] Verify natural CVAT TLS and Weather.gov runs after logging activation. The first weather
      run completes at 20:16:59 Pacific and reports 130 records written. Historical metrics
      confirm the first TLS success at 20:01:07. Its original Job is no longer retained. Later
      TLS Pods bind the qualified package and exit zero without restarts. Preserve this
      evidence boundary and keep weather source/live reconciliation separate. See the
      [verification](tmp/tasks/k8s/direct-monitoring-natural-2026-11-11/README.md).

- [x] Qualify the Weather.gov live and source image/module release pairs. Native imports show
      that the live digest supports dashboard.thingsboard while the checked-in digest supports
      sensors.thingsboard. Each selected CLI starts through the logging wrapper. Add a
      regression guard that rejects crossed pairs and unqualified images. Preserve the working
      collector, image pins, arguments, schedules and credentials. Future promotion still
      requires normal application qualification. See the
      [contract record](tmp/tasks/sensors/weather-image-contract-2026-11-11/README.md).

- [x] Qualify durable failure capture for the free-space check. Reproduce a current Pod API
      denial before upload. Activate command-log capture through two immutable helper overlays.
      Native failure preserves exit 23, and independent reads verify all four private artifact
      versions. Preserve the threshold, source mount, images, deadline, roles and alerts. See
      the [qualification](tmp/tasks/k8s/free-space-failure-capture-2026-11-11/README.md).

- [x] Diagnose recurring CVAT server and Kafka broker 2 probe timeouts. The current Pods are
      Ready with zero restarts. The replacement CVAT Pod retains a few probe timeouts. The
      cause remains undetermined. Add a bounded read-only timeline command with aligned probe,
      resource, readiness and database signals. All ten live queries, 14 focused tests, types
      and both reviews pass. Missing telemetry remains explicit. Preserve probe deadlines,
      database cache, requests and limits. No workload repair or continuous observation is
      claimed. See the
      [diagnosis and capture](tmp/tasks/k8s/probe-diagnostics-2026-11-12/README.md).

- [x] Verify missing CVAT database diagnostic metrics. Fix stale diagnostic Pod-name selectors
      by selecting the existing regional metrics Services. Both replicas return all 244
      expected error and recovery samples. Their exporters report zero errors and recovery mode
      enabled. The primary has no PostgreSQL exporter, so absent `pg_up` is expected. Pass the
      real Prometheus regression, all 14 focused tests, types and both reviews. Preserve
      workloads, database cache, credentials and probes. Timeout causes remain undetermined.
      See the [verification](tmp/tasks/k8s/cvat-database-metrics-2026-11-12/README.md).

- [x] Bind immutable code names to their published source bytes. Preserve stable hashes and
      deployment policy. All 56 focused checks and the full ten-slice gate pass. Both reviews
      have no findings. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice10-code-configmap/verification.json)
      and [full receipt](tmp/tasks/dev/simplify-2026-11-06/checkpoint10/verification.json).

- [x] Separate CVAT archive and publication ownership. Preserve capture, restore, encryption,
      readback, private receipts and retention. Test regional commands from their projected
      code without contacting services. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice09-backup-publication/verification.json).

- [x] Own Redis protocol across CVAT recovery and autoscaling. Preserve command and reply
      behavior, queue policy and native packaging. Verify both packaged entrypoints without
      contacting services. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice08-redis/verification.json).

- [x] Own complete sensor event projection through persistence. Preserve live payload
      precedence, exact timestamps, JSON adaptation and transaction order. Share raw and bulk
      row projection. All 71 focused checks pass. Both reviews have no remaining findings. See
      the [slice record](tmp/tasks/dev/simplify-2026-11-06/slice07-events/verification.json).

- [x] Reuse prepared image contexts for review publication. Preserve context contents, operator
      builds, archive ownership and native publication guards. Run focused checks across all
      builders. All 181 focused checks pass. Both reviews have no findings. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice06-prepared-context/verification.json).

- [x] Qualify the full checkpoint with unchanged Make command boundaries. Keep existing scope
      assertions and use environment options for test artifact directories. Rerun the same full
      gate. See the
      [failure record](tmp/tasks/dev/simplify-2026-11-06/checkpoint05/verification.json).

- [x] Correct PDF extraction and parent-selection documentation. Preserve executable code,
      parser bounds and publication order. Run the required five-slice full checkpoint. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice05-pdf-docs/verification.json).

- [/] WAIT: The user must explicitly resume this paused series. Complete the substantial
  simplify and docs series. Paused at user request after ten committed slices and the full
  checkpoint. Resume only when requested. Continue to 25 slices or confirmed candidate
  exhaustion. Preserve behavior and unrelated work. Commit each focused-validated slice. Run
  the full gate after each five slices and at completion. See the
  [series record](tmp/tasks/dev/simplify-2026-11-06/series.json).

  - Review the duplicated Cc response-shape guard in public and notebook quality consumers.
    Preserve cross-consumer regressions. This nonblocking framing-review candidate belongs to
    this series. See the
    [review](tmp/tasks/sensors/matric-cr-framing-2026-11-11/review/results.json).

- [/] SKIP: The canonical repository is outside this task and must remain unchanged. Sync and
  validate the reviewed Sage base image and fix README status before publication. The November
  12 read-only check confirms Python 3.12 and a README prepared-version claim of 0.2.4, while
  the release record names 0.2.5. This task explicitly requires the standalone repository to
  remain unchanged. Make and qualify the repair in its canonical repository before publication.
  No source, image or deployment changes occur. See the
  [scope check](tmp/tasks/dev/sage-scope-2026-11-12/README.md).

- [x] Retire superseded in-tree Sage application artifacts. Keep the integration guide and
      canonical repository unchanged. Remove obsolete publication paths and exclusive tests.
      See the [slice record](tmp/tasks/dev/simplify-2026-11-06/slice04-sage/verification.json).

- [x] Separate sensor history transport and aggregation. Share validation and preserve
      pagination, cancellation, caching, precision, gaps and chart contracts. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice03-history/verification.json).

- [x] Centralize complete set GPS evidence and provenance policy. Preserve date scope, point
      order, inferred source labels and direct altitude preference. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice02-gps/verification.json).

- [x] Bind shared media inspection readers across report flows. Preserve loader defaults,
      single-file and batch selection, cache order and output contracts. Run focused checks for
      each slice and full checks after each five slices. See the
      [slice record](tmp/tasks/dev/simplify-2026-11-06/slice01-readers/verification.json).

- [x] Resolve all high and moderate root documentation-tool npm findings. Update Markdownlint
      and CLI2, align the patched core and regenerate the validated lockfile. Clean
      installation, dependency-tree checks, all 165 Markdown files and the full repository gate
      pass. Preserve the existing lint policy and Prettier version. Four low package entries
      remain through one upstream KaTeX advisory. See the
      [dependency record](tmp/tasks/dev/npm-audit-2026-11-11/README.md).

- [/] SKIP: The upstream math extension does not support fixed KaTeX 0.18.2. Resolve the
  remaining low KaTeX advisory through a supported math-extension update. Upgrade CLI2 to
  0.24.1 and remove the obsolete core override. Clean installation, all 168 Markdown files and
  the full gate pass with 6,468 main tests, nine expected skips and 152 Dagster tests. The
  latest math extension still requires KaTeX ^0.16.0, while the fix requires 0.18.2. Preserve
  lint behavior and avoid forced overrides or legacy-tool downgrades. Recheck when upstream
  supports the fixed KaTeX range. See the
  [upstream check](tmp/tasks/dev/katex-upstream-2026-11-12/README.md).

- [x] Align public matric decoding and source-quality provenance before replacing CSV
      checkpoint inputs. The permanent API fix and fresh rerun pass verification. Keep existing
      runs and missing labels unchanged. See the
      [verified result](tmp/tasks/sensors/public-matric-permanent-2026-11-06/REPORT.md).

- [x] Record exceeded test timeouts as inconclusive and continue the suite. Keep deadlines and
      semantic failures. Verify serial and two-worker reporting before resuming the public
      matric rollout. See the
      [policy record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/timeout-policy/verification.json).

- [x] Close the full-gate Map boundary Node timeout as unreproduced. Both geometry cases pass
      unchanged within the original 15-second child limit. Keep the cause unknown and the
      separate process-stall task open. Keep both geometry cases and the full gate. See the
      [diagnostic record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/boundary-timeout/verification.json).

- [x] Isolate Mypy caches by runtime and interpreter, then qualify the installed GIS bindings.
      Keep all maintained sources and native type checks. See the
      [repair record](tmp/tasks/sensors/public-matric-permanent-2026-11-06/gdal-gate/verification.json).

- [x] Qualify local macOS cold font and notebook startup with empty private caches. The
      original 60-second checks pass for the minimal import and both saved/current notebooks.
      All 11 output tables match under the existing comparison rules. The historical timeout
      does not reproduce. Its cause remains unknown. No runtime repair is claimed. See the
      [cold-start record](tmp/tasks/dev/cold-font-current-2026-11-11/README.md).

- [x] Qualify the mounted report-readback bundle in the distinct native East preflight. The
      original five-minute Job succeeds. Verify all 70,221 selected names, one current report,
      ten natural older versions and all three private proof versions. The West request is
      blocked before transmission. Preserve the original indexed-copy UID and all 71
      batch-receipt gates before full use. See the
      [native record](tmp/tasks/storage/report-readback-native-2026-11-11/README.md).

- [x] Resolve seven inherited explicit Mypy diagnostics in the exact source-selection tests.
      Add explicit non-null and dictionary shape assertions. The unchanged five-file Mypy scope
      and all 30 original runtime tests pass. Keep test coverage and root validation scope
      intact. See the [type record](tmp/tasks/dev/source-selection-types-2026-11-11/README.md).

- [/] WAIT: The checksum audit, backlog clearance and authenticated watchdog must pass. Clear
  the Studio archive delivery backlog and verify delivery by sink. On November 11 at 08:18
  Pacific, each sink has 635,611 delivered rows and one newly queued row without a recorded
  error. The authenticated watchdog is fresh and fails only `checksum-audit`. Observe the
  existing worker without another restart, manual replay or setting change. Preserve receipts,
  payloads and history. Require backlog clearance and a healthy watchdog before completion. See
  the [current audit](tmp/ihv-health-evidence/audit-2026-11-11/README.md) and
  [recovery record](tmp/tasks/sensors/archive-backlog-2026-11-03/README.md).

- [/] SKIP: Node-path qualification is outside the tenant scope. Review the 52 overdue node
  exclusions and verify the weekly review schedule. The schedule is active. The approved Kafka
  control reproduces its five-second body-read timeout. Preserve the failed Job and evidence.
  Retain all exclusions and dates. Continue controls for the other original workload paths. The
  approved PostGIS write and reopen controls pass within their original deadlines. Only
  successful owned control resources are removed after evidence capture. Keep production state,
  exclusions and dates unchanged. See the
  [native result](tmp/tasks/k8s/node-review-2026-11-03/resume-01/README.md) and
  [PostGIS result](tmp/tasks/k8s/node-review-2026-11-03/postgis-control/resume-01/README.md).
  Original node paths remain unqualified. Retain all exclusions and dates under the user scope
  decision. Do not perform node administration or reset deadlines. Report a specific tenant
  blocker to support only if one is observed.

- [/] WAIT: The next authorized recovery boundary is needed. Recheck the 14 retained scratch
  attachment warnings at the next authorized recovery boundary. Require fresh tenant-visible
  evidence and a healthy alert evaluation before claiming clearance. Preserve the scratch claim
  and recovery hold. Do not create a consumer or delete CSI objects to silence the warnings.
  Retain the bounded Pod-list access failure until a complete consumer read succeeds. See the
  [follow-up record](tmp/ihv-health-evidence/scratch-attachments-2026-11-04/recheck-2218/summary.json).

- [/] SKIP: No current recurrence or causal evidence supports a repair. Diagnose reproduced
  local process-execution stalls affecting short shell checks. The latest scene case passes
  unchanged after its aggregate timeout. The bounded sampler reaches its four-second limit and
  writes no stack file. Capture a bounded stack on a concrete recurrence. Preserve fixture
  deadlines, two workers, warning failures and unrelated user processes. The cause remains
  unknown. See the [latest record](tmp/tasks/dev/process-stall-stack-2026-11-03/README.md). No
  current recurrence or causal evidence supports a repair. Keep the owned conditional observer
  and original deadlines for a future recurrence. Do not repeat timing probes solely to chase
  the historical error.

### Maintenance

- [x] Characterize PDF constructor `TypeError` retries and retire obsolete compatibility.
      Verify real malformed and healthy PDFs at pypdf 6.16.1 and installed 6.21.2. Preserve
      reader error types and messages, metadata, page text and bounded per-page fallback.
      Remove the duplicate parse after an internal constructor error. All 30 focused
      extraction, caller and entrypoint tests pass at each version. Real CLI extraction, scoped
      types, lint and both reviews pass. No dependency or production image changes. See the
      [qualification](tmp/tasks/dev/pdf-constructor-floor-2026-11-12/README.md).

## Deferred

- [/] SKIP: Exclusive writer and recovery activation evidence remain unqualified. Qualify
  direct-ODM recovery activation after the historical catalog reconciliation.
