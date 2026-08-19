# Map Application TODO

## MVP Checklist

- Upload and register I360 row-video captures.
- Upload and register drone RGB imagery and video.
- Upload and register drone multispectral captures.
- Upload and register sensor inventory and InfluxDB time-series references.
- View imagery on a map.
- Filter map data by time.
- Filter map data by block, device/source, and modality.
- Show sensor locations.
- Query InfluxDB readings.
- Click into a 360 POV capture.
- Find captured assets by block, date, source device, and modality.
- Confirm ingestion can sort, categorize, register, and expose newly captured data while app
  development continues.

## Suggested Milestone Order

- S3 + PostGIS/pgSTAC + stac-fastapi catalog foundation.
- Dagster-aligned dataset ingestion pipeline.
- Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
- Sensor overlays from InfluxDB.
- 360 POV mode.
- Global time slider.
- 3D / 3DGS / NeRF integration.

## Priority Task

- [ ] refactor sorting to respect the distinction between blocks and ugcs boundaries; make sure
      that they are two distinct categories and no longer conflated; regenerate reports that
      reflect this distinction

- [ ] add 'a7cr' as a source; it is a sony a7cr camera; handle sorting the same as the iphone
      and glasses sources; make sure that the reports reflect this new source, and that
      metadata is extracted correctly; currently there are only stills (a .ARW and .HIF pair
      that should stay bundled when sorted)

- [x] Rework set-to-block/route sorting around GPS-boundary containment and smallest-fit
      matching.
  - Build each set's GPS-coordinate boundary and compare that footprint with the vineyard's
    internal block boundaries and UGCS route boundaries.
  - Prefer the smallest candidate boundary contained within the set's GPS footprint. A single
    contained block is a direct match; drone sets may match the best-fitting internal block(s)
    or UGCS route represented by their capture footprint.
  - When one set's footprint does not fully contain any single block, inspect the
    capture-time-adjacent sets. If their combined footprints supply the missing area of a
    plausible block or route, mark the implicated sets as combination candidates for review.
  - When one set's footprint fully contains multiple blocks that are not physically adjacent,
    mark it as a split candidate instead of accepting a multi-block match.
  - Treat combination and split outcomes as composable block-level decisions, not mutually
    exclusive set-level labels. A time-adjacent set may contain the remainder needed to
    complete the preceding set's block while also covering another block: mark the contributing
    portion as a combination candidate for the first block and the other block portion as a
    split candidate, preserving both decisions on the same source set.
  - Treat ordinary overlap with blocks adjacent to the target as expected drone-flight
    evidence. Direct matches come from field or route boundaries fully contained by a coherent
    route footprint; partial-boundary percentages alone must not override a clear point
    majority or create a move recommendation.
  - Distinguish one incomplete route from multiple routes stored in one drone folder. Compare
    incomplete route footprints with time-adjacent sets for combination evidence. Split only
    when ordered media forms separate coherent route footprints over different blocks, and use
    the footprint transition to choose the media-file boundary between child sets.
  - Plan split children with their block-specific media, duplicated complete set-level
    sidecars, explicit source-set lineage, and a plaintext provenance marker in every child.
    Track those children as splits so expected sidecar duplication is not reported as a true
    duplicate.
  - Keep combination members in separate folders, add reciprocal plaintext continuation
    markers, and track their source-set relationship explicitly.
  - Classify cross-path duplicate candidates as tracked split copies, tracked combination
    peers, untracked legacy copies, or true duplicates before recommending deletion or moves.
  - Restrict I360, phone, and glasses sets to exactly one block match.
  - Treat each I360, phone, or glasses source folder as a pool of individual videos and stills,
    not as a pre-grouped set. Classify the individual files by GPS block and capture date, then
    form one output set per source, day, and block; do not use the folder boundary as the set
    boundary or merge media across dates or blocks.
  - Add focused regression coverage for containment ranking, time-adjacent combination
    candidates, nonadjacent-block split candidates, mixed combination-plus-split sets, drone
    multi-block/UGCS-route matching, single-block-only source rules, and per-file
    source/day/block grouping before changing the live sorter.
  - Completed with shared segmented-footprint boundary-fit and cross-set relation owners used
    by both sorted and unsorted reports. The live unsorted report now contains 302 logical
    sets: 18 combination-candidate sets, 31 nonadjacent-boundary split candidates, and 17 sets
    that preserve mixed combination-plus-split decisions. I360 and iPhone ready records have
    unique source/day/block tuples, while I360, iPhone, and glasses records produce no split
    candidates.
  - Follow-up footprint hardening segments ordered drone GPS at implausible jumps, removes
    short detached or H2/H4/I launch/landing endpoints, and retains substantive disconnected
    runs as separate hulls. Raw point counts remain available as evidence, while filtering
    diagnostics explain every excluded endpoint range.
  - Published immutable Dagster image
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:a1e6cf09189fb3653053db542796535d2bcf204776c43be35f294ea992835e4b`
    with build Job `build-ihv-map-dagster-20260802-gps-footprint-segments-183332`. Sorted run
    `2573f44c-9c9d-41ba-b51e-f838d8c2509f` completed all 127 steps and produced 101 logical
    sets; unsorted run `0bffe2cd-3247-4d74-9b4e-70e0748fd89f` completed all 317 steps and
    atomically published the refreshed intake and queue/table outputs to the shared PVC and S3
    report root. The previously false-G set `F/2026-06-05/m3m/DJI_202606051257_004` is ready
    with suggested block F: its raw evidence remains 221/226 F points, while the footprint
    records and excludes indices 0-4 and 225 across 154.575 m and 501.862 m discontinuities.
  - Final containment/lineage hardening is deployed as immutable image
    `gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:4297a1f727888eafabb60d09d523856e54aba164a144d5adcac6f47e0f4c21f3`
    from build Job `build-ihv-map-dagster-20260802-route-lineage-v3-221120`. Sorted run
    `bc0bcd12-6931-4d5c-8e7c-ec024eedb6b7` and unsorted run
    `b157cff2-3e32-444f-8cb0-9e7c5b3fddc8` both completed successfully and published fresh
    artifacts. The final unsorted report has 302 logical sets: 18 combination candidates with
    valid reciprocal marker plans, 31 split candidates, and 17 mixed combination-plus-split
    candidates. None of the split candidates has a coherent ordered route section yet, so the
    review table emits zero actionable split rows instead of risking an overlap-driven
    mis-split. I360, phone, and glasses produce zero split candidates, and all 25 ready
    source/day/block tuples are unique.
  - Final sorted proof keeps `F/2026-06-05/m3m/DJI_202606051257_004` on F, excludes
    combination-only `Ce/2025-12-16/m3m/DJI_202512161206_006` from the mismatch report, and
    keeps the questioned H5 sets on H5 or without a forced move. Only
    `H5/2026-01-08/m3m/DJI_202601081557_002` still suggests H4 from its strict 188/344-point
    majority. The Cd/Ce copies of `DJI_202512161124_005` are tracked as a true duplicate
    because all 1,324 relative paths and byte sizes match despite multipart-copy ETag
    differences.
  - Applied the reviewed cleanup with S3 versioning enabled: removed all 3,596 objects from the
    rejected Cd prefix after matching its 1,324 direct objects to Ce, and all 4,643 objects
    from the rejected H5 prefix after matching its 1,724 direct objects to H4. Retained Ce/H4
    derivative inventories were verified unchanged. Wrote reciprocal Ce continuation markers
    for `DJI_202512161124_005` and `DJI_202512161206_006`; merge-time marker detection now
    clears accepted combination findings only when both markers exist. Immutable image
    `ihv-map-dagster@sha256:0afa6a2f5bf554b1d5e1c4669799c24c9586492bed8307bf18c6347016cc530c`
    from build Job `build-ihv-map-dagster-20260803-combo-acceptance-013630` is live. Final
    sorted run `815d987e-8ff2-41c1-b81e-ae6ff7c0d0ee` passed all 125 steps and published 99
    ready sets, zero review-needed sets, zero mismatch rows, and two `tracked_combination` Ce
    relation rows.

- [x] webapp: <https://map-ihv-cenic.nrp-nautilus.io/field-capture> - this page doesn't allow
      scrolling when elements extend beyond the visible window; there's no 'logout' option;
      implement a gps coord picker so you can drag a point on the map, default to no imagery
      active and blocks/sensors visible
  - Completed with a route-scoped scroll layout and a prominent signed-in-header sign-out
    action. Standalone notes now have a draggable/clickable MapLibre GPS picker that
    synchronizes the coordinate inputs, uses no catalog imagery, and displays static
    vineyard-boundary and sensor reference layers. Active Scout records remain locked to their
    latest tracked position.

- [x] implement using the i360 sdk to stitch the raw insv videos to stabilized mp4s; make sure
      this is done with minimal/no loss and that all metadata (i.e. gps, gyro) is attached to
      the stitched videos; for sets with multiple videos, merge the stitched mp4s into a single
      video; split resource-heavy operations from file moves/etc. so we're not tying up
      resources idling during those phases
  - Implemented the derivative contract, adapter CLI, SDK image build helper, and split
    Kubernetes source-download / GPU MediaSDK-stitch / publish Jobs. SDK packages are staged in
    S3. The in-cluster build Job
    `build-ihv-map-i360-media-sdk-20260726-i360-mediasdk-live1-19402` completed and published
    `ihv-map-i360-media-sdk@sha256:f78b0e59eeccf8f6bf043ab7099e1d31406c22d4981dad629d2cc2f73b9661dd`.
    Keep this open until at least one real INSV stitch job publishes a validated
    `stabilized.mp4`.
  - On 2026-07-26, the 51 MiB raw source
    `IHV_UPLOAD/_unsorted/I360/VID_20250926_115010_00_004.insv` was selected for the live
    proof; its embedded Insta360 accelerometer telemetry was independently observed. Eight
    sequential source-download attempts were cancelled before their container started because
    the shared `map-direct-odm-scratch` CephFS claim failed to mount with `MountDevice`
    `DeadlineExceeded` and `operation ... already exists` errors. The retries included
    scheduler-selected placement and six previously successful CephFS workload hosts; neither
    reserved a GPU or wrote an output object.
  - On 2026-07-27, the active mount-blocked `ihv-sort-unsorted-nightly` Job was deleted and its
    CronJob plus the repeatedly failing `ihv-cephfs-free-space-health` CronJob were suspended.
    No pending PVC consumers or active Jobs remained afterward. A controlled fresh mount while
    both CronJobs remained suspended still failed on the same CSI operation, so do not resume
    either CronJob or retry this proof until the CSI mount health is repaired.
  - At the user's explicit direction on 2026-07-27, both CronJobs were resumed and
    `20260727-i360-liveproof9` was launched; its Kubernetes source-download Job was left
    running for live observation.
  - Later that day, the `20260727-i360-liveproof9` source-download Job failed before its
    container began (the Job reached `BackoffLimitExceeded` after 81 minutes, and its ephemeral
    Pod was already garbage-collected). Fresh 2026-07-28 UTC events then showed `MountDevice`
    `DeadlineExceeded` and existing-volume-operation failures on both Pacific and Central
    CephFS volumes. This is a cluster-wide CSI incident, not a transfer-node or MediaSDK
    defect; this identity cannot inspect `VolumeAttachment`/`CSIDriver` resources or Rook Pods.
    Do not submit another batch until the cluster operator repairs CSI and a fresh
    scratch-claim mount succeeds.
  - At the user's direction, `20260727-i360-liveproof10` submitted the same one-file proof with
    a fresh batch ID. Its source-download Pod is active on `sdsmt.gp-argo.greatplains.net` with
    the scratch volume attached, but remains `ContainerCreating`; no GPU or publish Job has
    been created. Leave this bounded source stage running for the CSI mount outcome before
    considering another retry.
  - The `liveproof10` source stage eventually completed, proving the selected source can be
    downloaded through the Pacific claim; its GPU stage then reproduced the mount failure on a
    different node. New Pacific and Central recovery claims both failed provisioning with fresh
    volume IDs, so this is currently a CSI-controller/node-stage failure rather than a corrupt
    original claim. The I360 CLI now supports one explicit alternate `--scratch-claim` for all
    stages. `20260727-i360-centralproof1` is running the same one-file proof against existing
    Central `map-dagster-data-v6` (16 GiB free) and remains in `ContainerCreating` while the
    current Central CSI operation retries. Restore the claim's CSI mount health, then rerun the
    recorded one-file proof with a new batch ID and `--apply`.
  - On 2026-07-28, Central `map-dagster-data-v6` recovered and the replacement raw source
    `IHV_UPLOAD/_unsorted/I360/VID_20260609_095116_00_001.insv` was confirmed to contain 42 GPS
    fixes plus 4,384 accelerometer and 4,384 angular-velocity samples. The immutable MediaSDK
    3.1.1 image
    `ihv-map-i360-media-sdk@sha256:7a3b7cc52595b751a24115f3abf559e06b12679ccd4ff63def4c4c5c6cc61e9f`
    completed the split download / GPU stitch / publish batch `20260728-i360-gpsproof1`. Its
    independently decoded 7,680x3,840 HEVC/AAC output was published as the nonempty
    35,468,515-byte
    `IHV_UPLOAD/_misc/i360-stitch-proofs/20260728-gps-metadata-proof/stabilized.mp4`. The MP4's
    exact XMP readback contains the complete ExifTool-expanded source trailer, including GPS,
    accelerometer, gyroscope, exposure, and timecode fields; its SHA-256 matches the validated
    publication manifest. The public SDK stabilization-output method was invoked but emitted no
    separate native payload for this clip, so the verified raw motion telemetry remains the
    authoritative attached stabilization metadata.

- [x] change the canonical 'sorted' folder from s3:ihv-cenic/IHV_UPLOAD/\_sorted_data to
      s3:ihv-cenic/IHV/SORTED; prepare updates to all references to the old path but don't roll
      out until we're ready to deploy updates to the backup machine so everything is updated in
      sync
  - Prepared the new canonical path across map ingestion, direct-ODM manifests, local backup
    reconciliation, fixtures, tests, operator docs, and notebook examples. The staged backup
    uploader sends the sibling local `IHV/SORTED/` tree separately to `IHV/SORTED/`, and fails
    before either sync if the local migration is incomplete. The guarded live migration
    completed only after local-parity, copy, and canonical-S3 verification; scheduled uploads
    and map jobs now use the canonical tree. Finder `.DS_Store` and AppleDouble `._*` files are
    excluded unconditionally from inventory, upload, S3 cutover, backup reconciliation, and
    bisync.
  - On 2026-07-24, the backup machine's final legacy-prefix check passed with 214,040 matching
    files and zero differences, then copied and verified 2.919 TiB into `IHV/SORTED/`. The
    retired S3 prefix is now empty.
  - [x] Reassess and retire the superseded direct-S3 bisync agents after backup capacity
        increased. On 2026-07-28, `ihv-cenic-nvme` had 3,356 GiB free, but the reassessment
        showed the design was obsolete rather than ready to activate: `sorted-blocks` failed
        closed because its former NVMe `IHV/SORTED/BLOCKS` root no longer exists, while the
        `unsorted` bootstrap preview planned S3-to-NVMe copies that would compete with the
        external-volume upload owner. The preview was stopped without changes. Both unloaded
        plists, their installed wrapper, logs, and dry-run state were removed from their active
        paths and retained in a timestamped backup-Mac archive; endpoint access-health markers
        were left intact.
  - [x] Restore the separate external↔NVMe `IHV-UPLOAD` LaunchAgent with executable-scoped
        removable-volume access. Live TCC attribution identified `/usr/local/bin/rclone`; its
        executable-only mode was repaired to `0755` and removable-volume access was approved.
        The wrapper now routes conflict scans and moves through that same approved executable
        and propagates scan failures instead of printing a false completion after denied `find`
        calls. Rclone inventories found zero stranded conflict artifacts on both roots, and the
        hardened launchd run completed at `20260728T203149Z` with exit code 0.
  - [x] Install the canonical no-delete nightly uploader on the backup Mac. It now validates
        the retired local root is absent, reconciles in dry-run mode without moving files, and
        uploads `IHV_UPLOAD/` and sibling `IHV/SORTED/` separately. The 2026-07-24 live dry-run
        passed; the `com.ihv.nightly-upload` LaunchAgent is loaded for its next 02:00 run.
  - On 2026-07-24, rolled the Dagster webserver, daemon, and future run-pod image to immutable
    `sha256:8a04de45530e04a46ea7a454ed2e1f006562e23d9844296a53e8ddd6b7d478df`. The live runtime
    reports `s3://ihv-cenic/IHV/SORTED/BLOCKS/`. Final in-cluster direct-S3 verification found
    214,141 objects (3,210,013,984,088 bytes) under `IHV/SORTED/`, including 211,777 objects
    (3,174,451,045,588 bytes) in its runtime `BLOCKS/` subtree, and zero objects in the retired
    prefix. The latest `ihv-s3-to-cephfs-nightly` run completed successfully, and frontend and
    TiTiler health checks returned `200`.
  - On 2026-07-24, the VPN hostname `ihv-mac-studio` restored direct backup-machine
    verification: the 16-TiB external mirror had 12 TiB free, the no-delete nightly uploader
    remained loaded, and its fresh `DRY_RUN=1` run completed the pre-upload reconcile without
    local moves and resolved both `IHV_UPLOAD/` and `IHV/SORTED/` S3 targets. The direct-bisync
    plist files are installed but remain unloaded; their roots are on the separate 7.3-TiB
    `ihv-cenic-nvme` volume, which is the capacity gate above.
  - [x] Apply the five 2026-07-28 sorted-metadata review decisions. Dagster correction run
        `c69284f4-c23d-48e9-88fe-40f07d9033c6` accepted `Cd` and `H4` image sets into `Ce`, the
        `Q/...1615_001` set into `P`, and the two operator-tagged sets into `OFFICE`. The
        OFFICE sets were then reconciled from the initially ambiguous `BLOCKS/OFFICE` prefix
        into sibling `IHV/SORTED/OFFICE`; the verified local/S3 relocation report records 989
        copied and deleted source objects. The correction planner now treats both `OFFICE` and
        `CREEK` as sibling non-block roots. Immutable image
        `sha256:0bc48c34c30a44e42c6cebdd3ea8251fa7e7df00a6d7aea6d7928aebfe9eb10f` is live, and
        verification run `6bca43b7-d2a3-4649-bc81-a356a32dad06` completed with
        `flagged_count=0`, 125 ready sets, zero review-needed sets, and byte-matching local/S3
        JSON, CSV, and Markdown artifacts.
  - [x] Replace sorted embedded-GPS cache reads and writes that spawn one AWS CLI process per
        object with a bounded direct-S3 or batched implementation. The uncached merged
        `Ce/2025-12-15/mini/images` set exposed the cost clearly: its 437-object step spent
        most of its 71-minute runtime in serial cache GET/range-read/cache-PUT process
        overhead. The shared cache owner now reuses one boto3 client with bounded
        connection/read timeouts, adaptive retries, and connection pooling while preserving
        local and best-effort cache behavior. Live immutable image
        `sha256:9760c6f298082274c92428fe9d8dc850fa626c765e0634eb1f51ef79d5384f78` read all 437
        existing Ce cache objects in 55.714 seconds with one client, and its direct-S3
        PUT/read/delete proof completed in 1.121 seconds with no leaked test object. Dagster
        run `75eddd13-c3b9-41f6-a167-63687f896c01` disabled the per-set report cache and
        rebuilt the same 437-file set: the extraction step completed in 65 seconds and the run
        published byte-matching 1,279,083-byte partial/final reports before finishing
        successfully.

- [x] dagster seems to have duplicate/redundant/deprecated/single-use assets mingled; the
      'operator guide' asset seems pretty useless; let's audit these deployments/jobs/groups
      and see if we can't structure them in a more intuitive way; split things up into more
      discrete chunks when possible so it's easier to see the pipeline
  - [x] Make the two supported direct-ODM publication retry states explicit and reject invalid
        manifest state before any replacement Job is rendered or submitted.
  - [x] Build derivative source identity once per organized set instead of re-reading
        candidate, asset-class, set-ID, and source-URI fields for each planned product.
  - [x] Remove the redundant I360 selected-source container renderer; keep exact-file and
        prefix-wide rclone filter contracts behind one source-download owner.
  - [x] Consolidate repeated rclone container envelopes from direct-ODM and I360 Job renderers
        in their shared Kubernetes support owner, retaining each stage's script and resources.
  - [x] Move the direct-ODM per-entry download, processing, and publication state machine out
        of the batch manifest/report coordinator without changing scheduler behavior.
  - [x] Split bounded S3 ready-marker snapshot scanning from the watcher cursor and queue-state
        owner, retaining the Dagster adapter's daemon behavior.
  - [x] Consolidate repeated map-ingestion S3 URI parsing in `s3_paths`, retaining scanner,
        watcher-marker, and sorted-mismatch caller contracts.
  - [x] Move the duplicated optional local/S3 cache JSON transport from sorted and unsorted
        set-report owners into `dagster_artifact_io`, preserving their distinct cache
        contracts.
  - [x] Route selected ODM, extractor, and direct-ODM job configs through the canonical
        `ops_run_config` envelope while retaining every default and override.
  - [x] Retire the single-purpose `map_ingestion_00_start_here` guide asset without changing
        the eight-stage production report chain or standalone jobs.
  - The 2026-07-28 live audit found the repository cleanup had not reached the deployed Dagster
    image: GraphQL still exposed 22 assets, including the retired `operator_guide` group. Image
    build `build-ihv-map-dagster-20260728-dagster-audit1-103919` published immutable
    `ihv-map-dagster@sha256:40ef0054a6195af631acbdd93e18f69ac7ecaf45d0cc2d10880882f2de5d6554`.
    Its first rollout exposed a missing mounted dependency from the shared S3 URI
    consolidation; `map-dagster-scripts` now stages `scripts/s3_uri.py` and the deployment
    instructions guard that contract.
  - The corrected webserver and daemon are ready on the new digest, the run-launcher ConfigMap
    pins the same image, and live GraphQL now reports 21 assets across eight purpose-specific
    groups with no `operator_guide` or `map_ingestion_00_start_here`. Scheduled direct-ODM run
    `08d47536-79f4-4350-b39c-99736b193963` launched on the new digest and completed
    successfully, proving the packaged definitions and mounted shared scripts load in a real
    Kubernetes run.

- [/] webui: Build a protected field-capture API: sessions/tracks, notes/scout events,
  presigned media uploads, PostGIS writes, and async media/STT processing.
  - [/] Deploy the Better Auth/CILogon broker and private field workspace to `ihv-cenic`.
    - [x] Add a deployment-time live CILogon callback verifier. It derives the exact
          `redirect_uri` from Better Auth, validates the CILogon authorization target, and
          fails on CILogon's HTTP-200 invalid-redirect page instead of treating the rollout as
          complete.
    - Deployed the immutable Better Auth, field-capture API, and frontend images with the
      shared `cilogon-oauth` client-secret Secret. The live public map, Better Auth JWKS, and
      field API health routes return `200`; native email/password sign-up is live; and a
      deliberately stale auth cookie still receives a `200` from public STAC. Interactive
      CILogon sign-in remains blocked until CILogon registers
      `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` for client
      `cilogon:/client_id/676ea24c778ee2e30433392f40bb72fb`.
    - Rolled out the Scout frontend and field-capture API updates as immutable images. The
      public map renders its Scout entry point without console errors; the private workspace
      exposes its sign-in boundary; and the protected scout-records endpoint returns the
      expected `401` bearer challenge before any account data is accepted.
    - On 2026-07-20, replaced the stale API image with immutable
      `sha256:3259647646f1ecad09c6c8994d057e8fc86f0bd9a8205584cfc521a9a7e0af65` after fixing
      read-only repository calls to complete their PostgreSQL transactions. The proxy health
      route returns `200`, the public map loads Scout data, and PostGIS showed no idle-in-
      transaction session after that public read.
    - On 2026-07-30, the live broker again emitted the intended
      `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon` redirect, and
      CILogon returned `The given redirect_uri is not valid for this client.` The shared client
      still accepts the active `https://ihv-cenic.nrp-nautilus.io/hub/oauth_callback`, so
      CILogon support must add the map callback without replacing the JupyterHub callback.
  - [x] implement stt with NVIDIA NeMo Canary
    - On 2026-07-20, the in-cluster build Job
      `build-ihv-map-field-capture-stt-20260720-1445-field-capture-stt` completed and published
      `ihv-map-field-capture-stt@sha256:83fdb5e417b3f00c78b28f4f06f881e1f62cc0735945b1335cc08fec8c242765`.
      Its zero-replica STT and media-worker Deployments and ClusterIP-only Service are live. A
      temporary manual scale-to-one loaded `nvidia/canary-qwen-2.5b` on an NVIDIA GeForce RTX
      2080 Ti, returned `200` from `/healthz`, completed an internal multipart WAV request with
      `200`, and returned the GPU Deployment to `0/0`.
    - Replaced KEDA ScaledObjects with the Dagster-daemon `map_unified_upload_watcher`
      scaffold. It arms on the current settled `IHV_UPLOAD/_watch/` ready-marker snapshot
      without reprocessing the multi-page historical upload tree, launches one catalog-only
      production run for each subsequent complete-batch marker, and scales only the
      field-capture worker/STT Deployments from the durable Postgres queue. The daemon-only
      ServiceAccount has those two `deployments/scale` targets. On 2026-07-20, the deployed
      `map-dagster-daemon` logged the in-image `map_unified_upload_watcher` checks and its
      expected `No settled upload change; queue worker=0, stt=0` skip result; both
      scale-to-zero Deployments remain ready for the next durable queue transition.
  - [x] Add a Scout map layer: filter by date, user, source, event type, and severity; click
        entries for media playback, note details, route context, and public/private visibility.
    - Added private-by-default event visibility, owner-only visibility updates, and a
      public-only event/media/route read path. Every public query and short-lived media URL
      independently requires the event to be public; private owner checks remain unchanged.
    - Rolled out immutable API
      `sha256:2e09a81f2833bf96c36965d43b4ae6de6069bd6b27ec1de2a665a28daac06064` and frontend
      `sha256:d923fb8d9df43a58e15aff2dbe3771fd0e20cd1c931e6cb559e3c6a86b2aff6b`. Live
      unauthenticated public listing returns `200` with no events, the owner listing still
      returns the expected `401` challenge without a bearer token, and the browser shows the
      public Scout filters and severity-point toggle.
  - [x] Repair Scout-session writes and expose a standalone note path.
    - Fixed the live `POST /v1/sessions` `psycopg2.ProgrammingError: can't adapt type 'UUID'`
      failure by registering UUID adaptation on every API connection. The replacement pod
      locally mogrifies a UUID as `::uuid` before any write.
    - Rolled out API `sha256:317a5c73b538e5e63d90f564f61b3125c24f112c2971e3e20da9640fd457c628`
      and frontend `sha256:7ec75c4b6139d8060ae9a7f129edb6270a569911930d85174be1f810df51b568`.
      The field workspace now always displays a standalone-note form; an active Scout session
      is optional and can be selected only for its GPS track, route context, or media capture.
    - On 2026-07-21, live `GET /field-capture-api/v1/public/scout/events` returned `500`
      because its long-lived psycopg2 connection was closed. The repository now reconnects
      through its UUID-enabled settings factory, and focused regression coverage passes. Once
      the NRP admission threshold cleared, build Job
      `build-ihv-map-field-capture-20260721-field-capture-reconnect-12` published immutable API
      `sha256:c9d9ca1237eb246986c860a55877083034e4e386faefa3c42f8bb367a18675d1`. The Deployment
      rolled out successfully; `/field-capture-api/healthz` returns `200 {"status":"ok"}` and
      the public Scout listing returns `200 {"events":[]}`. CILogon callback registration is
      the remaining external deployment blocker.

- [x] Split derivative product policy and I360 output contracts from report orchestration into
      a direct owner.
  - `derivative_products` now owns the supported asset-class rule catalog, deterministic
    planned-job rows, and the I360 MediaSDK output and processing contracts.
    `derivative_planning` retains report/set orchestration, canonical source extraction, and
    summary updates without re-exporting product policy.
  - Focused boundary and integration coverage protects the unchanged derivative report schema;
    the affected architecture documentation and changelog are synchronized.

## Frontend maintenance

## Phase 0: Define Data Contracts

## Phase 1: MVP Foundation

### Phase 1 audit (2026-07-13)

- Boundaries are aligned: the checked-in KMZ parser produces 44 records and the live
  `gis.map_catalog_boundaries` table contains 44 rows.
- Sensor locations are aligned as spatial records: the current loader produces 41
  coordinate-bearing records and the live `gis.map_catalog_sensors` table contains 41 rows with
  `dev_eui` values.
- Capture-path and footprint schema/writers are implemented and covered by tests, but the live
  side tables currently contain 0 capture paths and 0 footprints. Current registered fixtures
  exercise bbox and point geometry only; the Phase 3 footprint and Phase 5 route work remains
  open.
- The staged storage contract distinguishes raw intake (`IHV_UPLOAD/_unsorted/`), canonical map
  organization (`IHV/SORTED/BLOCKS/...`), and published raster delivery
  (`IHV/PUBLISHED/COG/...`). The canonical-prefix rollout is live; the obsolete direct two-way
  S3 agents were retired after the local sorted owner moved to the external volume. Dedicated
  360 and 3D production objects do not exist yet, so those portions remain a contract rather
  than a live-data claim.
- The checked-in Influx identity join is complete for the 41 coordinate-bearing sensor rows and
  the live PostGIS rows now contain 41 `record.influx_device_id` values. Phase 4 owns the
  map-facing readings query, selected time windows, and sensor charts.
- STAC is aligned: the live API exposes all 7 initial collections and 5 items. Live searches
  were verified for collection, bbox, block, datetime, modality, and processing-state filters.

## Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

- [x] Remove the superseded sorted-metadata file/set builders now that
      `sorted_metadata_report_assembly` and `sorted_metadata_report_adaptation` own the current
      intake-based path.
  - `metadata_report` switched to the current unsorted-intake record assembly in the July 11
    refactor. Removed both now-unreferenced builder modules and corrected `map/SORTING.md` to
    name the active owner.

- [/] Execute the approved production side effects: full extractor runs, canonical S3
  copy/tagging, derivative processors, and processed-output uploads.
  - [x] Execute the approved canonical S3 copy/tagging batch. On 2026-07-13, 8 approved sets
        produced 1,950 successful moves with 0 failures; 1,816 sources were deleted after
        verified destination copies and 134 were already absent. Evidence:
        `~/mnt/map-dagster-reports/sorting-copy-report.json`.
  - [ ] Run the full external extractor toolchain across the approved production inputs.
        `map_sorted_extractor_job` now supplies the bounded source-only S3 materialization
        contract; run and record each approved set before closing this item. A one-file H4
        proof succeeded in Dagster run `afe804d1-ebf7-4527-b44c-62165d420e50`; the first full
        approved Ca M3M batch (`3,389` source objects / `34,311,155,639` bytes, excluding
        derivatives) was restarted as `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1` with the
        extractor-only throughput profile: 16 CPU and 32 GiB requested, 16 CPU and 64 GiB
        limited, and 16 extraction workers. Run `cdd5b982-9935-4b8f-b278-4ec6d5ce2fe1`
        completed in 71 minutes with 8,801 successful extractor outputs and 0 errors across all
        3,389 files. The superseded four-worker run and the earlier serial launch were
        terminated before either produced a final report. The next approved F M3M set (`1,864`
        source files / `18,815,321,224` bytes) completed no-side-effect Dagster preflight
        `faa111ac-251a-458b-a61d-0ffcf6a23d5f` with zero review findings. Full 16-worker
        extraction `58935e6d-8a51-4475-af06-0d012ee49e5d` then completed in about 40 minutes
        with 4,836 successful tool outputs and 0 errors: ExifTool 1,860, GDAL 1,488, and
        Rasterio 1,488. Its 22 MiB report is verified on the cluster, through WebDAV, and
        locally at `~/mnt/map-dagster-reports/sorted-extractor-F-20260703.json`. On 2026-07-16,
        repaired local mount availability: a stale S3 mountpoint daemon owned `/Volumes/ihv-s3`
        as `root:wheel`, preventing the user LaunchAgent from mounting it; its installed
        arguments now preserve `josephording:staff`. Dagster's WebDAV service remained healthy;
        its local report mount needed stale macFUSE readers to clear after a locally
        interrupted mount, then remounted successfully.
  - [/] Run the planned derivative processors. The first approved Ca M3M set completed direct
    GPU Job `scaleodm-odm-ca-202602081133-r3` after restoring the verified r2 sparse checkpoint
    and bounding ODM concurrency at 4. It reconstructed all 677 Green primary images, produced
    a 49,600,572-point dense cloud, and completed the 23,092 x 31,307 Red/Green/NIR/RedEdge
    orthophoto. The ScaleODM API path remains blocked by the upstream Argo
    `workflowtaskresults` RBAC and S3-endpoint configuration failures.
  - [/] The explicitly approved July 17 M3M backlog has a durable 45-still-image manifest from
    48 ready primary candidates; its three video-only source sets are excluded and two
    candidates are skipped. Live Kubernetes evidence on 2026-07-20 shows all 45 direct-ODM Jobs
    were dispatched: 42 succeeded and three failed (`H4/2025-12-16/m3m/DJI_202512161333_007`,
    `H4/2025-12-16/m3m/DJI_202512161357_008`, and `F/2026-03-03/m3m/DJI_202603031350_001`). The
    manifest records 36 end-to-end completed COG/STAC publications and nine failures: those
    three direct-ODM jobs plus five COG-publication failures and one workspace-upload failure.
    After the 2026-07-20 tracker refresh, all nine exact manifest entries were retried through
    their failed stage only: three ODM Jobs, five COG Jobs, and one workspace-upload Job. At
    `2026-07-20T19:35Z`, all nine replacements were running; retry audits preserve the previous
    terminal state and no other manifest candidate was requeued. Investigation then confirmed
    that the two remaining COG Jobs were OOM-killed at 32 GiB, while their upload sidecars
    waited forever for an EXIT-trap marker that SIGKILL cannot create. Their corrected
    replacements use a sequential 64-GiB COG init stage and bounded automatic publication
    retries. The two old stuck COG Jobs were deleted, but the NRP admission webhook initially
    rejected their replacements because the account's active resource utilization was too low.
    At `2026-07-21T00:28Z`, that pressure had cleared: the stale 32-GiB COG sidecar Job for
    `H4/2025-12-16/m3m/DJI_202512161357_008` was removed, and corrected sequential 64-GiB COG
    Jobs for it plus `Cd/2025-12-17/m3m/DJI_202512171218_012` and
    `H5/2025-12-16/m3m/DJI_202512161645_010` were all admitted and completed. The remaining
    `H4/2025-12-16/m3m/DJI_202512161333_007` processor had been OOM-killed despite its
    32-CPU/160-GiB reservation because ODM used half of the host's visible memory—471 GiB—as
    its GDAL cache while rendering the orthophoto. At `2026-07-21T03:14Z`, its already
    materialized 859-file/8.03-GiB CephFS workspace was retried without another source transfer
    at the inventory-selected 16 CPU/96 GiB profile, 16-way concurrency, and an 8-GiB GDAL
    cache cap. That bounded run still OOM-killed at the renderer, proving it is a genuine
    high-memory orthophoto outlier rather than just a cache-sizing failure. At
    `2026-07-21T03:22Z`, the explicit `high-memory` recovery profile was admitted on the
    retained workspace: 16 CPU, 192 GiB, the same 16-way concurrency, and the same 8-GiB cache
    cap. It too OOM-killed during the same orthophoto render after five minutes; no upload or
    COG Job was created. Direct inspection then measured a 698.22 m × 1,363.18 m mesh bounding
    box. At ODM's 0.23 cm/pixel native GSD that is a 307,059 × 599,491, 184-billion-pixel
    four-band render with a 1,371-GiB 16-bit raw-raster lower bound. NRP rejects any Pod above
    its 1-TiB memory ceiling, so the first 1.8-TiB request never created a Pod. At
    `2026-07-21T06:27Z`, the durable manifest was explicitly requeued at that maximum: 16 CPU/1
    TiB, the same 16-way concurrency and 8-GiB GDAL cache, reusing CephFS, and it was admitted
    on `stratus1.nrp-espm.berkeley.edu`. It OOM-killed after 14 minutes, confirming that a
    four-band renderer cannot fit in NRP's hard 1-TiB ceiling. Inspection verified that all
    four textured meshes have the same 167,424 vertices and exact bounds. At
    `2026-07-21T07:09Z`, the replacement began the Red, Green, NIR, and RedEdge renders
    sequentially at the original GSD, then streams the four aligned TIFFs into the canonical
    four-band output. It reuses the same CephFS workspace and starts with the Red mesh, so it
    no longer holds four texture sets in one renderer process. The Red-only render nevertheless
    OOM-killed at the same 1-TiB ceiling at `2026-07-21T07:22Z`. The measured recovery now
    divides each band mesh into four spatial tiles at the same GSD, mosaics each band, and only
    then assembles the canonical four-band TIFF. Its first attempt exposed ODM's relative
    texture-map lookup; the tile directories now symlink the retained source textures. That
    retry then failed before raster allocation because ODM rejects a filtered OBJ face/material
    sequence even though every retained texture is a float32 TIFF. A 1-pixel/m probe proved the
    unmodified source mesh succeeds while the filtered tile fails independently of memory. The
    corrected tile preserves its complete source material and face sequence, collapsing
    non-tile faces to a zero-area in-tile anchor; the same 1-pixel/m tile probe then completed.
    The corrected 16-CPU/1-TiB Job was admitted at `2026-07-21T15:41Z`, still reusing the
    retained CephFS workspace and rendering all tiles at the original GSD.
  - The next ready F M3M set completed through direct-GPU fallback
    `scaleodm-odm-f-202607031233`: its 18.8 GB source materialized, ODM produced the full
    22,326 x 19,434 five-band orthophoto, and its workspace upload completed. The direct path
    is the canonical production route; the ScaleODM API integration is paused for future
    reference.
  - [/] Upload and verify processed derivative outputs. The Ca ODM workspace upload completed
    with 5,585 objects / 34,308,168,532 bytes. COG Job `scaleodm-cog-ca-202602081133` published
    and verified the 6,332,291,327-byte, full-resolution five-band COG with six overview levels
    and exact source geotransform. Dagster run `b72a6e57-f007-4dc0-b721-fe0fc5c9ea28`
    registered both the source and derived items in live pgSTAC with the COG-derived footprint
    and extractor/ODM provenance. F COG Job `scaleodm-cog-f-202607031233` then published and
    range-verified the 6,157,907,425-byte, five-band F COG with six overview levels; TiTiler
    confirms its COG layout, exact 22,326 x 19,434 shape, and alpha mask. Dagster run
    `f2ed65d5-a05a-4d9e-96b4-db7832cae3ff` registered
    `drone-multispectral-20260703-f-dji-202607031233-004` and `derived-odm-f-202607031233-004`
    in live pgSTAC. All three F reports are verified on the cluster and locally under
    `~/mnt/map-dagster-reports/`. The current executed copy manifest names only the completed
    Ca and F M3M sets; although the metadata report has 48 ready primary M3M candidates, do not
    infer approval for another costly ODM batch without an explicit selected-set manifest or
    operator decision.
- [x] Add scheduled unsorted-intake/review jobs that detect new unsorted S3 uploads.
- [ ] Add an event-driven S3 notification watcher if intake must run on arrival instead of on
      the current nightly schedule or a manual run.
- [x] Add a metadata-extractor path that records extractor requirements and optional bounded
      ExifTool, ffmpeg/ffprobe, GDAL, and Rasterio outputs.
- [x] Add a spatial-classifier path that assigns blocks, routes, and assignment confidence from
      GIS boundaries and capture geometry.
- [x] Add a report-first asset-organizer path that proposes the canonical
      `IHV/SORTED/BLOCKS/...` S3 layout.
- [x] Add a derivative-generator path that plans COGs, thumbnails, frame samples, proxy videos,
      panoramas, and ODM outputs.
- [x] Add a stac-registrar path that creates or updates local or live pgSTAC records for
      registered report sets.
- [x] Add a publish-service path that publishes catalog state or records catalog-only decisions
      while frontend features catch up.
- [x] Locate raw files and planned sorted/processed destinations in the agreed S3 prefix
      layout.
- [x] Sort and categorize files in reports by source, capture date, block or route, and
      modality.
- [x] Record image/video extractor requirements and optional bounded ExifTool/ffmpeg output.
- [x] Record raster extractor requirements and optional bounded GDAL/Rasterio output.
- [x] Categorize Insta360 `.insv` and exported video files as I360 row-video captures.
- [x] Categorize drone still-image folders as RGB or multispectral capture sets.
- [x] Categorize drone video files as drone video capture sets.
- [x] Classify M3M-style multispectral sets and plan links to derived vegetation-index products
      when present.
- [x] Link I360 captures to `metadata/I360_EMBEDDED.csv` records when possible.
- [x] Support optional sensor-reference links to `metadata/influxdb device query.csv` and
      InfluxDB tags; live inventory population remains a later sensor-integration task.
- [x] Create STAC items for registered datasets.
- [x] Write dataset footprints, routes, and capture geometry to PostGIS when capture geometry
      is present.
- [x] Add a dry-run mode for previewing how files will be categorized.
- [x] Add logging that records source path, destination path, dataset ID, and publish status.
- [x] Add duplicate detection for repeated uploads or reprocessed captures.
- [x] Add a review queue for files with missing timestamps, missing GPS, ambiguous block
      assignment, or unknown source type.
- [x] Create small fixture datasets for I360, drone RGB, drone video, drone multispectral, and
      sensor references.
- [x] Verify current uploads and sorted media can be discovered through report scans and
      catalog registration before the frontend is complete.

### Phase 2 audit (2026-07-13)

- The CLI equivalents for register, attach-assets, process, publish, scan, intake, classify,
  organize, derivative planning, STAC registration, and publish reporting are implemented and
  covered by the focused ingestion tests. No HTTP `/datasets/*` service is deployed; the
  completed checklist items are intentionally the CLI-equivalent path.
- The live Dagster definitions load `7` jobs, `17` assets, and `2` schedules. The scheduled
  sorted-media report and unsorted review-table runs both completed successfully on July 13.
  The current unsorted report contains `215` review rows across `200` source sets; the sorted
  report covers `78,848` objects across `130` sets, with `125` ready and `5` needing review.
- The deployed schedules are inventory/report refreshes, not event-driven S3 notifications. The
  report-first production job and approval actions are aligned with the current operator model:
  intake, classification, canonical destinations, derivative jobs, storage locations, STAC
  registration, and publish decisions are recorded as reports or catalog state.
- The previously completed claims for automatic S3 organization, full extractor execution,
  derivative generation, and processed-output upload were too strong and are now reopened as
  runtime work. `asset_organizer` rewrites proposed destinations, `derivative_generator` emits
  planned jobs, and guarded copy/tagging remains an explicit operator action. One approved
  copy/tagging batch has now executed: 1,950 operations across 8 sets completed with 0
  failures; full extraction, derivative processing, and processed-output upload remain open.
- The live sorted report currently records `0` extractor outputs because the scheduled path
  records requirements and does not run the full external toolchain across every object. The
  existing extractor subprocess path is bounded and local-root/opt-in, which remains useful for
  fixtures and deliberately mounted samples.
- STAC registration and publish decisions are implemented for selected local/live catalog sets;
  this does not claim that all raw media has been migrated to `IHV/SORTED/BLOCKS/...` or that
  every planned COG, panorama, proxy, or ODM product exists. Those side effects remain
  downstream work for the raster, 360, and 3D phases.

## Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

- [x] Ingest drone RGB imagery as Cloud Optimized GeoTIFFs.
  - Published the full-resolution Pix4D RGB orthomosaic from
    `IHV_UPLOAD/GIS/IHV-2026-06-01/Orthomosaic.rgb.tif` to
    `IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/Orthomosaic.rgb.cog.tif`. The 2,818,926,279-byte
    HTTPS COG preserves the 40,828 x 35,613 EPSG:32610 RGBA raster, reports `LAYOUT=COG`, and
    exposes six overview levels per band. Its published `ihv-derived-rasters` STAC item makes
    the RGB layer discoverable in the map; registering every planned imagery product remains a
    separate task.
- [x] Publish the June 1 NDVI RGB proof raster as an HTTPS COG and register its loadable STAC
      item under `ihv-derived-rasters`.
- [x] Verify one full-quality M3M ODM orthomosaic end to end: preserve the native 24,543 x
      22,397 five-band output, publish a full-resolution COG under `IHV/PUBLISHED/COG/...`,
      register its derived-raster STAC item, and verify live STAC search plus TiTiler RGB and
      vegetation-index tiles.
- [x] Add an explicit `public_asset_uri`/media-type contract so STAC clients receive supported
      HTTP(S) assets without rewriting internal storage references.
- [ ] Ingest drone multispectral imagery as Cloud Optimized GeoTIFFs or source rasters.
- [ ] Create derived NDVI or other vegetation-index rasters from multispectral captures.
- [ ] Use OpenDroneMap for orthomosaic, DEM, point-cloud, or vegetation-index products when
      source captures need photogrammetry processing.
- [ ] Create STAC items for each RGB, multispectral, and derived vegetation-index dataset.
- [x] Expose imagery through TiTiler tile endpoints.
- [x] Add MapLibre raster layers for RGB imagery.
- [x] Add MapLibre raster layers for NDVI or other vegetation-index imagery.
- [x] Add a frontend control for toggling RGB, multispectral, and vegetation-index layers.
- [x] Add dataset selection by time.
- [ ] Show dataset footprints on the map.
- [ ] Add a metadata inspection panel or popup.
- [ ] Support map filtering by block, date/time, source device, and modality.
- [ ] Verify map rendering against at least one representative vineyard block.
- [ ] Generate COGs, thumbnails, frame samples, processed panoramas, proxy videos, or ODM
      products when source media requires conversion.

## Phase 4: Sensor Overlay

**Rough estimate:** ~2-4 weeks.

- [x] Load or reference the InfluxDB device inventory export.
- [ ] Query sensor locations from PostGIS.
- [ ] Query sensor readings from InfluxDB.
- [ ] Resolve sensor serial numbers, device IDs, and InfluxDB tags into one map-facing sensor
      identity.
- [ ] Link sensor IDs, capture paths, and related datasets when available.
- [ ] Add sensor markers to the map.
- [ ] Add sensor popups with current or latest readings.
- [ ] Add time-series charts for selected sensors.
- [ ] Add comparison between current readings and historical windows for the same sensor or
      block.
- [ ] Add selected time-window support for sensor queries.
- [ ] Add a heatmap or interpolation layer for spatial sensor context.
- [ ] Connect sensor overlays to the global time range control.
- [ ] Link selected capture sessions to nearby sensor readings for the same time window.
- [ ] Verify that clicking a sensor or region shows readings for the selected time window.
- [ ] Handle missing, stale, or sparse sensor readings clearly in the UI.

## Phase 5: 360 POV Mode

**Rough estimate:** ~2-4 weeks.

- [ ] Store 360 capture locations and paths in PostGIS.
- [ ] Store raw 360 files, processed panoramas, thumbnails, and proxy video in S3.
- [ ] Register 360 metadata in STAC.
- [ ] Connect 360 records to `metadata/I360_EMBEDDED.csv` and any available GPS/camera
      calibration fields.
- [ ] Add a Pannellum viewer.
- [ ] Add map interaction for selecting a 360 capture location.
- [ ] Find the nearest 360 capture for the selected map location and time.
- [ ] Open the selected capture in the POV viewer.
- [ ] Add navigation along a capture path.
- [ ] Keep the POV viewer linked to map position and selected time.
- [ ] Verify the flow with at least one real 360 capture.

## Cross-Cutting Track: Notes and Observations

**Rough estimate:** ~2-4 weeks after the core map and identity model are stable.

- [ ] Add point-based notes attached to a specific map location.
- [ ] Add area-based notes for selected blocks, multiple blocks, or custom polygons.
- [ ] Add global notes for operational context not tied to one location.
- [ ] Support text, photo, and video attachments for notes.
- [ ] Store note timestamps and make notes visible through time-aware map filtering.
- [ ] Make notes searchable by block, date, author/source, and text.
- [ ] Show note markers or area overlays without obscuring imagery, sensors, or 360 paths.
- [ ] Link notes to nearby sensors, capture sessions, imagery, and vineyard blocks when useful.
- [ ] Verify a field user can create a note on mobile or tablet and rediscover it later from
      the map.

## Phase 6: Unified Time Controller

**Rough estimate:** ~2-3 weeks.

- [ ] Define one global time model for the frontend.
- [ ] Add a time range slider.
- [ ] Add a dataset picker.
- [ ] Add playback mode.
- [ ] Add snap-to-capture-time behavior.
- [ ] Connect MapLibre imagery layers to the global time model.
- [ ] Connect deck.gl sensor layers to the global time model.
- [ ] Connect the 360 POV viewer to the global time model.
- [ ] Connect Cesium 3D scene metadata to the global time model.
- [ ] Connect note visibility and note search to the global time model.
- [ ] Connect metadata panels to the global time model.
- [ ] Verify that changing time updates imagery, sensors, 360 assets, and available datasets
      together.

## Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

- [ ] Store meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Cesium 3D/digital-twin view.
- [ ] Add a Three.js local 3D panel only if a lightweight non-geospatial viewer is needed.
- [ ] Add the ability to open a 3D asset in a side panel.
- [ ] Add an option to overlay a local 3D scene on the map.
- [ ] Add a transition from map view to local 3D scene view.
- [ ] Verify users can discover and load 3D reconstructions for a selected place and time.
- [ ] Defer advanced 3D polish until the core space-time data model is stable.
