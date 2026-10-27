<!-- working-on: Qualify direct-ODM recovery activation after the historical catalog reconciliation. -->

# IHV - TODO Tasklist

Keep reusable development tools in `dev/`. Keep task documents, logs, and historical data in
`tmp/`. Follow the [task document lifecycle](dev/TEMPORARY_FILES.md#task-documents).

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

## Pending Tasks

### Priority Tasks

- [x] Repair production sorter, storage-health and Dagster-health Job failures. The obsolete
      runtime copy path is repaired on all ten affected CronJobs. Both production retry Jobs
      complete. Storage has 2,487.29 GB available against the unchanged 500 GB threshold. The
      sorter reuses all 99 unchanged sets and uploads all three report objects. Independent S3
      metadata reads confirm fresh objects. The unchanged Dagster health schedule succeeds
      after the isolated node connectivity failure. See the
      [repair record](tmp/tasks/k8s/runtime-init-repair-2026-10-26/README.md).

- [x] Repair the blocked CVAT import-worker autoscaler schedule. Remove only the exact stale
      Pod record after its projected API token revocation period. Retain the old Job, now
      terminal. The next natural scheduled Job completes at 18:32 UTC with no queued or active
      imports and no scale change. Keep the existing application, schedule, deadline and node
      policy. The underlying node startup cause remains unproven. Server dry-run and both
      reviews pass. See the
      [recovery record](tmp/tasks/k8s/cvat-autoscaler-recovery-2026-10-26/README.md).

### Maintenance Tasks

- [x] Qualify repair of Studio's malformed `com.ihv.s3-mount.plist`. The file at
      `/Users/ihv/Library/LaunchAgents/com.ihv.s3-mount.plist` fails XML parsing at line 15,
      column 31. Preserve its hash and capture the loaded launchd definition and current mount
      before preparing a repair from the maintained template. Do not change the live file or
      mount without authorization. See the
      [parse receipt](tmp/tasks/dev/compatibility-retirement-2026-10-23/continuation-02/evidence/studio-consumers.json).

- [x] Install the qualified Studio S3 mount plist after separate authorization. Installed on
      October 26 after the user's approval and fresh file, metadata, wrapper and runtime
      checks. Independent readback passes host plist validation and matches the complete
      configuration hash. The verified original backup remains on Studio. Preserve the wrapper
      bytes and existing KeepAlive boolean. The job remains unloaded and the mount remains
      absent. Qualify any future job load separately. See the
      [installation record](tmp/tasks/storage/studio-plist-install-2026-10-26/README.md).

### Cleanup and Recovery

### Deferred Tasks

- [/] Qualify direct-ODM recovery activation after the historical catalog reconciliation.
  Deferred at the user's request on October 25. The H4 source was captured on December
  16, 2025. Skip its conversion and dependent recovery activation during this closeout. Keep
  separate 2026 processing work in scope. The approved revised trial was cancelled. Its exact
  Job and owned Pod are absent. Retain the bounded logs and all recovery holds. See the
  [cancellation record](tmp/tasks/dev/todo-closeout-2026-10-25/h4-strip-native-r2/README.md).

  Preserve the original 45-candidate approval and 142-file snapshot. Resolve the
  [H4 validity and completion hold](tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md) through the
  existing [Map recovery task](map/TODO.md). Qualify a separate recovery manifest against
  explicit product identities, audit-backed aliases, distinct alternate products, and retired
  views. Require negative checks for missing, wrong-source, draft, ambiguous, and retired
  products. Keep the original restore verifier strict. Prove exclusive worker ownership before
  any activation. Do not reactivate the historical approval or infer H4 completion from its
  public object. See the
  [reconciliation record](tmp/tasks/storage/recovery/odm-catalog-reconciliation-2026-10-07.md).
  A
  [frozen draft](tmp/tasks/dev/todo-closeout-2026-10-25/evidence/recovery-manifest.frozen-draft.json)
  now passes historical identity and seven negative controls. Activation remains false. The
  [H4 trial proposal](tmp/tasks/dev/todo-closeout-2026-10-25/h4-trial-proposal.md) separates
  process memory from file cache before another full conversion. The original preflight hash,
  processing image digest and COG options now match the retained archive. The first approved
  [synthetic native Job](tmp/tasks/dev/todo-closeout-2026-10-25/h4-native-qualification/README.md)
  passes clock and anonymous controls, then rejects a fixed total-RSS ceiling. File charging
  grows by 64 MiB while child RSS grows by 1.07 MiB. Preserve the failed logs and node
  identity. The exact Job and Pod are absent. A
  [revised payload](tmp/tasks/dev/todo-closeout-2026-10-25/h4-collector-v2/README.md) compares
  phase growth and adds the required owned-descendant cleanup control. Twenty-three offline
  controls, server dry-run and both reviews pass. The approved
  [revised native run](tmp/tasks/dev/todo-closeout-2026-10-25/h4-native-qualification-r2/README.md)
  now passes all ten control verdicts, including both COG stage sequences, synthetic base
  pixels and masks, and ordinary owned-descendant cleanup. Retain GDAL CLI 3.10.3 separately
  from Rasterio 1.5.1 with GDAL 3.12.4. The exact Job and Pod are absent. The executable strip
  trial now has fixed preparation, four COG attempts and full base comparisons. See the
  [prepared Job](tmp/tasks/dev/todo-closeout-2026-10-25/h4-strip-trial/README.md). Nineteen
  trial controls, seven observer controls and server dry-run pass. Native launch requires a
  separate approval. Its 8 GiB source budget, 12 GiB memory stop and 60-minute Job deadline
  remain fixed. The approved
  [native attempt](tmp/tasks/dev/todo-closeout-2026-10-25/h4-strip-native/README.md) verifies
  every strip base pixel, the internal mask and all 4,935 reviewed anomalies. It then stops on
  six `RASTERIO_ENV` warnings before any COG attempt. All 248 source ranges complete within the
  budget. Retain the failed verdict and exact cleanup. The
  [revised payload](tmp/tasks/dev/todo-closeout-2026-10-25/h4-strip-trial-r2/README.md)
  reproduces those six warnings through fresh synthetic preparation. It limits COG debug output
  to CLI conversions and preserves every warning and stage gate. Twenty-eight offline controls
  and server dry-run pass. Another native attempt requires separate approval. A pinned,
  read-only
  [host layout check](tmp/tasks/dev/todo-closeout-2026-10-25/h4-source-layout/README.md) uses
  32 KiB of ranges and verified S3 HTTPS. It confirms 512 by 512 blocks, DEFLATE, PIXEL
  interleave and predictor 2. Host GDAL is 3.13.3. No pixel scan or trial runs. A separate
  [source-read guard](tmp/tasks/dev/todo-closeout-2026-10-25/h4-source-budget/README.md) passes
  twenty local controls and both reviews. It pins object identity, charges ranges before reads
  and stops queued reads after failure. Its strengthened
  [admission control](tmp/tasks/dev/todo-closeout-2026-10-25/h4-atomic-control/decisions.md)
  rejects the original code without a timing window. All twenty controls and both reviews pass.
  Native source transport and pixel decoding remain unqualified in that guard-only slice. A
  [local ownership control](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-ownership-boundary/README.md)
  confirms that `submit=False` still rewrites approval and report files. Use plain file reads
  for inspection. Keep live ownership unproven. The October 25
  [live catalog check](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-live-catalog/README.md)
  now passes for all selected and alternate identities and all sixteen required audit links.
  Four related mission products remain separate, unselected references. Bound catalog
  modalities and distinct URIs separate Cd references with a shared source-set ID. Physical
  bands and raster quality remain unqualified. Fourteen negative controls and both reviews
  pass. The three read-only observations span six minutes, not one atomic snapshot. Keep the
  just-before-activation recheck, H4 and worker-ownership holds. Preserve every original input.
  The dated
  [volume inventory](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-mounter-inventory/README.md)
  finds one running writable mounter, the WebDAV service. All 616 matching Jobs report success
  with zero active Pods. The daemon and webserver remain ready. Seven projection controls and
  complete offline recomputation pass. Keep run and schedule state, source claims, destination
  writers and exclusive ownership unqualified. No live workload or recovery state changes. A
  dated
  [Dagster read](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-admission-state/README.md) now
  reports zero nonterminal runs across all six live nonterminal statuses. The direct-ODM
  schedule reports `RUNNING`. Seven local controls pass. Keep future admission, deployed guard
  and approval-file state unqualified. No schedule, worker or recovery state changes. The dated
  [deployed guard check](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-approval-guard/README.md)
  now matches seven maintained source files. A fresh container process finds the configured
  approval file present through the existing authenticated HEAD probe. All thirteen existing
  probe tests pass. No approval body is read. Keep validity, loaded scheduler state and
  exclusive ownership unqualified. Preserve the present file and all recovery state. The
  bounded
  [live approval projection](tmp/tasks/dev/todo-closeout-2026-10-25/recovery-live-approval-state/README.md)
  now matches the original approval's complete body hash and all 45 candidate IDs. Its 44
  completed states and failed H4 state remain unchanged. Nine deployed source files match.
  Seven projection controls pass. The full live body is not retained. An unchanged hash does
  not prove absence of writers. Keep all ownership and H4 holds.

  The October 26 shortest-path assessment separates new 2026 admission from historical restore.
  The active approval still contains 44 completed entries and the failed H4 entry, with no
  nonterminal direct-ODM run. Select one eligible new 2026 still-image source and build a
  separate runner approval. Preserve the original batch, H4 hold and retired views. Qualify the
  guarded schedule handoff and one full publication before expanding. Selection and activation
  remain pending. See the
  [shortest path](tmp/tasks/map/direct-odm-shortest-recovery-2026-10-26/README.md).

  Select two September 25, 2026 captures for their UgCS route matches. Recommend
  `DJI_202609251021_003` for the first Big 1 canary after full input preflight, with 443 of 455
  native MRK positions inside its route. Match `DJI_202609251314_007` to Big 4, with 241 of 248
  positions inside. Keep Big 4 outside the first processing batch pending its coverage review.
  All 24 sampled RGB headers pass source identity and nadir checks after camera clock
  correction. A targeted whole-catalog query finds no references to either capture. Both
  assignments remain under review. Keep H4 deferred. See the
  [selection record](tmp/tasks/map/direct-odm-candidate-selection-2026-10-26/README.md).

  On October 27, expand the requested September 25 batch to all five Big-route source folders.
  Keep them together across battery changes for Big 1 through Big 4. All 10,950 native headers
  pass family, nadir and clock checks. Submit one metadata-only Job for all 8,760 spectral
  images after exact source-inventory controls, 114 focused tests, server admission and both
  reviews pass. Its full-byte result remains pending. Folder 006 has mostly non-fixed RTK
  flags. Record these under the current RTK policy. Observed position conflicts still hold
  publication. Preserve the historical approval. See the
  [Big mission record](tmp/tasks/map/direct-odm-big-sets-2026-10-27/README.md).

  The first October 27 preflight stops before download on the existing Pacific scratch mount.
  Retain its Job and failure captures. A reviewed same-node revision mounts a separate 20 GiB
  West evidence claim and starts the actual source download. Keep its full-byte and metadata
  result pending. The historical approval and all existing claims remain unchanged. See the
  [storage revision](tmp/tasks/map/direct-odm-big-sets-2026-10-27/storage-r2/README.md).

  The revised native preflight now passes all 8,760 spectral files. Independently verify all
  six reports and register the five physical sources. Submit the complete Big 1–4
  reconstruction with 32 CPUs and 320 GiB memory. Its Pod starts the input download. Enable
  separate Dagster continuation every ten minutes. The first real run succeeds with the scoped
  approval. The historical approval still matches its complete checksum. Keep final
  reconstruction, geometry, valid-pixel coverage and publication pending. See the
  [activation record](tmp/tasks/map/direct-odm-big-sets-2026-10-27/processing/README.md).

- [ ] Consolidate ConfigMap name checks during the next semantic-launcher interface change. The
      route and controller each reject missing names. Preserve that failure before any affected
      control write. Keep this local to the launcher. The small duplication does not justify a
      separate shared module or a new interface change now. See the
      [review](tmp/tasks/dev/kubernetes-client-37-2026-10-24/evidence/review.md).
