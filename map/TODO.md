# Map Application TODO

Status markers: `[ ]` unstarted, `[/]` in progress, `[WAIT]` waiting (its `Wait:` sentence
names the trigger), `[SKIP]` blocked (its `Blocker:` sentence names the blocker), and `[x]`
done.

## Priority

- [/] Fit the direct ODM resource profiles to the NRP utilization rule. NRP refuses new Pods of
  a user who has more than 4 Pods outside the limits. A Pod must use 20% to 150% of its memory
  request and 20% to 200% of its CPU request. On December 23 at 03:50 PT the NRP webhook
  refused each Pod that we sent. 7 rerun Jobs on the balanced profile (192 GiB) used 1 to 37
  GiB each. Pods of CronJobs and Dagster runs still started. ODM memory peaks at 5 to 30 times
  its median.

  No fixed request meets the rule for a whole run. On December 23 we chose to set the memory
  from the measured peaks per processed file count, with no cap on Jobs at a time. The peaks of
  20 reruns broke three of the first classes. They reached 80 GiB at 1,468 files, 85 GiB at
  2,012, and 204 GiB at 6,604. A run of 5,536 files reached 109 GiB before meshing. Each
  multispectral entry now gets 16 CPUs. It gets 96 GiB up to 1,600 processed files, 112 GiB up
  to 2,600, 144 GiB up to 5,600, and 240 GiB above. A set of up to 512 files and 8 GiB gets 8
  CPUs and 48 GiB. Other asset classes keep the compact, balanced, and full profiles, because
  we have no peaks for them.

  Peaks differ by a factor of 2 at the same file count, for example 36 and 80 GiB at about
  1,500 files. So a request for a whole run still idles for hours. Next: run each ODM stage as
  its own Job with a continuous request
  ([stage split](../tmp/tasks/map/odm-stage-split-1223/README.md)). That request replaces these
  classes.
  [Rule and peaks](../tmp/tasks/map/catalog-quality-1222/rerun-35/README.md#nrp-utilization-rule),
  [peaks of December 23](../tmp/tasks/map/catalog-quality-1222/rerun-35/claim/rerun-memory-1223-2215.txt)

- [/] Run direct ODM as stage Jobs that the Dagster batch tick drives, each sized to its own
  stage. NRP Prometheus showed that depth maps take most of a run at 2 to 14 GiB RSS, while
  fusion holds the peak for 5 to 53 minutes. On the 14 finished December 23 reruns, one
  processor Job with the whole-run class was under 20% of its memory request for 84% of its
  minutes. Three stage Jobs bring that to 58%, and four, with depth maps apart from fusion, to
  20%. Done: the `cephfs_staged` workspace mode runs `sparse`, `dense`, and `products` Jobs on
  the West claim, and a retry resumes at the failed stage. Each stage takes its memory from a
  continuous fit of its measured peaks, and an OOM retry asks for half more. Processor
  admission sets no limit by default. `MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE` in the run
  launcher picks the mode of new multispectral approvals, `node_local` until a trial passes. A
  fourth stage splits the depth maps from their fusion through the `IHV_OPENMVS_PHASE` edit of
  `ihv-odm`, which a build self-test checks. The sparse Job writes the reflectance factor file,
  and each later Job checks its stamp before ODM. The upload of a claim workspace now keeps it,
  and a completed entry removes it with a checked cleanup Job unless `keep_workspace` is set.
  The staged trial of H4 2026-01-07 `_001` (`staged-1224c`) gave the same model as the
  node-local run, with 2.3% fewer dense points. It took about 20 h 47 min against 2 h 39 min.
  On CephFS the orthophoto step took 6.4 h against 4 min. So `node_local` stays the default.
  Its `coords.txt` and `img_list.txt` still list the 32 home-shot images, because the metadata
  Job wrote them before the home-shot step. That moved the origin by 1 m, not the model. Next:
  move the I/O of each stage to node-local scratch, with a copy in and out of the claim, and
  write both files after the home-shot step.
  [Design and measurements](../tmp/tasks/map/odm-stage-split-1223/README.md)
  - [WAIT] Fit the `products` memory by the orthophoto plan area of the set instead of the
    processed file count. Wait: the staged trial gives the peaks of each stage. The file count
    stays until then.
  - [ ] Remove the claim workspace of a failed entry once a later rerun of the same set has
        completed and been promoted, because that rerun supersedes it. Decided on December 24,
        not built yet. Until then a failed entry keeps its workspace.
  - [ ] Give the full processor script the heading restore of the stage Jobs. In `claim` mode,
        a retry of a set without home shots after its heading pass fails the source check,
        because `images.json` then holds the turned headings. Node-local retries download
        fresh, and stage Jobs restore both lists, so only the full script in `claim` mode has
        this gap.

- [SKIP] Regenerate the July 24, 2026 P + Q orthomosaic from multispectral survey
  `DJI_202607241228_015`. Keep the Big-route height hold and preserve the published product.
  Use the verified RootDSP-SIFT model and the frozen comparison grid. The private candidate
  still lacks enough verified source coverage in south P and northeast Q. Require new source
  support, continuous rows, native valid coverage, and band agreement before release.
  [Source and sparse model](../tmp/tasks/map/july24-pq-baseline-20261127-JSODqQ/README.md),
  [remaining source views](../tmp/tasks/map/july24-residual-views-ELgNG3/README.md), and
  [coverage and row controls](../tmp/tasks/map/july24-final-footprint-BSO3hP/README.md).
  Blocker: no registered source can fill the remaining gaps. All 368 exposure families give no
  camera footprint for 566 of 579 south P cells and 1,326 of 1,411 northeast Q cells. Only new
  July 24 source imagery can unblock this item.

- [x] Retry a Field Capture API read once after a dropped database connection. On December 8 at
      01:10 UTC the public `GET /v1/public/scout/events` returned 500 after the idle process
      connection dropped. Since 02:03 UTC the API runs commit `5fba0f0b` (image `e9c7c0ac…`).
      It runs a failed GET request one more time when the connection generation changed while
      the request ran. A statement timeout and a write do not run again.
      [Evidence](../tmp/tasks/map/field-capture-stale-connection-1208/README.md)

- [WAIT] Confirm one live second run of a Field Capture read. The API log must show
  `Running GET … again after its database connection dropped`, and the same request must
  return 200. Wait: the next restart or switchover of the map PostGIS primary, or the next
  network drop.

- [x] Start the East map copy `map-postgis-east-recovery-20261116` again. From 18:45 UTC on
      December 15 its Pod could not start on `service-01.nrp.mghpcc.org`, because the node
      reported `too many open files in system`. On December 16 we excluded `service-01`, and
      the copy runs on `service-02`. The writer had removed the WAL that the copy needed, so
      its writer source then read the writer's barman WAL archive too, until December 22. It
      restored 5.2 GB of WAL from the archive, and it has streamed again since 23:52 UTC, with
      no map PostgreSQL alert.
      [Move](../tmp/tasks/map/east-copy-exclude-service01-1216/README.md)
  - [WAIT] Add `service-01` back to the East copy in
    `k8s/postgis-regional-recovery-20261116.yaml`, so that the copy has two nodes again. Wait:
    `service-01` starts containers again. The ThingsBoard expiry drill that showed this was
    deleted on December 18, so a short test Pod pinned to `service-01` must show it. At 21:09
    UTC on December 18 such a Pod did not start: runc failed with
    `pipe2: too many open files in system`, while the node reported Ready.
    [Canary](../tmp/tasks/map/service01-canary-1218/events-full.txt)
  - [SKIP] Give the Pacific copy `map-postgis-pacific-recovery-20261116` the writer's WAL
    archive as a second source, as the East copy had. Blocker: CloudNativePG no longer archives
    with barman since December 22, 2026. WAL-G archives the writer.

- [x] Shorten the silent hash phase of the ODM metadata stage, and log its progress. On
      December 8 the March 26 metadata Pod read 1,808 images (17 GB) two times from the West
      CephFS claim. This took 4 hours 16 minutes, with no log line and almost no CPU. On the
      claim one reader read 6.97 MB/s in `us-west` and 1.76 MB/s in `us-east`. Eight readers
      read 62.11 and 15.05 MB/s. Both hash passes now use eight readers and log their progress.
      Dagster runs this code since 18:13 UTC on December 8.
      [Evidence](../tmp/tasks/map/metadata-hash-phase-1208/README.md) and
      [deploy](../tmp/tasks/map/dagster-deploy-6ab0e528-1208/README.md)

- [WAIT] Check the hash phase time and its progress lines on the next ODM metadata run. For 17
  GB read two times, expect about 9 minutes in `us-west` and about 38 minutes in `us-east`.
  Wait: the metadata stage of the next admitted product.

- [x] Give the ODM stage Jobs the `dagster-runs` node exclusions and a preferred `us-west`
      rule. The pipeline built these Jobs in code with a `nodeSelector` only, so neither rule
      reached them. On December 8 the March 26 metadata Pod ran on `pas.loui.net.internet2.edu`
      in `us-east`, which the `dagster-runs` profile excludes. One reader in `us-east` read the
      West CephFS claim four times slower than one reader in `us-west`. Since 18:13 UTC on
      December 8 the metadata, processor, transfer, and COG builders add both rules, and the
      local and retry Jobs keep them.
      [Evidence](../tmp/tasks/map/odm-stage-placement-1208/README.md)

- [x] Check the node rules on the next direct-ODM stage Pod. The March 26 COG Job of 19:14 UTC
      on December 8 was the first stage Job that the new code built. It held both rules, and
      its Pod ran on `cph-dgx-node6.humboldt.edu` in `us-west`, which the `dagster-runs`
      profile does not exclude. [COG Job](../tmp/tasks/map/march26-route-group-1208/cog/)

- [x] Log the progress of the direct-ODM source downloads. On December 8 the March 26 download
      Job copied 17 GB to the West CephFS claim from 09:55 to 11:25 UTC, and its log has no
      line about the copy. The download in the local ODM Pod left an empty log. Both download
      paths now write an rclone progress line each minute and one at the end. Dagster runs this
      code since 19:04 UTC on December 8.
      [Evidence](../tmp/tasks/map/download-progress-1208/README.md) and
      [deploy](../tmp/tasks/map/dagster-deploy-9be7507a-1208/README.md)

- [WAIT] Check the progress lines in the log of the next direct-ODM source download. Expect one
  line each minute and one at the end. Wait: the download stage of the next admitted product.

- [x] Place the map API Pods near the West database. On December 8 the frontend, the Field
      Capture API, and Better Auth moved to SDSU with a preferred `us-west` rule. STAC reads
      the East cluster and TiTiler reads S3 West, which is about 50 ms from each region, so
      both stay. [Measurements](../tmp/tasks/map/api-placement-1208/README.md)

- [x] Keep upstream connections open in the frontend nginx. Each proxied request opened a new
      connection, so each STAC and TiTiler request paid one more round trip. Commit `49205c02`
      adds `upstream` blocks with `keepalive 16` and a 4-second idle limit, below the 5 seconds
      of uvicorn and Node. The image went live at 08:34 UTC on December 8. A reused connection
      saves 63 ms to STAC and 49 ms to TiTiler. The public STAC routes got 73 to 79 ms faster,
      and TiTiler 61 to 72 ms.
      [Deploy and timing](../tmp/tasks/map/frontend-keepalive-1208/README.md)

- [x] Run fewer frontend nginx workers. The Pod has a CPU limit of 250m, but nginx started 54
      workers, and each worker kept its own idle upstream connections. At 09:13 UTC on December
      8 the frontend set `NGINX_ENTRYPOINT_WORKER_PROCESSES_AUTOTUNE`, so nginx starts 1 worker
      from the CPU quota. Requests in a row on new client connections now always reuse an
      upstream connection, and the Pod memory fell from 46 to 8 MiB. The worker keeps
      `worker_connections 1024`, which is about 512 proxied requests at a time.
      [Deploy and timing](../tmp/tasks/map/frontend-workers-1208/README.md)

- [x] Archive a Job that a retry completed after a failed Pod. On December 7 and 8 two
      `map_direct_odm_batch_job` runs failed: a worker got a termination signal, and a node
      stopped reporting. Each Job (`backoffLimit: 2`) then started a duplicate Pod that exited
      0, so the Job reached Complete, and `ihv-failed-job-archive` saved neither. The sweeper
      now saves one bundle for each new failed-Pod count of a Job with no failure condition.
      Runtime `ac170f6a` carries the change. On December 8 at 03:05 UTC its first run archived
      five such Dagster Jobs, and the next run did not archive them again.
      [Evidence](../tmp/tasks/map/dagster-node-loss-1208/README.md) and
      [sweeper runs](../tmp/tasks/dev/runtime-ac170f6a-qualify-1208/move/README.md#sweeper)

- [x] Finish real Big metadata qualification and processing handoff. Verify full metadata
      before each handoff. Preserve immutable inputs, Job identities, prior products, and the
      three-processor cap. The local activation record was not kept. On December 5 all 57
      journal products were complete and public.
  - [x] Verify the approved June 8 Big 2 processor and its products. On December 5 metadata Job
        `555e749d` (UID `8e6218a4`) read all 3,728 images, and we approved the retry. Processor
        `map-odm-retry-drone-multispectral-20260608-mission-big-d70c2349` (UID `333da5e1`) ran
        ODM from 09:04 to 12:39 UTC and uploaded 299 GiB by 14:14 UTC. The COG Job ended at
        14:41 UTC, and the product completed at 14:54 UTC. The public tile gave the recorded
        PNG bytes, and public STAC listed the product once with its COG.
        [Retry](../tmp/tasks/dev/june8-big2-retry-20261205/README.md#product)
  - [x] Verify the other full metadata results, processor handoffs, public products, and map
        views. On December 5 the journal had 56 completed products and one submitted product,
        the June 8 Big 2 retry. Public STAC listed each completed product once with its COG,
        and each recorded map tile gave the same PNG bytes.
        [Recheck](../tmp/tasks/map/product-availability-1205/README.md)
  - [x] Qualify the deployed bounded XMP reader on a scheduled metadata Job. Metadata Job
        `555e749d` ran the deployed module. Its metadata matched the November 26 native
        control, and its dataset stage read at most 0.67 GB from disk in 58 seconds.
        [Qualification](../tmp/tasks/dev/june8-big2-retry-20261205/README.md#xmp-reader-qualification)

- [x] Regenerate historical Big survey areas and activate automatic same-day processing in
      Dagster. Combine compatible captures from each date, then select complete image families
      for each Big. Measure union coverage with overlap counted once. Preserve prior products
      and physical sources. Use separate immutable product versions. Admit clear cases and
      retain explicit holds for ambiguity.
  - [x] Extend discovery across all historical and future Big captures. Complete native
        qualification across the discovered physical prefixes. Retain explicit source, coverage
        and attempt holds. On December 5 each of the 210 discovered sources had a decision: 54
        qualified, 103 held with a named reason, and 53 absent. The crawl starts again from the
        survey roots after each pass, and `map_direct_odm_batch_schedule` runs every 10
        minutes, so new captures enter the same review.
  - [x] Backfill the 31 clear initial products and verify new and previous map products remain
        available. Continue other clear dates while held cases remain under review. On December
        5 all 31 initial and 26 later products were complete and public.
        [Recheck](../tmp/tasks/map/product-availability-1205/README.md) and
        [June 8 Big 2](../tmp/tasks/dev/june8-big2-retry-20261205/README.md#product)

- [ ] Add the ODM diagnostics package `ingestion/odm/diagnostics/` and
      `ingestion/odm/direct/trial_job.py`, with parameters and tests. They replace 91 ODM
      diagnostics and 12 trial generators in `tmp/`.
      [Survey](../tmp/tasks/dev/tmp-audit-1222/README.md#code-to-promote)

## Same-day survey-area recovery

- [WAIT] Check the March 26, 2026 Ironhorse survey for duplicates, then ingest the missing
  files. Compare the 431 images and four positioning files from `nodeodm-images-pvc` with
  current and retained IHV objects. Check renamed files and files inside archives. Use SHA-256
  to check byte matches. Compare capture times and bands for re-encoded images. Copy only
  missing files into the correct capture folder under
  `s3://ihv-cenic/IHV_UPLOAD/_unsorted/M3M/`. Keep the source names and positioning files with
  the capture. Verify the stored objects and the ingestion readback. Use the PVC or its
  verified archive under
  `s3://ihv-cenic/_backups/pvc-archive/v1/ihv-cenic/nodeodm-images-pvc/`.
  [Initial duplicate check](../tmp/tasks/dev/pvc-content-qualification-1211-WMRGDO/nodeodm-etag.log)
  Wait: the second subtask.
  - [x] Check for copies and copy the missing files. No readable bucket holds a copy by name,
        ETag, CaptureUUID, or archive member. On December 12 all 435 files went to
        `IHV_UPLOAD/_unsorted/M3M/DJI_202603261147_001/`, and each readback matched the source
        SHA-256. Image 87 is truncated and has no band images.
        [Record](../tmp/tasks/map/ironhorse-0326-ingest-1212/README.md)
  - [ ] Verify the ingestion readback in the survey journal. At 08:01 UTC on December 13 the
        source review held the folder with `Native inventory family counts differ`. The report
        has 87 RGB images and 86 images for each band, because image 87 has no band images. On
        December 20 we decided that qualification skips an RGB-only image only when it is the
        last capture and has no band images, and the report names it. The code is in
        `odm/survey/source_qualification.py`. `QUALIFICATION_RULES_VERSION` 2 makes the next
        review qualify the held report once more from its stored rows. Check that the report
        names `DJI_20260326115327_0087_D.JPG` in `excluded_trailing_rgb_images`.
        [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
        [Source review](../tmp/tasks/map/ironhorse-0326-ingest-1212/README.md#source-review)
        Version 2 is live since the Dagster rollout of December 23 at 08:37 PT. Next: after the
        next source review, check that the report names the image.

- [WAIT] Resolve the discovery holds that need a source selection. On December 5 the journal
  held 175 sources: 153 not qualified, 10 with too few area families, 2 with too little field
  coverage, 1 with no physical copy, and 7 that need a selection. Qualify complete image
  families, scan selections, and attempt boundaries for each candidate. Admitting a product and
  removing a duplicate copy each need our approval. The October 27 record of the three Big
  route values was not kept. Wait: the subtasks below.
  [Journal snapshot](../tmp/tasks/map/product-availability-1205/README.md)
  [Selections](../tmp/tasks/map/source-selection-1205/README.md)
  - [x] July 13 Big 2 and Big 3: `DJI_202607131059_002` and `DJI_202607131134_003` overlap 98%
        and 100%, a possible repeated attempt. Their union covers 97.6% and 97.7%. Compare
        completeness and image quality, and propose one capture for each Big. Proposal: Big 2
        from `1007_001` and `1059_002` (route 97.6%, 9 of 12 fields complete), and Big 3 from
        `1134_003` alone (route 97.6%, all five fields complete). Both pass the gate.
  - [x] March 26 Big 3 and Big 4: `DJI_202603261335_001` and `DJI_202603261402_002` visit both
        areas in turns. Find the attempt boundaries. The pair covers 0.6% of Big 2, so Big 2 is
        not a candidate for that date. Each capture is one whole attempt of one Big 3 + Big 4
        route. `1402_002` has a blur run, so `1335_001` is the better attempt. Neither has RTK.
  - [x] Admit the July 13 Big 2 and Big 3 selections, and a combined March 26 Big 3 + Big 4
        field product from `1335_001`. We approved all three on December 7. By 19:55 UTC on
        December 8 all three products passed map readback, and public STAC lists them.
        [Selections](../tmp/tasks/map/source-selection-1205/README.md#reviewed-selection-record-on-december-7)
    - [x] Build a reviewed source-selection record that discovery reads, because launch
          exclusions cannot drop a whole area visit. Discovery now reads `source_selections`
          from `survey-area-policy.json`. On the four July 13 reports, a dry run admits Big 2
          from `1007_001` and `1059_002` (route 97.56%) and Big 3 from `1134_003` (route
          97.64%).
    - [x] Deploy the Dagster image with the record. Then add the two July 13 entries to the
          policy, and check that the next tick admits both products. Keep a copy of the old
          policy file. On December 7 the next run admitted both products with the approved
          captures, and both started ODM.
          [Deployment](../tmp/tasks/map/source-selection-1205/README.md#deployment-on-december-7)
    - [x] Check that the July 13 Big 2 and Big 3 products complete, pass map readback, and
          become public. On December 8 both passed map readback, and public STAC lists both:
          Big 3 `32a0a597…` with a route coverage of 97.6%, and Big 2 `6d41a03d…` with 97.56%
          at 13:23 UTC.
          [Big 3](../tmp/tasks/map/source-selection-1205/july13-products-state-0937.json) and
          [Big 2](../tmp/tasks/map/source-selection-1205/README.md#big-2-publication-on-december-8)
    - [x] Add a combined Big 3 + Big 4 area for the March 26 product from `1335_001`. A
          reviewed selection can now name a group of Big routes. On December 8 the policy
          gained the March 26 entry at 09:47 UTC, and the next run admitted product
          `b22371747acc526d` from all 452 families of `1335_001`. Local ODM ended at 19:00 UTC,
          and the COG at 19:44 UTC. The product passed map readback, and public STAC lists it
          with a route coverage of 59.06% of the two routes, as the dry run measured.
          [Publication](../tmp/tasks/map/march26-route-group-1208/README.md#publication)
  - [x] Decide what to do with the public raster `derived-odm-202603261402-002`. It comes from
        `1402_002`, the March 26 attempt with a blur run. Since December 8 public STAC also
        lists the Big 3 + Big 4 product `b22371747acc526d` from the better attempt `1335_001`.
        On December 20 we decided to remove its public STAC item and keep the COG. At 07:17 UTC
        an audited transaction deleted the item. Public search and the item URL no longer
        return it, and the COG still reads.
        [Removal](../tmp/tasks/map/stac-unlist-1402-1220/README.md)
  - [x] June 26 Ca–Cc: `DJI_202606261026_001` and `DJI_202606261057_002` each exist under
        `IHV/SORTED/` and `IHV_UPLOAD/_unsorted/`. Compare the two copies object by object. On
        December 5 both captures held only MP4 video and SRT files, so neither is a mapping
        source. Discovery held them as a conflict because neither copy had images. The fix
        holds them as absent after the next Dagster deploy. Its verified review image is
        `ihv-map-dagster@sha256:7c7efc1637c8…`.
        [Comparison](../tmp/tasks/map/june26-copies-1205/README.md)
  - [x] Each June 26 sorted copy is missing one `F` video. The unsorted copy holds only a 1 GiB
        partial chunk of that video, and the cards no longer hold them. On December 20 a carve
        of the H.264 samples gave a 139.8 s clip of each chunk with no decode errors. Each clip
        is stored beside its chunk as `<chunk>.carved.mp4`, and the chunks stay. `untrunc` had
        recovered one frame. [Recovery](../tmp/tasks/map/june26-untrunc-1220/README.md)
  - [WAIT] Delete the two one-frame `<chunk>.untrunc.mp4` objects of the first June 26
    `untrunc` run. [Recovery](../tmp/tasks/map/june26-untrunc-1220/README.md#open-items) Wait:
    our approval of each deletion.

- [WAIT] Qualify same-day survey-area recovery for new sources. Preserve the published
  September 25 Big 1–4 products and their recorded visual acceptance limits.
  [Published products](../CHANGELOG.md#2026-10-29) Wait: a new Big source.
  - [x] Qualify detection of incomplete captures, continuations, and restarted attempts.
        Compare ordered captures, route progress, coverage, overlap, and image quality. Keep
        repeated attempts separate until selection. Keep missing evidence unknown and reject
        partial captures as complete areas. On December 5 a capture-by-capture check of July 13
        and March 26 found a continuation, a restart, and two whole repeated attempts.
        Discovery held each one for a selection and admitted no partial capture as a complete
        area. A 1 m raster check matched the journal coverage within 0.01 points.
        [Selections](../tmp/tasks/map/source-selection-1205/README.md)
  - [WAIT] Review edge images and source compatibility. Measure individual and union coverage
    without double-counting overlap. Verify native geometry and valid coverage for each bounded
    area plan before catalog publication. Wait: a new Big source. The newest source is from
    September 25.

- [x] Decide whether discovery holds a route group whose visit includes a whole visit of
      another Big route. The group keeps a pass over another route as context, with no size
      limit, and that pass can also form its own product. On March 26 the pass over Big 2 is 9
      of 452 families, and Big 2 stays held. Decision: no hold. A route group exists only
      through a reviewed selection, and that review checks the attempt boundaries of each
      capture. A family count cannot tell a crossing from a whole visit, because the March 26
      crossing already has 9 families, three times the minimum visit.
      [Route groups](../tmp/tasks/map/march26-route-group-1208/README.md#review)

- [x] Split `tests/ingestion/odm/survey/test_area_pipeline.py` by owner. It held 584 lines
      before the route groups and 619 after them. The policy and reviewed-record tests moved to
      `tests/ingestion/odm/survey/test_area_policy.py` (162 lines), and the tick context and
      policy helpers to `tests/support/survey_area_pipeline_support.py`. The pipeline tests now
      hold 439 lines, and the same 37 tests pass.

- [x] Move `_inputs` from `tests/ingestion/odm/survey/test_area_planning.py` to
      `tests/support`. Done on December 8: `planning_inputs` in
      `tests/support/survey_area_planning_support.py`. The pipeline tests now also pass with
      `--import-mode=importlib`.

- [x] Keep a dataset that we removed from public STAC out of it when a pipeline write rebuilds
      its item. On December 20 a dataset record field `stac_listed: false` made
      `_write_stac_snapshot` skip the item, and a re-registration keeps the saved value. At
      14:48 UTC audit row 6830 set the field on `derived-odm-202603261402-002`.
      [Removal](../tmp/tasks/map/stac-unlist-1402-1220/README.md) The Dagster rollout of
      December 23 at 08:37 PT put the change to the pipeline writes live.

## Sensor charts and map overlays

- [WAIT] Add linked sensor charts and optional map overlays with Apache ECharts and MapLibre.
  Wait: the per-alias ring and the later spatial overlays below.
  - [x] Define the sensor data contract and shared controls. Readings and charts must be
        public. Keep query credentials and the alias key on the server.
    - [x] Resolve map inventory IDs and reading identities through an approved public or
          authenticated contract. Preserve public API privacy limits. The browser keeps only
          `device_name`, `block`, and `label`. All 41 map sensors match an inventory device
          name.
    - [x] Serve alias identities in one small API response, so the browser can omit per-reading
          metadata. `/anonymous/v1/sensors` lists each inventory alias with its device name,
          block, and label. The API image `ac5efa52` and the map frontend use it since
          December 4. [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
    - [x] Share measurement, time window, aggregation, sensor selection, units, and color scale
          between charts and overlays.
      - [x] Share the measurement, time window, and statistic. While the map colors by a
            reading, a chart opens with its settings. Each load, and each statistic change
            after a load, moves the map to the chart settings. The map keeps **Latest**, which
            has no chart interval statistic. Units follow the measurement, because the chart
            and the map take them from one list. The map summarizes the whole window, so the
            chart interval has no map setting.
            [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
      - [x] Share sensor selection and the color scale. Highlight the charted sensors on the
            map, and show the map color scale beside the chart values. A ring in its chart line
            color marks each charted device until **Clear the rings**. When the map colors the
            loaded window, the chart shows the map legend and each device's map value and
            color. [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
  - [x] Add Apache ECharts for sensor history and comparison.
    - [x] Open a chart panel from a sensor or block selection. Compare sensors and historical
          windows with clear units. A history button beside each sensor and sensor group
          selects the matching aliases.
          [Live check](../tmp/tasks/map/sensor-history-focus-1204/)
    - [x] Show missing readings as gaps. Mark stale data and show the observation time.
    - [x] Overlay two historical windows of the same sensors in one chart. **Compare with**
          adds the same sensors 1, 7, or 28 days earlier as dashed lines.
          [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
  - [WAIT] Add sensor overlays through native MapLibre layers. Wait: the per-alias ring below.
    - [x] Color sensor markers by the selected reading or statistic. Shade vineyard blocks
          using defined same-unit summaries. **Color by** colors the markers by the latest
          reading, mean, minimum, or maximum of the last 24 hours. Each block combines the
          selected statistic across its devices. A colored marker draws above a gray marker at
          the same position. [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
    - [x] Keep the basemap vineyard green from showing through blocks without readings. The
          basemap turns gray while an overlay shows, also after a basemap switch, and its
          colors return when the overlay clears.
    - [x] Stop the console errors after a basemap switch. The catalog visibility and opacity
          effect styled imagery layers before `style.load` added them again. One switch logged
          300 errors. `applyCatalogRasterState` now skips absent layers. Production image
          `sha256:5e024955` logged no errors or warnings in five switches on 2026-12-05 00:22
          UTC, also with **Color by** on.
    - [x] Add layer toggles, opacity, and a legend with a stable color scale. Keep labels
          visible above imagery and overlays. Each layer has a visibility toggle and opacity.
          The legend scale comes from all map sensors, so it stays the same when sensors are
          hidden. Labels and markers draw above imagery and block shading.
          [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
    - [WAIT] Give each charted alias its own map mark. A device with more than one charted
      alias gets one ring in the color of its first alias, so its other chart lines have no
      matching map color. Aliases carry no probe key, and probes share a position, so use one
      concentric ring for each extra alias. Wait: a public device with more than one alias. On
      2026-12-05 each of the 26 public aliases had its own device name.
    - [x] Connect overlays to the shared time controls. Open matching chart history when a
          sensor or block is selected. A click on a sensor marker opens the history of all
          linked devices at that point. A click on a vineyard block opens the history of its
          sensors, but only while **Color by** shades the blocks. While the map colors by a
          reading, a history panel with a map focus loads the map measurement and window at
          once. This also applies to the group buttons in **Sensors**. A chart load of the
          window that the map shows keeps the map on the default window.
          [Live check](../tmp/tasks/map/sensor-overlay-live-1204/)
  - [WAIT] Keep support for later spatial overlays. Wait: the two subitems below.
    - [WAIT] Define optional interpolated surfaces and contours with an explicit spatial
      method, coverage limits, and uncertainty. Label estimated values separately from
      measurements. Draw a surface only inside one vineyard block, from at least three sensors
      of one measurement at separate positions. Wait: a block that meets this rule. On
      2026-12-05 no block had more than two public devices of one type.
    - [WAIT] Evaluate deck.gl only when native MapLibre layers cannot meet a defined overlay
      requirement. Check MapLibre compatibility and layer order. Wait: such a requirement. The
      current overlays use native circle and fill layers.
  - [x] Verify the charts and overlays with real sensor data.
        [Evidence](../tmp/tasks/map/sensor-verify-1205/)
    - [x] Check sensor identity, units, aggregation, missing readings, stale readings, and
          chart/map selection across representative time windows. The check found the matric
          decoder fault in `sensors/TODO.md`. P and Cc lost readings below 10 °C.
    - [x] Check mobile layouts, accessible controls, loading and error states, query volume,
          and rendering performance. Table headers now break only between words. A partial
          history warning now names its newest loaded reading, because the API returns the
          oldest readings first.
    - [x] Update the map guide with verified chart and overlay capabilities after
          implementation.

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

## Priority Tasks

- [SKIP] Recover the two missing March 25 M3M D videos only if a clip is needed or an original
  backup surfaces. Preserve the existing chunks and source folders. Blocker: the original
  videos are missing. Only the Nextcloud owner can check the trash or supply a backup.
  - [SKIP] Obtain an owner-side Nextcloud trash check or a backup for `DJI_202603251241_001`
    and `DJI_202603251254_002`. The Mac Studio deleted the first video
    (`DJI_20260325124259_0001_D_point0.MP4`, 3,759,664,217 bytes) on the server at 20:42:43 UTC
    on March 25, so the owner's trash can hold it. After its upload, the server listed only
    chunk-named pieces of the second video. S3 never held either video, so bucket versioning
    cannot restore them.
    [Log review](../tmp/tasks/dev/pass6-followups-1213/mac/nextcloud-originals-1214.md)
    Blocker: only the Nextcloud owner can check the trash or supply a backup.
  - [WAIT] Verify complete video bytes and reconcile the second video's four-part upload before
    clearing the integrity holds or moving folders.
    [Recovery audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/MARCH25_VIDEO_RECOVERY_AUDIT.md)
    Wait: the owner-side trash check or backup above.

- [WAIT] Validate the quality-focused ODM policy on new RGB and multispectral work. Record RTK
  solution and correction age. Base holds on position conflicts and the quality gates. Keep
  absolute accuracy unverified until surveyed checks pass. Wait: the subtasks below.
  - [WAIT] If the temporary workspace audit becomes maintained, use one owner for COPY
    selection and file classification. Test raw-image, startup-created, and mounted files.
    Wait: a decision to maintain the temporary workspace audit.
  - [WAIT] Verify the unchanged profile on the next independent eligible RGB and multispectral
    captures. Check source eligibility, spatial overlap, companion scans, row detail, and band
    alignment.
    [Cross-set review](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_CROSS_SET_REVIEW_2026-10-16.md)
    Wait: the next independent eligible RGB and multispectral captures.
    - [WAIT] If the temporary source auditor becomes maintained, reuse native transfer
      selection and test plain and suffixed band filenames. Wait: a decision to maintain the
      temporary source auditor.
  - [WAIT] Verify admitted Jobs use the deployed dense, calibration, GSD, memory, time, shot,
    GPS-error, and boundary-pixel gates in both modalities. Multispectral passed on December 5.
    The June 8 Big 2 ODM log shows `feature_quality: high`, `pc_quality: high`,
    `radiometric_calibration: camera`, `orthophoto_resolution: 0.1`, `ignore_gsd: False`, and
    `gps_accuracy: 3`. The kept June 17 Big 1 Job has 32 CPUs, 320 GiB memory, and a 48-hour
    deadline. The 99% boundary-pixel gate passed for all 57 products.
    [ODM log](../tmp/tasks/dev/june8-big2-retry-20261205/processor.log) Wait: the first
    admitted RGB Job.
  - [WAIT] Compare gaps, row geometry, and band alignment with source images and retained
    products. Keep source-position, public-metadata, raster-quality, and checkpoint checks
    open.
    [Native qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md)
    Wait: the subtask below.
    - [WAIT] Resolve northern NIR support and row variation. Complete RGB and full-scene
      checks. On December 21 the June 22 Big 2 band check found NIR best on its own band in 98%
      of the northern shots, with one fixed offset for each band camera.
      [Band check](../tmp/tasks/map/big2-grouped-trial-1220/README.md#band-check) Wait: the
      first admitted RGB Job.
  - [SKIP] Obtain surveyed checkpoints. Measure horizontal and vertical residuals and approve
    an accuracy threshold before an absolute accuracy claim. Blocker: surveyed checkpoints need
    a survey at the site.
  - [WAIT] Verify that public sorted-ODM STAC metadata marks absolute accuracy as unverified.
    Wait: the RGB check below.
    - [WAIT] Check the first automatically published RGB product. On December 5 three public
      multispectral items had `absolute_accuracy_status: unverified`.
      [Readback](../tmp/tasks/map/stac-readback-1205/README.md) Wait: the first automatically
      published RGB product.
  - [WAIT] Add source RTK solution and correction-age summaries to future products. Wait: the
    RGB check below.
    [RTK and GCP audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_RTK_GCP_AUDIT.md)
    - [WAIT] Verify the summary on the next admitted public RGB STAC product. On December 5
      three public multispectral items had `source_rtk_summary`.
      [Readback](../tmp/tasks/map/stac-readback-1205/README.md) Wait: the next admitted public
      RGB product.

- [x] Diagnose the concurrent RGB processor and controller failures. Recover termination or
      host evidence for `k8s-chase-ci-02.calit2.optiputer.net` near `2026-10-15T02:49Z`. Verify
      placement and scratch access for an isolated full-source trial. Capture Pod termination
      details before they expire. Preserve the original Jobs, shared logs, source-position
      hold, and final quality gates.
      [Native failure record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md)
      We approved an isolated full-source RGB trial on December 20. On December 4 no October 15
      Pod remained, and the namespace cannot read host logs. Only a new trial with failure
      capture can supply evidence. The first trial run on December 21 fetched no image, because
      its pattern missed the UgCS point suffix of the RGB names. We fixed the pattern, made the
      fetch stop on an empty source, and created `trial-july3-bnorth-rgb-full-1220-v2` at 14:36
      UTC with production options. Done December 21: the trial passed all gates on
      `k8s-haosu-09.sdsc.optiputer.net`. ODM exited 0 after 4,986 s, one reconstruction holds
      all 354 images, and B North has 99.992% valid pixels. In October the processor and its
      controller failed within two seconds on one host, during georeferencing, which this run
      passed. That fits a host event, but the namespace cannot read the host logs, so we close
      the diagnosis as not reproduced. Failed map Jobs now leave logs in the failed-Job
      archive.
      [Trial record](../tmp/tasks/map/july3-rgb-full-trial-1221/README.md#run-2-result-all-gates-pass)
      [Trial generator](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#incremental-sfm-with-corrected-priors)

- [WAIT] Resolve June 22 Big 2 shot loss and raster variation before another full spectral
  trial. Use the reviewed 3,076-image grouped plan. Resolve northern NIR support and row
  variation. Preserve both source folders, the current gates, native output, and retained
  products. The grouped plan's metadata preflight passed on October 15, and the journal keeps
  the June 22 Big 2 operator hold. The next step is a full grouped trial with 32 CPUs, 320 GiB,
  and up to 48 hours.
  [Spectral qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_SPECTRAL_FOLLOWUP_2026-10-15.md)
  We approved the full grouped trial on December 20.
  [Decisions](../tmp/tasks/dev/decisions-1220/README.md) We created the trial
  `trial-big2-grouped-full-1220` with production options at 05:23 UTC on December 21, after
  August 7 v3 ended. It kept 764 of 769 shots in one component, and 99.999% of Big 2 is valid,
  so it passes the 99% gate. 19 sparse points are extreme, but the geometry guard passed and
  they did not reach the mesh. The band check found correct bands and good NIR support in the
  north. 21% of shots match the native G image poorly, mostly in the west and south-central
  rows. The 5 missing shots have 10,472 to 15,000 features each, but 0 to 81 verified matches.
  They are not blurred. Their G images hold fine texture with no row direction. They cost no
  coverage, so no ODM option changes.
  [Match check](../tmp/tasks/map/big2-grouped-trial-1220/README.md#match-check) Wait: our
  visual review of the orthophoto for row variation.
  [Trial record](../tmp/tasks/map/big2-grouped-trial-1220/README.md)

- [WAIT] Resolve July 3 B-North RGB northeast texture stretching before visual release. Resume
  only on request. Keep the RGB output held and preserve the public Multispectral NDVI layer,
  original imagery, outputs, and catalog records. Both products use nadir source
  `DJI_202607031154_002`.
  [Source verification](../tmp/tasks/map/july3-bnorth-source-20261125-DkDe3m/README.md) and
  [fixed-crop comparison](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/rgb-texture-comparison-2026-10-15/README.md).
  We resumed this work on December 20. [Decisions](../tmp/tasks/dev/decisions-1220/README.md)
  Wait: the subtask below.
  - [WAIT] Resolve surface-model support and source admission before a full-scene trial. Test a
    3D surface from the retained normal-bearing points. Verify visible upper-face labels and UV
    mapping on the retained grid. Exclude hidden faces from visible smear and reject uncovered
    upper faces. Keep photographic controls and verify correspondence over changed areas.
    Missing or untextured areas fail repair. Maintain the source-position and publication
    holds. [Surface and photographic controls](../CHANGELOG.md#2026-10-16) We resumed the July
    3 B-North RGB work on December 20. That day a visible-upper-face check found the grid face
    at every window pixel of both retained meshes, with the same pixel counts, controls, and
    verdicts. texrecon picks different views between runs (14% of candidate faces), so a 3D
    candidate needs the baseline in the same Job and three texture runs of each. A screened
    Poisson surface from the 496,320-point crop then removed the stretch in all three regions
    (0.04%, 0.11%, and 0.08%) and fit the controls better, but it leaves 3.48 m² of the window
    without surface. The fused cloud already has no points there, although the cameras saw that
    ground. The gap is one corner of a 32.6 m² void over ordinary vine rows. In the 13 kept
    depth maps that see it, 8.7% of void pixels have a depth, against 41.3% of the ground
    around it, and most void depths are wrong. So depth estimation lost that ground, and
    neighbor support explains only part of it (median 4 supported views against 6). A depth
    rerun with chosen neighbors for those 13 views gave 6 times more void pixels with a ground
    depth (15.4% against 2.5%), still half the control rate. With the depth-map filter off, the
    void gained no ground. A full dense step with those neighbors put fused ground in 1,502 of
    the 3,255 void cells, against 52 before, but lost ground in 45% of the control ring. Run 3
    added only those 27,218 void points to the run-2 crop. Its Poisson surface has a face at
    every window pixel, against 140,957 pixels without one in run 2. The smear regions stay
    below 1% and the controls pass. On December 22 a read of the run-2 full trial of December
    21 found ground in the void: its largest empty area in the window is 2.1 m², against 32.6
    m² in October. Its orthophoto has no stretch on the north-east edge or in the window, apart
    from short streaks near shadows. So the October neighbor choice made the void, and the
    planned Poisson trial is not needed. Wait: our visual review of the run-2 orthophoto, and
    our choice to replace the held RGB product with it.
    [Plan and results](../tmp/tasks/map/july3-surface-1220/README.md),
    [run 2 over the void](../tmp/tasks/map/july3-surface-1220/README.md#run-2-of-the-full-trial-over-the-void-december-22)

- [WAIT] Resolve the August 7 B-North pre-mesh geometry hold before another full trial.
  Preserve the failed processor and checkpoint. Qualify an isolated full-source repair. Keep
  the extent guard, source-position hold, and public quality checks.
  [Native geometry evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md)
  On December 5 a rerun of the sparse step on the checkpoint split it into 13 components
  (largest 103 of 291 shots), and no traced point became extreme. 36 of the 72 tracks entered
  at ground level with ray angles near 15°. So the extreme points come from the original shot
  poses, and a point filter cannot repair them.
  [Bundle trace](../tmp/tasks/map/aug7-bundle-trace-1205/README.md) We approved an isolated
  full-source repair trial (32 CPU, 320 GiB, up to 48 hours) on December 20.
  [Decisions](../tmp/tasks/dev/decisions-1220/README.md) Two sparse sweeps on the checkpoint
  chose triangulation with a 5° minimum ray angle: one component, all 306 shots, and no extreme
  point. The trial Job `trial-aug7-bnorth-full-1220` ran on December 20, but 154 of 307 cameras
  looked up and only 12.33% of B North has valid pixels. ODM 3.6.2 adds the DJI return-leg
  gimbal roll of 180° to a heading that already holds the turn. With corrected priors a sweep
  put all 306 cameras above the ground. Trial v2 `trial-aug7-bnorth-full-1220-v2` patched
  `photo.py`, and all 306 cameras looked down. But the default triangulation threshold of 0.006
  kept only 3,589 points, so its orthophoto covers less than a tenth of B North. In a threshold
  sweep, 0.06 with a 3° minimum ray angle is the first setting where the median shot has more
  than 1,000 reconstructed observations, with 2 extreme points of 147,947. Trial v3
  `trial-aug7-bnorth-full-1220-v3` with that setting ended at 05:12 UTC on December 21. It
  keeps all 306 shots in one model with 144,134 points, 4 of them extreme, and every camera
  looks down. Its orthophoto covers all of B North, and 99.59% of the block is valid, so it
  passes the 99% gate. The 117 invalid m² lie in 4 edge regions on the west outline. The ODM
  report preview shows two blurred patches, bent rows near some seams, and streaks along the
  south edge, which the pixel gate does not measure.
  [Trial record](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#result-b-north-passes-the-pixel-gate-visual-defects-remain)
  On December 21 a review page put the three orthophotos next to the published July 3 maps,
  whose rows run straight north–south. The v3 bundle adjustment had turned the cameras a median
  of 20.8° from the DJI tag heading, so the rows bend at each seam.
  [Review page](../tmp/tasks/map/aug7-ortho-review-1221/README.md),
  [heading check](../tmp/tasks/map/aug7-heading-check-1221/README.md) On December 22 our review
  of the `prior` layer confirmed the recipe of December 21, the frame fix with the 2° rotation
  prior, and we rejected v3: its orthophoto is warped and unusable. `prior` is the best output
  on every measure and passes both v3 gates (subtask below), so we chose to publish it. Job
  `aug7-bnorth-publish-1222` published its COG at 16:26 UTC on December 22, with the trial
  outputs and source evidence under `derivatives/odm/`, and left the October checkpoint
  unchanged (3,651 objects). TiTiler serves it, and the registration dry run passed with no
  position hold. It sits about 1.1 m from the June 12 map, normal for its single-point GNSS.
  Wait: our confirmation in this session to register the map in the live catalog.
  [Best-output check](../tmp/tasks/map/aug7-best-check-1222/README.md)
  - [x] Compare the v3 orthophoto bands with native source images, and locate the blurred
        patches, bent rows, and south-edge streaks on the surface model. On December 21 the
        bands proved correct in the 206 well-matched shots, and ODM aligned them with one fixed
        image offset for each band camera. 98 shots match the native G image poorly, mostly in
        the west half. Most of them sit near deep pits of the 2.5D mesh: 17,437 vertices lie
        more than 20 m below the median height. The pits explain the bent rows and south-edge
        streaks, but not the smooth blurred patches.
        [Band check](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#band-comparison-and-surface-check)
  - [x] Run trial v4: v3 with `--feature-quality ultra`. A probe showed that a stricter point
        filter keeps 96% of the mesh pits, and the pits sit in dense-cloud gaps.
        Full-resolution features should lengthen the sparse tracks that OpenMVS needs to choose
        neighbor views. Gates: at least 290 fused depth maps, dense coverage of 0.9 or more in
        95% of shots, and a G peak NCC of 0.7 or more in 90% of shots, with the v3 gates. Trial
        v4 ended at 13:52 UTC on December 21 and failed the first gate. OpenMVS selected 222
        images (v3: 278) and fused 176 depth maps (v3: 247). The median image detected more
        features, but half as many entered the model, and the model kept 302 of 306 shots with
        88,307 points (v3: 144,134).
        [Trial v4 result](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#result-full-resolution-features-thin-the-model)
  - [x] Find which images OpenMVS leaves out of the v3 dense step and why. On December 21 the
        59 images without a depth map had a median of 7 reconstructed observations, against
        1,363. Their robust matches fit one motion but not the model pose: beyond about 6 m
        most matches are false, most likely because the rows repeat. An image with no partner
        closer than about 6 m keeps almost no tracks. The false matches also leave sparse
        points 3 m or more under their surroundings. A sweep that drops pairs more than 8 m
        apart removes 91% of those points, but 39 shots leave the model. So the capture, not a
        sparse setting, limits the dense step.
        [Analysis](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#images-without-a-depth-map-in-v3)
  - [x] Test a surface change on the v3 outputs that keeps the 2.5D mesh out of pits where a
        dense-cloud gap holds a few wrong points, before another full trial. A filter that
        drops each point more than 4 m under the median surface within 12.5 m removes 51% of
        the pit cells and 80% of the cells more than 20 m low, and it drops 1.16% of the
        points. Done December 21: `trial-aug7-bnorth-surface-1221` copied the v3 workspace,
        wrote the filtered cloud, and reran ODM from odm_meshing in 2,151 s. Faces that span
        more than 10 m fell from 2,285 to 413, but only 68.1% of shots match the native G image
        well (v3: 68%, gate: 90%). The 2.5D mesh keeps the highest point in each DSM cell, so a
        deep point matters only where a cell has no higher point.
        [Surface trial result](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#surface-trial-result-pits-go-matches-stay),
        [filter check](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#local-low-point-filter),
        [match distance sweep](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#match-distance-sweep)
  - [x] Test a finer 2.5D mesh on the filtered cloud. dem2mesh cut the 139,557,748-vertex DSM
        of the surface trial to the default `mesh_size` of 200,000, so faces near 0.54 m bridge
        the canopy and the row gaps. Done December 21: `trial-aug7-bnorth-mesh1m-1221` with
        `--mesh-size 1000000` ran ODM in 807 s, and 69.7% of shots match well (gate: 90%). Shot
        support decides most matches: 32 of the 42 shots with fewer than 20 sparse observations
        are poor, against 17 of 158 with 1,000 or more. Even if every shot with a depth map
        matched, only 81.2% would pass, so no surface setting can pass this gate with this
        capture.
        [Mesh size trial result](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#mesh-size-trial-result-shot-support-limits-the-match)
  - [x] Rerun the v3 bundle adjustment with a heading prior from the DJI gimbal tags, then
        rerun ODM from the dense step in an isolated trial. Done December 22. The v3 start
        headings were 32.8° off, because ODM `compute_opk` builds north in ECEF, and bundle
        adjustment corrected only some shots. ODM 3.6.2 OpenSfM also adds no rotation prior,
        and its pan and roll priors give 0 for a nadir shot. Our layer image `ihv-odm` takes
        the heading from the gimbal yaw, fixes the OPK frame, and adds a rotation prior through
        a fixed anchor ([image notes](../ingestion/odm/image/README.md)). On December 21 both
        sparse trials on copies of v3 passed the heading gate: corrected start poses alone put
        99.4% of shots within 3° of the tags (median −1.2°), and with
        `ihv_rotation_prior_sd_degrees: 2` 100% (median −0.4°). In the flat-plane check both
        give north–south rows that continue across seams. The `prior` dense trial (ODM from
        openmvs) gives straight north–south rows across the whole orthophoto. Gate: straight
        rows in the orthophoto. On December 22 our review of the `prior` layer passed the gate
        and confirmed the frame fix with the 2° prior, which we adopted on December 21. The
        `start` dense trial also ran, from 00:08 to 01:07 UTC on December 22, and ODM exited 0.
        We did not review it, because the choice no longer depends on it.
        [Heading check](../tmp/tasks/map/aug7-heading-check-1221/README.md),
        [layer image record](../tmp/tasks/map/odm-heading-layer-1221/README.md#dense-trials)
  - [WAIT] Put the DJI roll fix, the OPK frame fix with the 2° rotation prior, and the
    triangulation setting (3° minimum ray angle, threshold 0.06) into the production direct ODM
    path for triangulation runs, with tests. `gen_trial.py` patches ODM 3.6.2 `photo.py` and
    the OpenSfM config only inside trial Jobs, and production chooses options only by asset
    class. The `ihv-odm` layer image now holds the roll fix and takes OpenSfM lines from
    `IHV_OPENSFM_CONFIG`. On December 21 we found the flipped priors in 93 of 100 ODM metadata
    caches, every M3M set we processed. But incremental SfM, the only production algorithm,
    picks the same candidate pairs with corrected priors in all 79 distinct sets, so no other
    set needs the port or a rerun.
    [Reach check](../tmp/tasks/map/dji-roll-reach-1221/README.md) On December 22 our review
    confirmed the heading settings of December 21: the frame fix with
    `ihv_rotation_prior_sd_degrees: 2`. The band comparison found correct bands and dense-cloud
    gaps under the bent rows.
    [Band check](../tmp/tasks/map/aug7-full-source-trial-1220/README.md#band-comparison-and-surface-check)
    The port must take `ingestion/odm/image/ihv_rotation_prior.py` with the sign fix of
    `d211c51ac`. The earlier module held each camera at the transpose of its prior, and only a
    nadir rotation equals its transpose.
    [Oblique trials](../tmp/tasks/map/catalog-quality-1222/README.md#oblique-trials) On
    December 22 we scoped the port read-only: production runs the stock ODM image with options
    by asset class only. On December 22 we chose a pinned `ihv-odm` for every direct Job, the
    recipe by default for nadir M3M multispectral sets, and a measured offset that production
    applies only within the limits of a straightforward correction, with a review flag
    otherwise. The gate, the heading check, and the offset now live in `ingestion/odm/image/`
    with tests, and the layer image copies them. Every direct Job now pins
    `ihv-odm@sha256:0e719caf…`, and a multispectral processor on prepared metadata runs the
    recipe. We rolled out the Dagster image on December 23 at 08:37 PT, with no run in flight.
    Wait: our approval to qualify one small nadir set through Dagster.
    [Port plan](../tmp/tasks/map/odm-production-port-1222/README.md#answers-of-december-22)
  - [x] Run the v3 gates on the `prior` orthophoto: 99% valid pixels on B North, and a G peak
        NCC of 0.7 or more in 90% of shots against the native G image. Done December 22:
        99.987% of B North is valid (3.785 m² in 3 edge regions, none inside), and 297 of 306
        shots (97.1%) have a G peak NCC of 0.7 or more, median 0.963.
        [Layer image record](../tmp/tasks/map/odm-heading-layer-1221/README.md#dense-trials),
        [best-output check](../tmp/tasks/map/aug7-best-check-1222/README.md)

- [/] Rerun a published set through the Dagster batch, and swap the public record after our
  review. On December 23 we added the rerun owner. A rerun entry goes beside the published map.
  Its outputs go below `derivatives/odm-<token>/` of the set, and its record registers
  unlisted. A promotion lists the rerun after a clean quality review, or a flagged one that we
  accept. The published record stays in the catalog, unlisted and marked `superseded_by`, and
  its STAC item moves to an archive collection. On December 24 we chose to run reruns and their
  promotion in the Dagster pipeline, so each change gets an end-to-end test in production.
  `map_direct_odm_rerun_job` adds the reruns of its run config, the batch tick promotes a clean
  rerun with `auto_promote: true`, and `map_direct_odm_promote_job` promotes a held rerun after
  our review. The three jobs run one at a time. The `rerun_batch` command stays as a fallback
  for a recovery. On December 24 the first production run refused all 16 requests. 15 entries
  of December 12 named their sets in the legacy tree `IHV_UPLOAD/_sorted_data/`, and the
  current plan gives Ca-Cc 2026-05-29 `_007` the block `Ca+Cb+Cc`, so its old ID found no set.
  A rerun now reads the current sorted folder of the set from its catalog source record and the
  metadata report, and it finds the published map in the catalog. Next: land the fix, roll the
  Dagster image out, and launch the 16 reruns again, Ca-Cc 2026-05-29 `_007` first.
  [Rerun a published set](SCALEODM.md#rerun-a-published-set)

- [/] Regenerate the published ODM sets whose camera poses disagree with the DJI tags. The
  recipe (`ihv-odm`, triangulation from gimbal-tag start poses, 2° heading prior) holds the
  cameras to the tags, so a set whose tags drift also needs a heading offset at the dataset
  stage. The pose gate tests each set against a heading line over capture time. Each
  replacement keeps an archive copy of the published prefix. We published the H2 2025-08-29
  `_006` and `_005` maps on December 21 (both stay hidden in the map UI, under 50 m), and the
  Ca-Cc 2026-08-07 `_001` and Cd 2025-12-13 repair reruns and the Big 2026-07-27 joint map on
  December 22. On December 22 we also chose to rerun the 14 oblique maps of the survey and put
  them on hold until then. The three oblique qualifiers failed: the prior held each oblique
  camera at the transpose of its tag rotation, a sign fault that nadir rotations hide. On the
  fixed image the Cd 2025-12-17 `_015` qualifier passed: 0 of 56 cameras over 20° from the tag,
  median 1.3° (34.4° before). Each other oblique set now runs alone on that image, in two
  waves. For Cd 2025-12-17 we then add one combined run, chosen on the measured footprints for
  the most coverage with the least overlap. For other days, combine same-day sets of one block
  and one camera setting, but keep two sets apart when they overlap by more than 50%, or by
  more than 20% while the second adds less than 20% new coverage. All 6 wave 1 sets and all 7
  wave 2 sets pass, with rows that match the clean maps of their blocks. The combined Cd
  2025-12-17 run `-r3` ended on December 23 at 01:08 PT, without the two home shots of `_011`.
  It placed 2,004 of 2,061 shots, all within 8.4° of their tags, and its rows run at 29.5°. It
  has 8 small patches of smooth fill (about 10 m²) in one area in the north middle of the
  block, and the single maps have none
  ([result](../tmp/tasks/map/catalog-quality-1222/README.md#combined-cd-result)). The single
  `_011` trial placed both home shots, so a `_011` replacement needs a rerun without them. We
  published the combined map on December 23 at 04:15 PT, with 96.84% of Cd covered
  ([publish](../tmp/tasks/map/catalog-quality-1222/README.md#combined-cd-publish)). On December
  22 we chose to apply the heading correction automatically and to flag each set that is not a
  straightforward correction for our review
  ([port plan](../tmp/tasks/map/odm-production-port-1222/README.md#answers-of-december-22)). On
  December 23 at 23:20 PT we chose to rerun and replace all 14 held oblique maps through the
  production batch, each with the heading correction. `rerun_batch add --allow-oblique` admits
  an oblique set, and the pose recipe of an oblique set measures its offset on a first
  triangulation pass. `--heading-offset` sets the offset of a set that stops for review. A
  rerun reads its set from the current sorted folder and the metadata report, so entries with
  the old `IHV_UPLOAD/_sorted_data/` prefix work. The first launch on December 24 refused all
  requests on those old prefixes, and c00cf6bf3 fixes it. The second launch, `d62953e0`, added
  12 of 16 reruns. E 2025-12-13 `_001` and `_002` and Ce 2025-12-16 `_005` stopped because each
  source also has a `-alternate` map, and a rerun now replaces both maps. The 12 added reruns
  then stopped at the metadata step, because each capture also has an RGB JPG and no entry had
  the four-band selection. A rerun now downloads only the band TIFFs, with the count from the
  report's file rows, and run 999473a0 added all 15 again under new tokens. H5 2025-12-16
  `_010` and Cd 2025-12-17 `_015` then failed the 90% coverage floor, because they map part of
  their blocks, as do the maps that they replace. Now a rerun is held to the map that it
  replaces, less 5% of the old fraction. Next: when that review is live, launch
  `map_direct_odm_requeue_publication_job` for those two entries, and for Cd `_012`, `_013`,
  `_014` and E 2025-12-13 `_002` if the floor fails them first, then review each held one.
  [Requeue config](../tmp/tasks/map/reruns-1224/requeue-coverage-config.json),
  [Reruns](../tmp/tasks/map/reruns-1224/)
  [Catalog survey](../tmp/tasks/map/catalog-heading-survey-1221/README.md),
  [trials](../tmp/tasks/map/catalog-pose-trial-1221/README.md),
  [holds](../tmp/tasks/map/catalog-quality-1222/README.md#holds-on-the-oblique-maps)

- [/] Choose the mesh size of new ODM maps. On December 31 a mesh of 1,000,000 vertices, five
  times the ODM default, left less ground of Cd 2025-12-17 without a photo texture (20.1 m²
  against 51.4 m²) and filled the hole of its rerun. Its products stage used about the same
  memory (127 GiB against 126 GiB). We chose the finer mesh for the Cd map, and a comparison on
  summer sets before it becomes the default. Rerun requests now take `odm_mesh_size`, and
  `reuse_workspace_of` starts a rerun at the products stage from the upload of a completed run,
  so the default mesh can come from the same workspace. On December 31 we started full reruns
  with every fix and the finer mesh (`finemesh-1231`). H4 2026-07-27 and B North 2026-08-17
  stopped at the pose gate on the kept share, and B North 2026-06-12 stopped on a camera clock
  step, so B North 2026-06-05 and P+Q 2026-07-15 took their places. Each completed set gets a
  second rerun from its upload with the default mesh (`basemesh-1231`), and a local review page
  compares the pair. In H2 2026-07-22 both meshes cover 99.41% with no hole. In F 2026-08-17
  the default mesh leaves a hole of 154 m² where no photo saw the ground, and the finer mesh
  paints it grey. In P+Q 2026-07-15 and B North 2026-06-05 the two meshes cover the same
  ground. On December 31 the Cd finer-mesh rerun became the listed Cd map. Next: our choice of
  the default, and of the summer reruns that replace published maps.
  [Record](../tmp/tasks/map/mesh-size-0101/README.md)

- [WAIT] Let the pose gate and the home-shot step handle a camera clock step. In B North
  2026-06-12 `_002`, the stamps of captures 171 to 219 fall back 376 s and return at 220. The
  split by capture time made 41 flights, and the gate stopped the set. A scan of the 90,067 G
  band names found one such step in the 109 `SORTED/` sets. The proposal joins chains of
  capture numbers, shifts each run that falls back more than 2 s, and gives each photo the
  heading offset of its own flight. It needs a new `odm` layer image and a Dagster image. Wait:
  our decision on the proposal.
  [Proposal](../tmp/tasks/map/mesh-size-0101/README.md#clock-step-repair-proposal)

- [/] Leave home shots out of every ODM generation. On December 22 we decided that no home shot
  enters a generation. A home shot is a capture in or near I, H2, or H4 that is not part of a
  survey: a leading or trailing capture of a flight, or a stop at the pad in the middle of one.
  It stays in its set folder, but ODM input leaves out all of its bands. A home shot also gets
  a separate panel tag when it shows a usable reflectance panel: the marker is found, and the
  panel pixels are flat and not saturated. Only a calibration step reads a panel shot. 38
  trials kept a photo list, and 4 of their captures are home shots. 2 are in Cd 2025-12-17
  `_011`, 1 is in the Big 2 grouped trial, and 1 is in Ca-Cc 2026-08-07 `_001`. Both `_011`
  home shots hover over our panel in H2 before the mission. At 5.6 m, OpenCV finds the panel's
  ArUco marker (6x6 dictionary, ID 63) in all five frames. At 9.2 m the marker is too small for
  the detector. On December 23 we added a step to each direct-ODM processor on the metadata
  preflight path. It leaves the home shots of single and joint sets out of the verified photo
  list ([home shots](ODM_QUALITY.md#home-shots)). A capture near home stays only when it is a
  survey capture inside the blocks or routes of the sorted path. `odm-home-shot-review.json` in
  the ODM output of each set names each home shot and gives the count. The rule found the same
  home shots as our December 23 decisions for all 28 rerun inputs of the 35-map review. On
  December 27 the rule also took the slow captures near home in the middle of a flight that lie
  at least 12 m below its median altitude, or lie alone outside the mapped area. A replay over
  the archive added 6 captures and changed no other result
  ([pad scan](../tmp/tasks/map/reflectance-calibration-1223/pad-scan-1227/README.md)). Next:
  roll the Dagster image out, count the home shots in the STAC record of each published set,
  and set the panel tag. A local `opendronemap/odm` image (`a4dc8797`, August 13) has OpenCV
  4.12.0 with ArUco, but we have not checked our pinned 3.6.2 base. Production runs before the
  change kept no photo list, so their published maps get counts only from a rerun.

- [/] Calibrate our multispectral maps to reflectance. We own one panel, a Sentera 6X
  Calibrated Reflectance Panel. Sentera has made four versions of it, and each version has its
  own ArUco marker: 23, 63, 217, and 220 for versions 1 to 4. Our panel shows 63, so it is
  version 2.
  [Sentera](https://support.senterasensors.com/home/sentera-calibrated-reflectance-panel/sentera-calibrated-reflectance-panel/specifications-and-coefficients)
  lists version 2 at G 0.1096, R 0.1081, RE 0.1069, and NIR 0.1049 for the M3M band centres
  (560, 650, 730, and 860 nm). With `--radiometric-calibration camera`, ODM divides each photo
  by the M3M sunlight reading (`Camera:Irradiance`, which the M3M also writes as
  `drone-dji:Irradiance`). The sunlight sensor gives a relative calibration only, and DJI
  publishes no absolute constant. Our maps thus hold values in proportion to reflectance. Over
  vine rows the NIR median is 0.047 to 0.057 in three maps. On December 22 we chose to keep the
  sunlight correction and to set the scale from the panel. The marker shows in 11 home shots of
  9 flights, and 8 of those shots in 7 flights have all bands. A shot from the ground reads 12%
  to 15% low. So a flight with a panel shot from 3 m to 15 m gets its own factors, and other
  flights get the medians. On December 23 we chose three parts: a scale per band after ODM for
  the published maps of one flight, the factors on each photo inside ODM for new maps, and the
  medians for flights with no usable panel shot, after a check that they cause nothing
  unexpected. The image, the processors, the scale of published maps, and the checks are built
  and tested ([method and factor table](ODM_QUALITY.md#reflectance-calibration),
  [factor table](../tmp/tasks/map/reflectance-calibration-1223/factor-table.json)). Our patched
  `panel_factors.py` gives the survey factors of 4 real home shots within 0.04%. A new Big 3 G
  value and rounding move the medians to G 5.31, R 5.24, RE 4.74, and NIR 4.06. Leave-one-out
  puts a flight without a panel within 15% of its true scale in each band, and within 0.04 in
  NDVI. The `ihv-odm` image with the factors is pinned. On December 24 we moved the scale of
  published maps and the checks into Dagster, as production work runs there and not as commands
  in a copied Pod. `map_reflectance_scale_job` scales and registers the maps, and
  `map_reflectance_verify_job` runs the rows, seams, and leave-one-out checks with the block
  outlines of PostGIS. The commands stay as a recovery path. On December 25 the dry run listed
  90 maps to scale. 3 of them have a panel shot of their own, and ODM calibrated 5 more. It
  refused 49: 42 of several flights and 7 without `images.json`. The first run scaled and
  registered 4 Big route maps in 10 minutes. Their verify run read each block for hours. GDAL
  resampled each overview window at a fraction of a pixel. `_read` now reads whole pixels of
  the overview and samples them itself. A block of 150 m takes under a minute.
  [Record](../tmp/tasks/map/reflectance-calibration-1223/verify-slow-1225/README.md) The verify
  run passed the 4 maps in 4 minutes. The second scale run registered 80 more maps. 6 of its
  Jobs ran out of disk. So `scale_cog` now removes the old COG from the disk earlier.
  [Run 2](../tmp/tasks/map/reflectance-calibration-1223/scale-run2-1225/README.md) The third
  run scaled the 6 maps, so 90 single-flight maps hold reflectance. The verify of all 90
  passed 88. It flagged 2 maps whose data scale exactly, because the rows check compares
  overviews that the old COG built another way.
  [Verify](../tmp/tasks/map/reflectance-calibration-1223/verify-all-1226/README.md)
  - The rows check now reads full pixels in windows of each block and ranks the NDVI
    correlation. On the test maps the old check flagged R at 6.60 for a factor of 5.0. On
    December 27 it passed `derived-odm-202608071139-001`. The Cd map flags from clipped pixels,
    as the next item says. On December 27 the seam check read 3 pairs of neighbouring flights.
    In both pairs that test the panel factors of a flight, those factors left the seam no
    better, or worse: Big-3 and Big-4 of 2026-06-01 went from 10% to 17% to 23% to 26% per
    band. Steps of up to 21% between flights stay with either factors.
    [Seams](../tmp/tasks/map/reflectance-calibration-1223/repair-1227/README.md#seam-check) On
    December 27 we decided the factors of a set: its own panel shot, else the panel shots of
    the same day, interpolated in time between the shots before and after it, or the nearest
    shot. A day without a panel shot keeps the medians while we look for a better fallback. No
    weather, UV, date, or drone value predicts a day better than about 10%, but the day offset
    scales all bands together, so NDVI moves by at most 0.021.
    [Station and fallback](../tmp/tasks/map/reflectance-calibration-1223/uv-1227/README.md) The
    rule is in `panel_factors.py`, `reflectance_table.py`, and `reflectance_scale.py`. The
    `ihv-odm` image `c066768e` and the Dagster image `4814526b` hold it since 22:54 UTC. A map
    of several flights now scales when each flight takes the same factors, which holds for 35
    of the 42 maps. On December 27 the scale runs registered 37 maps of several flights and 8
    maps of panel days, and the verify of the 8 passed.
    [Scale runs](../tmp/tasks/map/reflectance-calibration-1223/day-rule-1227/README.md#scale-runs)
    5 maps combine source sets whose flights take different factors. They need a rerun. On
    December 28 `map_direct_odm_rerun_job` got `map_id`, which reruns a map of several sets as
    one processing group. 7 maps have no `images.json` and stay unscaled. The verify of the 37
    maps passed on December 28. Before a run we found three blockers. The Big 2 sets of
    2026-05-27 are `needs_review` in the report, and `DJI_202606011407_003` of 2026-06-01 is
    unsorted. Both wait for the route split. For the Cd 2025-12-17 group, the pose gate and the
    heading offset now fit one heading line for each flight, and the rerun can set
    `accept_heading_scatter`, because alone `_012` and `_013` fail the gate on scatter. We
    review the new Cd map before it replaces the old one. The `ihv-odm` image `0d1489ca` and
    the Dagster image `f75e6a2a` hold both since 19:07 UTC. The Cd rerun `group-1228` started
    at 19:13 UTC on the staged path. On December 29 its sparse Job stopped for review after
    pass A: flight 1 (`_011`) changed 3.77° along its line, against 3.0°, as `_011` alone did
    on December 24. We accept that drift. `map_direct_odm_retry_job` retries a failed stage in
    its kept workspace, and its `reviewed_heading_check` gives the sparse retry the four flight
    offsets of pass A. The Dagster image `a258dbff` holds it since 18:10 UTC, and the sparse
    retry started at 18:17 UTC. Pass B passed the gate at 23:27 UTC with 96.9% of band images
    kept. On December 30 the products Job was OOM killed at 96 GiB in `odm_orthophoto`, and its
    retry at 144 GiB passed at 20:21 UTC with a peak of 126 GiB. The products fit now gives 152
    GiB to a group of this size. On December 31 the COG and the registration passed, and the
    new map is unlisted. Block Cd is 97.0% valid (the old map 96.8%). Its review flags one hole
    inside Cd of 10.25 m², which the old map does not have. The two largest filled patches of
    the old map are about half as large. Both maps show the same defects, and the cause is the
    capture: over the north middle the camera flew about 4 m above the surface, so ground
    points there are in 1 to 4 photos. On December 31 a trial with a finer mesh
    (`--mesh-size 1000000`) cut the ground in Cd that no photo textures from 51.4 m² to 20.1
    m², and painted the hole. On December 31 we chose the finer mesh for the Cd map, and
    started its rerun `finemesh-1231` from the upload of `group-1228`. Next: check that its map
    matches the trial, and promote it.
    [Record](../tmp/tasks/map/group-rerun-1228/README.md#trial-result-december-31-utc)
  - [WAIT] Use the medians of 14 panel shots. On December 26 a search of every M3M capture for
    marker 63 found 7 more shots from 3 m to 15 m, and we measured them. The medians move to G
    5.41, R 5.24, RE 4.79, and NIR 4.15, each by at most 0.9 standard errors, and NDVI rises by
    about 0.01. We chose to use them and to scale the maps again. `map_reflectance_scale_job`
    with `all_scaled: true` scales a map again from its old COG into the next free name. A map
    whose ODM run applied the old medians scales by the new medians over the old ones. On
    December 26 the scale run with `all_scaled: true` registered 86 maps, and 3 were current. A
    second run scaled B North 2026-08-17 `_005` after a broken S3 read. Its 4 maps of ODM
    factors scaled, but each receipt gave the ratio as `factors`, so the register step looked
    in the next name and failed. The receipt now keeps the factors of the plan. On December 27
    the verify passed 87 of 90 maps. The scaled COG of
    `derived-odm-h4-202601081557-002-alternate` holds the other map of its folder, as both Jobs
    took one free name. `derived-odm-cd-202512131639-004-cd` clips 12.6% of the canopy of block
    Cd at 1.0, from source NIR up to 0.63. The scale run now gives each folder one Job at a
    time, and the rows check leaves out clipped pixels. The fixes went live at 09:43 UTC. The
    alternate scaled again into `odm_orthophoto.reflectance-4.cog.tif`, and its verify passed.
    The Cd map flags only for 5.7% of block Cd at 1.0.
    [Repair](../tmp/tasks/map/reflectance-calibration-1223/repair-1227/README.md) Wait: our
    choice for the 4 maps of ODM factors, to correct their receipts in place or to scale them
    again into the next name.
    [Rescale](../tmp/tasks/map/reflectance-calibration-1223/rescale-1226/README.md)
    [Search](../tmp/tasks/map/reflectance-calibration-1223/panel-search-1226/README.md)
    [Measurement](../tmp/tasks/map/reflectance-calibration-1223/panel-measure-1226/README.md)
  - [x] Scale `derived-odm-h4-202601081557-002`. Its folder also holds the record
        `derived-odm-h4-202601081557-002-alternate`, whose scaled legacy COG took the first
        name. On December 25 we chose a second name in the same folder, and the map now has
        `odm_orthophoto.reflectance-2.cog.tif`.

- [/] Check every public derived raster for bent rows and enclosed holes, and rerun the maps
  that fail with the pose recipe. `sweep.py` measures the row direction per block in 30 m tiles
  at 10 cm and counts holes that valid pixels enclose. The sweep read all 146 maps, and
  `flag_sweep.py` ranks each block against its own history: 61 of the 144 public maps fail, 34
  of them badly. On December 23 we chose to rerun all 35 maps of the review page, without their
  home shots. 28 runs cover 33 maps, as maps with the same sources share one run. The Pix4D map
  has no ODM source, and the E 2025-12-13 alternate waits for our review of its rerun. The 8
  runs of waves 1 and 2 passed by 07:02 PT on the production `ihv-odm` image. They remove the
  hole of B North 2026-06-26. They also remove the G and Q defects of the Big 3 route of
  2026-06-01. The other six, and rr10 of wave 3, keep their row turns within 1.1° of the
  published maps. In the Big 3 route of 2026-06-01 block E turns −7.5°. In that of 2026-06-29
  it turns +6.9°. So the rows of E turn or bend wrongly in at least one of the two maps. The
  reruns hold each camera to its heading tag with no offset. So they repeat any heading error
  in the tags. Waves 3 and 4 (12 runs) started at 08:45 and 11:02 PT. Next: our review of the 9
  maps on the local page `rerun-review-1223/`. Then we compare the turned maps with the
  headings that the production recipe measures. A rerun folder can go after its S3 copy checks
  and our decision. On December 23 we moved the hole and geometry checks into tracked code,
  `ingestion/odm/direct/orthophoto_quality_review.py`. It counts the enclosed holes of 1 m² or
  more inside each live vineyard block, and it reports holes outside the blocks apart. A hole
  over 10 m² in a block flags the map. Each block gets a reference map from the catalog: the
  newest published map of another capture date that its own review did not flag. Against it the
  review flags a turn over 1° or a misfit over 1 m. A shift alone never flags. The row
  direction is only a diagnostic field. The direct-ODM batch submits the review as a Job after
  each new COG, and publication never waits for it. The review runs in production since
  December 24, 00:03 PT, in Dagster image `5edfe0f1`. The hourly Dagster job
  `map_orthophoto_review_backfill_job` submits reviews for the published maps without a result,
  4 Jobs at a time. Next: roll out the image with that job, then read the review results of the
  backlog. [Sweep](../tmp/tasks/map/catalog-quality-1222/README.md#row-and-hole-sweep),
  [rerun plan](../tmp/tasks/map/catalog-quality-1222/rerun-35/README.md#rerun-plan),
  [review](../tmp/tasks/map/catalog-quality-1222/rerun-35/README.md#review-of-waves-1-and-2)

- [/] Sort the 69 unsorted sets that need a block decision, and split the Big route sets into
  their routes. On December 22 we decided every row of the
  [sorting review](../tmp/tasks/map/catalog-quality-1222/sorting-review.md#decisions-of-december-22).
  24 unsorted Big route flights feed 39 published maps, and the survey keys each source by its
  folder path. We chose capture identity (option A): a ledger maps each new key to its
  first-seen key, so a moved or split capture keeps its map version. The ledger, the survey
  side, and the path-update step are done. The step checks the file lists and the sidecar files
  in a dry run. Then it writes the ledger, the catalog paths, and a receipt, and
  `deletion_ready` holds the delete until a survey tick has used the new ledger. A Big route
  flight splits by camera position: a capture outside every route goes to the nearest route,
  and a route with under 5% of the captures joins the nearest remaining route. A photo grid
  over touching blocks goes to a combined folder. A video splits by segment, and a video with
  no main block goes to a new `TOURS/` folder. Stray images stay with their set but do not
  count in block or route decisions. The current splitter writes only to `BLOCKS/` folders.
  Sets combine in a processing group that reads each member from its own folder, not in a
  shared folder. Next: call the step from the executors before any delete, then add the route,
  segment, and `TOURS/` support in the sorter, then move in batches. Run the sorting review
  again after each batch until a pass finds no new move, split, or group.
  [Decisions](../tmp/tasks/map/catalog-quality-1222/README.md#sorting-decisions) and
  [path-update design](../tmp/tasks/map/source-path-update-1222/README.md#slice-3-the-path-update-step)

- [SKIP] Qualify conditional replacement on the West S3 gateway after the storage owner deploys
  the Ceph fix. Verify that a matching ETag permits replacement and that two writers with the
  same prior ETag yield one accepted write and one rejection. Read back the accepted version.
  Keep the append-only journal until writer fencing passes.
  [Live reproduction](../tmp/tasks/map/odm-conditional-put-20261130-87wu7aaq/result.json) and
  [Ceph backport](https://github.com/ceph/ceph/pull/65932). At 07:50 UTC on December 9
  Prometheus showed all 12 gateway containers on `quay.io/ceph/ceph:v19.2.4-20260528`, the
  image of the November 30 reproduction. Blocker: the storage owner has not deployed the Ceph
  fix on the West S3 gateway.

- [WAIT] Diagnose ODM metadata eviction and scratch mount failures using tenant evidence. Keep
  the failed and suspended Jobs, events, and claim. Check node and storage access before
  reusing the listed hosts.
  [Failed preflights](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ODM_NATIVE_QUALIFICATION_2026-10-14.md)
  and
  [reader mount controls](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/rgb-texture-isolation-2026-10-15/README.md).
  On December 5 the two failed October 14 metadata Jobs and their events were gone. Three
  suspended Jobs from October 14 and 15 remain, and none of them started a container. The ODM
  metadata and processor Jobs of November 29 passed. The `ihv-failed-job-archive` sweeper now
  saves each failed Job with its Pods, logs, and events. A suspended Job does not fail, so save
  its events before we suspend it. Wait: the next metadata eviction or scratch mount failure.

- [SKIP] Resolve the July 24 F multispectral quality hold before another full reconstruction.
  Blocker: the field review and new F capture below.
  - [SKIP] Review field safety and terrain before flying the proposed overlap route. Use the
    [archived capture plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY24_F_RECOVERY.md).
    Blocker: the review and the flight need a pilot at the site.
  - [SKIP] Obtain the original new F capture, with complete five-image families and RTK
    evidence. Check native overlap and reconstruction support before another full ODM trial.
    Blocker: only the field team can fly the new capture.
  - [WAIT] Select and verify a trial that closes the central seam, 250 empty rows, west-edge
    gaps, and terrain defect before replacing the held catalog product. Keep the two existing
    trials isolated. See
    [JULY24_F_RECOVERY.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY24_F_RECOVERY.md).
    Wait: the new F capture above.

- [WAIT] Finish sorting acceptance and its pending production work. Wait: the subtasks below.
  - [WAIT] Measure native valid pixels inside each assigned boundary where no current quality
    audit exists. Resolve each of the 21 processing holds by source recovery, verified video
    frames with GPS, or a recorded scope decision. Track ODM failures under the orthomosaic
    task below. Wait: the subtasks below.
    - [x] Resolve the 21 processing holds. On December 5 the discovery journal recorded a
          decision for each one. 17 hold no native images, so they wait for verified video
          frames with GPS (the video-only task below). The other 4 (`DJI_202603251241_001`,
          `DJI_202603251254_002`, `DJI_202606031141_001`, and `DJI_202606031209_002`) are held
          because their MRK exposures are not unique and timed.
          [Journal snapshot](../tmp/tasks/map/product-availability-1205/README.md)
    - [x] Measure native valid pixels for each public derived raster that has no boundary
          audit. The public STAC API lists 159 derived rasters, and the 57 survey-area products
          passed the 99% gate. On December 5 the production review passed 57 of the other 102
          and failed 45. Three of those already have a quality hold. Most others come from
          flights that covered only part of a block.
          [Audit](../tmp/tasks/map/derived-raster-audit-1205/README.md)
    - [x] Label each of the 42 public rasters that fail the 99% gate and have no hold with its
          coverage percent. Then check whether same-day sets next to each raster hold its
          missing coverage and could join it in a reviewed group. We chose this on December 7.
          On December 8 audited writes gave the 39 measured records and STAC items the field
          `boundary_coverage`, and the public map shows it in each name, such as
          `H5 (72% coverage)`. Same-day rasters together reach the 99% gate for E on December
          13, 2025, and for Ce and H4 on December 16, 2025. The five December 17, 2025 Cd
          flights reach 92.42%. [Labels](../tmp/tasks/map/raster-coverage-label-1208/README.md)
          and [same-day union](../tmp/tasks/map/raster-coverage-union-1207/README.md)
    - [x] Measure and label the June 1 NDVI and Pix4D rasters like the other 39. On December 8
          the review measured both within Big 1 to Big 4. The Pix4D RGB raster passes with
          99.99% or more. An audited write labels the NDVI raster
          `GIS - NDVI - All (Big 3 97% coverage)`.
          [June 1](../tmp/tasks/map/raster-coverage-label-1208/README.md#june-1-pix4d-and-ndvi)
    - [WAIT] Measure and label H4 `DJI_202512161333_007`. Its four float32 bands have no
      validity mask: no alpha band, no nodata value, and no internal mask. At overview level 6,
      50.2% of its pixels are 0 and 45.9% are 2^32. The deferred task "Reconcile the December
      16, 2025 H4 full-resolution COG" below owns its valid-pixel rule. Wait: we resume
      pre-2026 work.
      [H4](../tmp/tasks/map/raster-coverage-label-1208/README.md#h4-dji_202512161333_007)
    - [x] Deploy a Dagster image that includes commit `286546d9`. On December 8 at 02:23 UTC,
          between two batch runs, `ihv-map-dagster@sha256:64a4aa15…` replaced `93a920bd…`. The
          first run on it passed. [Deploy](../tmp/tasks/map/dagster-deploy-1208/README.md)
    - [WAIT] Build a combined product for E, Ce, H4, or Cd from the same-day sets that the
      union analysis names. Each needs new ODM runs. A block group also needs a reviewed path,
      because survey discovery groups only the Big route areas. On December 20 we chose all
      four: E, Ce, H4, and Cd, which keeps its 92.4% coverage label.
      [Decisions](../tmp/tasks/dev/decisions-1220/README.md) The same day a header check found
      that all 13 December 2025 captures were flown with the gimbal at −60°. 21,435 of 21,535
      images fail the nadir rule, and the September 20 capture-eligibility rule excludes whole
      oblique sets.
      [Pitch check](../tmp/tasks/map/raster-coverage-union-1207/README.md#pitch-check-on-december-20)
      Wait: our choice between that rule and an exception for these four block products.
    - [SKIP] Check the March 3 repair and N-only positions against independent control. Revisit
      their visual scopes and the two retired standalone G COG objects after the position
      audit. Do not claim precise ground position from the current raster comparisons. Blocker:
      no independent ground control exists. Surveyed checkpoints need a survey at the site.
    - [SKIP] Verify May 25 Big 3 D-video intrinsics independently and screen full-route
      geometry. Select sharp crop-only frames before a raster trial. The file-boundary model is
      local. Same-day stills and SRT support the 640 px focal setting, but not the video crop
      or distortion. Blocker: an independent check needs a calibration video in the same D
      video mode or surveyed ground control, and the field team must capture either one.
    - [WAIT] If the camera and full-route checks pass, run an isolated multi-pass RGB raster
      trial. Check native valid pixels, row geometry, and optical crop coverage before any
      public raster. Keep F TIFFs out of the native multispectral path. Wait: the May 25 Big 3
      camera and route checks above.
    - [SKIP] Fix May 29 Cb's SW3 path. Check the video camera settings and independent ground
      control, then estimate the roof-pair geometry again and test the full path. Keep the Cb
      raster held. Blocker: independent ground control needs a survey at the site.
  - [x] Close the July 27 Big 1–4 combined mosaic work. On December 7 we decided that a date
        with a product for each Big needs no separate combined product. The four July 27
        products, one for each Big (`784d6a64`, `f0b377f5`, `7ec7c7bd`, `ac93e0b0`), are
        complete and public. The combined raster asset stays held, and no replacement is built.
        [JULY27_COMBINED_GEOMETRY_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY27_COMBINED_GEOMETRY_REVIEW.md)
  - [WAIT] On the next approved acceptance batch, use the tested root-depth transfer owner
    without the historical controller overlay. Preserve terminal v23 as evidence. Verify nested
    and foreign media stay in their source folders and out of ODM scratch. See `README.md` and
    [ORIENTATION_SOURCE_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md).
    Wait: the next approved acceptance batch.
  - [SKIP] Provide a local PVC or provisioner for separate ODM stage Pods. A platform operator
    must provision the PV or StorageClass. See `ODM_QUALITY.md`. Blocker: only a platform
    operator can provision the PV or StorageClass.
    - [SKIP] Obtain an operator-provisioned NVMe-backed local PV with a usable claim, or a
      provisioner that can create those PVs. Confirm node affinity, capacity, and the reclaim
      and cleanup policy before using it for ODM stages. Blocker: only a platform operator can
      provision the PV.
    - [WAIT] Run separate writer and reader Pods on the claim. Verify byte persistence, the
      NVMe mount, and cleanup only after a checked upload. Keep the current single-Pod
      workspace until that proof passes. Wait: the operator-provisioned claim above.
  - [WAIT] Recompute the current sorted-set count and the 90% target after the holds and moves
    are resolved. Do not count an approved move as a completed move. See `SORTING.md`,
    [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md),
    and the orthomosaic task below. Wait: the resolved holds and moves above.

- [WAIT] Finish one-product, same-day mosaic views across their assigned boundaries. Keep
  August 7 separate from August 4, and keep separate survey sessions distinct. Wait: the next
  same-day group below.
  - [x] Review August 4 Big 4's 2,472,297 missing pixels inside the source grid. Hold its clip
        until source quality and valid coverage pass; Big 1–3 are already public.
    - [x] Find original same-day source coverage for the southern strip or verify an alternate
          reconstruction from the selected frames. If neither can fill the gap, record the Big
          4 view as unavailable for August 4. Repeat native valid-pixel and optical review
          before any publication. Do not use the separate August 7 capture as August 4 source.
          Product `b21785df` uses one August 4 capture (`DJI_202608041242_006`). All 8 of its
          eligible fields pass the 99% native valid-pixel gate, and the item is public with
          `coverage: partial` (route union 92.1%).
          [Readback](../tmp/tasks/map/stac-readback-1205/README.md)
  - [x] Close the held July 27 combined product and its boundary views. Under our December 7
        rule it is not needed, because each July 27 Big has its own public product.
  - [WAIT] Check source overlap and capture settings before admitting another same-day group.
    For each accepted product, keep one full `All` mosaic, attach typed clips to that item,
    measure native valid pixels, and verify public tiles and saved map views. See
    [COMBINED_MISSION_RASTER_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/COMBINED_MISSION_RASTER_AUDIT.md)
    and
    [MISSION_CONTINUATION_REVIEW.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/MISSION_CONTINUATION_REVIEW.md).
    Wait: the next same-day group.

- [SKIP] Confirm July 27 H4 canopy clearance before another salvage test. Obtain the flight
  path or independent terrain and canopy heights; the May 28 surface model's height reference
  and July fit remain unverified. Then test an isolated RGB-guided or alternate-primary
  approach and verify geometry before replacing the published layer. See
  [JULY27_H4_FLIGHT_SETTINGS.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY27_H4_FLIGHT_SETTINGS.md).
  Blocker: no flight log or canopy survey for July 27 was found. Only the field team can supply
  either.

- [WAIT] Reconcile the December 16, 2025 H4 full-resolution COG and recovery record.
  **Deferred, low priority.** Keep pre-2026 work parked and preserve the current public object
  and unqualified recovery state. Wait: we resume pre-2026 work.
  [Recovery record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/DEC16_H4_COG_RECONCILIATION.md)
  - [WAIT] Define and verify valid-pixel semantics for the four-band float32 orthophoto.
    Produce a native-grid masked COG without repeating the full ODM render. Wait: the deferral
    above.
    - [WAIT] Scan the full native grid and verify base pixels, valid mask, overviews, and
      boundary coverage. Wait: the deferral above.
      - [WAIT] Rerun the corrected mask and verify native H4 valid pixels and S3 readback.
        Wait: the deferral above.
        - [WAIT] Select an isolated conversion trial. Verify TIFF bytes and retain the saved
          Job definition, diagnostics, and reviewed-range failure.
          [Failed workload review](../k8s/monitoring/incidents/2026-10-04-completed-failed-followup.md)
          Wait: the deferral above.
  - [WAIT] Verify the public COG, coverage, preview, STAC item, and source URI before
    replacement. Repair the failed approval state and write the completion report after
    verification. Wait: the deferral above.

- [WAIT] Finish processing and publication for the September 18 sorted assignments. Wait: the
  subtasks below.
  - [x] Resolve the four orientation-held entries without retrying their combined failed Jobs:
        February 8 Cb, Cb+Cc, and P, plus August 7 P+Q. Keep separately reviewed Cc products
        under their physical source and actual capture scope. All four stay excluded under the
        September 20 capture-eligibility rule in
        [ODM_QUALITY.md](ODM_QUALITY.md#capture-eligibility). Cb (513 of 513 RGB headers near
        −65°) and P (302 of 303) are oblique. Cb+Cc (298 of 697) and P+Q (123 of 348) are
        mixed, and the rule does not let a run drop the oblique images. Their sources stay
        preserved.
        [Orientation audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/ORIENTATION_SOURCE_AUDIT.md)
  - [WAIT] Diagnose and retry the three nadir-screened failures: July 24 Ca–Cc, August 7 B
    North, and May 25 Big 1. Their all-image metadata preflights passed, but the old failed
    Jobs have no retained checkpoint objects at their configured paths. Persist processor logs
    and verify raster quality and live catalog items before completion. May 25 Big 1 is done:
    survey-area product `83ac45a2` replaced it and is public. The August 7 B North hold has its
    own task above. [Readback](../tmp/tasks/map/stac-readback-1205/README.md) We approved a
    July 24 Ca–Cc retry that registers the omitted shots or adds a source over the gap belt on
    December 20. [Decisions](../tmp/tasks/dev/decisions-1220/README.md) Wait: the July 24
    subtask below and the August 7 task above.
    - [WAIT] Retry July 24 Ca–Cc with triangulation. On December 20 a sparse sweep on the kept
      October checkpoint put 477 of 480 shots in one model with a 3° minimum ray angle.
      Incremental SfM made 23 parts. Its return-leg priors were upside down too, from the ODM
      roll fault in the August 7 task. With corrected priors the 3° setting still kept 477
      shots in one model, and every camera looks down. We suspended the first trial during its
      fetch. The August 7 v2 trial then showed that the default triangulation threshold keeps
      too few points. A threshold sweep here chose 0.06, where the median shot has 1,025
      reconstructed observations. We created `trial-july24-cacc-full-1220-v2` with the roll fix
      and that threshold at 22:41 UTC on December 20. It ended at 00:54 UTC on December 21 with
      477 shots, and all 9 omitted shots in the gap belt are now registered. The belt is gone,
      and the invalid area fell from 2,444 m² to 549 m². Cb passes the 99% gate with 99.84%,
      but Ca has 98.81% and Cc 98.26%. All of their remaining gaps touch the block outline, as
      the 27 edge notches of December 5 did. No photo footprint covers 217 m² of Ca, so Ca can
      reach at most about 99.1%. In Cc the photos cover about 200 of its 230 invalid m², and
      the default ODM `crop: 3` cut at the boundary fits them. A full trial with `--crop 0` is
      not needed: ODM keeps the render before the 3 m cut as `odm_orthophoto.original.tif`, and
      the steps after the cut change no pixel. A count of that file on December 21 gave Ca
      98.87%, Cb 99.97%, and Cc 99.96%, all gaps at an edge. So Cb and Cc pass without the cut,
      and Ca fails because no photo sees about 217 m² of it. On December 28 we decided that
      production turns the 3 m crop off for this source, and Ca gets a written exception at
      98.87%. Next: run the source with `crop: 0` through Dagster, publish Ca–Cc, and record
      the Ca exception beside its coverage gate.
      [Decision](../tmp/tasks/dev/decisions-1228b/README.md#decisions)
      [Sweep and trial](../tmp/tasks/map/july24-cacc-retry-1220/README.md)
      [crop 0 count](../tmp/tasks/map/july24-cacc-retry-1220/README.md#count-with-crop-0)
    - [x] Check the July 24 Ca–Cc map. Ten of 170 sampled Cb sites have no pixels. Check the 18
          missing camera positions, full block edges, and bands. Keep the map private.
      - [x] Count native valid pixels across Ca, Cb, and Cc; map the internal gaps and edge
            defects. Check the omitted shots. On December 5 Ca had 96.55% valid pixels, Cb
            94.76%, and Cc 94.63%, so all three fail the 99% gate. A northern gap belt holds
            69% of the invalid area, crosses all three blocks, and contains 9 of the 18 omitted
            shots. The other gaps are edge notches. No band has a zero or non-finite value
            where alpha is valid.
            [Pixel count](../tmp/tasks/map/july24-cacc-pixels-1205/README.md)
      - [WAIT] Compare all bands with native source images before any repair or publication.
        Wait: a repair candidate, because this raster fails the gate in all three blocks.
  - [SKIP] Keep July 24 F on its separate seam and terrain hold. Require new overlap evidence
    and a verified raster before retrying publication. See
    [JULY24_F_RECOVERY.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/JULY24_F_RECOVERY.md).
    Blocker: a new F capture from the field team.
  - [WAIT] For video-only or insufficient-photo inputs, require verified frame extraction and
    GPS before an RGB mosaic. Keep capture-footprint estimates separate from raster coverage.
    Complete COG conversion, STAC registration, and public map checks before counting a set as
    published. See
    [M3M_PROCESSING_HOLD_SOURCE_AUDIT.md](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c34826a6d2be36b410edb051ddc3cf/tmp/tasks/map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md).
    Wait: a video-only set with verified frames and GPS is proposed for a mosaic.

- [ ] implement using the i360 sdk to stitch the raw insv videos to stabilized mp4s. Make sure
      this is done with minimal/no loss and that all metadata (i.e. gps, gyro) is attached to
      the stitched videos. For sets with multiple videos, merge the stitched mp4s into a single
      video. Split resource-heavy operations from file moves/etc. so we're not tying up
      resources idling during those phases.
  - [x] public SDK stabilization-output method was invoked but emitted no separate native
        payload. Investigate and fix. On December 5 the public MediaSDK reference gave
        `SetStabDataOutputPath` one sentence, with no file format, prerequisite, or camera
        support. MediaSDK 3.1.5 (August 28) adds a file-trailer parser for IMU data. The
        archive comes from the Insta360 developer portal.
        [MediaSDK reference](https://insta360develop.github.io/Insta360-Developer_Docs/en/x/desktop/media/)
        and
        [changelog](https://insta360develop.github.io/Insta360-Developer_Docs/en/x/desktop/changelog).
        On December 24 we built the processor image from Linux MediaSDK 3.2.0
        (`ihv-map-i360-media-sdk@sha256:ee6dbbcb295d71542601d03a8be4301e4823261b315a704996819d203d432c41`).
        Batch `20261224-mediasdk320c` stitched the July 28 proof clip
        `IHV/SORTED/OFFICE/2026-06-09/i360/20260609_095116_001/VID_20260609_095116_00_001.insv`
        to `IHV_UPLOAD/_misc/i360-stitch-proofs/20261224-mediasdk-320-proof/`. Its MediaSDK log
        shows AI stitching and FlowState on. MediaSDK 3.2.0 also wrote no `.stab` file, so
        `native_stabilization` is empty. The 3.2.0 header still gives `SetStabDataOutputPath`
        one line and no related switch. The ExifTool trailer attachment keeps the raw GPS,
        gyroscope, accelerometer, exposure, and timecode data. On December 25 a static analysis
        of `libMediaSDK.so` 3.2.0 showed why. The SDK stores the path and passes it to its
        exporter, which never reads it, and nothing calls its stabilizer dump. So no input or
        option makes it write a file, and nothing on our side needs a fix. The raw trailer
        stays the source of the motion data.
        [Record](../tmp/tasks/map/i360-mediasdk-320/README.md#what-setstabdataoutputpath-needs)
  - [ ] Keep the Linux MediaSDK 3.2.0 zip where the image build reads it,
        `/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/`. The `ihv-cenic` listing of that prefix is
        empty, and the zip is only in our Downloads folder and in the build-context tarball
        `buildctx/ihv-map-i360-media-sdk-20261224-i360-mediasdk-3.2.0.tgz`.
  - [ ] Run the three stitch stages as a Dagster job, as our other operator actions on
        production data do. The `i360-stitch-jobs` CLI stays as the recovery path.
  - [ ] At the next rebuild of the processor image, let an `ldd` error fail the library check.
        Its `|| true` now hides one, although the `RUN` steps use bash with `pipefail`. The
        published image predates that `SHELL` line, which changes no successful step. Keep only
        the first package of a `Depends` alternative, and give `_model_args` its Args, Returns,
        and Raises sections. Try the CUDA 11.7.1 `-base-` image after a GPU run shows which
        libraries the SDK loads at run time.
  - [ ] Use the GPU in the stitch. The 3.2.0 proof used 0% of its TITAN Xp and encoded the
        `7680x3840` output with x265 on the CPU at 1.37 frames per second. The CUDA base gives
        the container only the `compute` and `utility` driver capabilities. Add `video` and
        `graphics`, then compare NVENC, NVDEC, and the Vulkan blender with the software path.
  - [ ] Measure the 8 GiB small stitch class on a set near 2 GiB, and the full class (16 CPU,
        96 GiB) on a larger set. The small class comes from one 80 MB set.
  - [x] Remove the download workspaces of the two replaced qualification batches from the
        Pacific claim `map-direct-odm-scratch`: `i360-i360-20260609-095116-001-fb7f27e9` and
        `i360-i360-20260609-095116-001-b606638a`, 80,007,520 bytes each. On December 25 the
        clip in S3 matched the MD5 and size of each copy, and a checked list removed both.
        [Record](../tmp/tasks/map/i360-mediasdk-320/README.md#removed-workspaces)

- [SKIP] Complete CILogon sign-in for the field workspace. Blocker: the callback registration
  below.
  - [SKIP] Register the map callback with CILogon for client
    `cilogon:/client_id/676ea24c778ee2e30433392f40bb72fb`:
    `https://map-ihv-cenic.nrp-nautilus.io/api/auth/oauth2/callback/cilogon`. Preserve the
    JupyterHub callback on the shared client. Blocker: only the CILogon client administrator
    can register the callback.
  - [WAIT] Verify live sign-in, private session and note writes, public Scout data, and media
    access after the callback is registered. Wait: the callback registration above.

## Phase 1: Foundation follow-up

- [x] Populate approved capture paths and footprints. Verify live PostGIS and STAC geometry
      before using it on the map. On December 5 we approved paths on the 57 Big products and in
      public STAC. Commit `0199d286` makes each ODM product keep its source path, and a derived
      raster shows it as `ihv:capture_path`. A Job added the 57 paths, and the replica and
      public STAC readback passed. Dagster runs image `da3cd9d9`. Product footprints are the
      raster outlines in `geom`. Every future ODM product, Big or not, carries its source path.
      [Record](../tmp/tasks/map/capture-paths-1205/README.md)
- [x] Keep source-set flight paths on `/sources/` only. On December 7 we pointed to the
      `/sources/` gallery, which shows the GPS track of each capture set. Public STAC gets no
      path property for source sets, and the five items with a path geometry keep it. The 131
      public source-set items already use four geometry types: 92 polygons, 31 points, 5 lines,
      and 3 geometry collections.
      [Side tables](../tmp/tasks/map/capture-paths-1205/README.md#side-tables)

<!-- markdownlint-disable MD036 -->

**DON'T WORK ON TASKS PAST THIS POINT**

<!-- markdownlint-enable MD036 -->

## Phase 2: Ingestion tooling

- [ ] Run the full external extractor toolchain for each explicitly approved production set
      without a verified extractor report. Use `map_sorted_extractor_job` and verify output
      counts and errors for each selected set.
- [ ] Reconcile each approved derivative processor and processed-output upload with its public
      COG, STAC item, and source identity. The Priority Tasks own the September assignment
      batch and failed stages. Do not treat a planned derivative as a published one.
- [ ] Decide whether intake must run when S3 uploads arrive. If it must, add and verify an S3
      notification watcher; otherwise keep the nightly schedule and manual run as the contract.

## Phase 3: Raster imagery pipeline

- [ ] Process each approved multispectral capture into a verified source raster or public COG.
      Apply the quality holds in Priority Tasks; do not count a source footprint as raster
      coverage.
- [ ] Create NDVI or other vegetation-index rasters from accepted multispectral inputs. Verify
      band alignment, valid pixels, source identity, and public tile rendering.
- [ ] Use ODM for approved captures that need an orthomosaic, DEM, or point cloud. Check the
      output geometry and publication gates before registering any derivative.
- [ ] Register each approved RGB, multispectral, and vegetation-index dataset in live STAC with
      its public asset and footprint. Verify search results and public range reads.
- [ ] Show verified dataset footprints on the map and add a metadata inspection panel.
- [ ] Add map filters for block, date and time, source device, and modality. Verify their
      results with a representative vineyard block and real published imagery.
- [ ] Generate thumbnails, frame samples, panoramas, or proxy video for approved source media
      that needs conversion. Verify each derivative's source link and public access.

## Phase 4: Sensor Overlay

Use the [priority visualization task](#sensor-charts-and-map-overlays) for the chart and
overlay implementation.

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

- [ ] Store meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- [ ] Add metadata and footprints for 3D assets in STAC.
- [ ] Add anchor geometry for 3D assets in PostGIS.
- [ ] Add a Cesium 3D/digital-twin view.
- [WAIT] Add a Three.js local 3D panel only if a lightweight non-geospatial viewer is needed.
  Wait: a need for a lightweight non-geospatial viewer.
- [ ] Add the ability to open a 3D asset in a side panel.
- [ ] Add an option to overlay a local 3D scene on the map.
- [ ] Add a transition from map view to local 3D scene view.
- [ ] Verify users can discover and load 3D reconstructions for a selected place and time.

Defer advanced 3D polish until the core space-time data model is stable.

## Cross-cutting follow-ups

- [WAIT] Fix iPhone capture times and video types. Wait: the second subtask.
  - [x] Use timezone-bearing `CreationDate` when XMP agrees. Test date boundaries and the July
        10 timestamp discrepancy.
        [Evidence](../tmp/tasks/map/iphone-capture-time-1212/README.md)
  - [ ] Use the camera source to classify ground-level media. On December 28 we decided to add
        `ground_rgb_image` and `ground_rgb_video`, each with its own public STAC collection
        that mirrors the drone pair. Intake picks ground or drone from the camera source. Then
        recheck the sorted iPhone photos and clips that carry a drone class.
        [Decision](../tmp/tasks/dev/decisions-1228b/README.md#decisions)

- [WAIT] Handle completed moves under `IHV_UPLOAD/_misc/`. Wait: the first subtask.
  - [WAIT] Verify the five local presentations that have cloud copies, then resolve the local
    files. Wait: a session on the Mac Studio, which holds `/Volumes/ihv-studio-ext/IHV-UPLOAD`.
    On December 12 this machine did not have that volume.
  - [x] Map `_misc/` destinations back to upload sources in
        `storage/scripts/preupload/preupload_reconcile_unsorted_report.py`. A completed move to
        `_misc/` now moves the local source to the same path in the upload root, as a NO_GPS
        move does. A test checks that the old path is gone and that a second run changes
        nothing. The Mac gets the change at the next `install_macos_support.sh` run in
        `TODO.md`.

- [x] Review Dagster placement in the regular node exclusion audit. Check
      `k8s-chase-ci-07.calit2.optiputer.net` and the current placement override. Remove an
      override only when ordinary placement works. No override remains: every Dagster workload
      uses region `us-west` and an audited `NotIn` profile. The 30-day exclusion audit reviews
      the node. [Review](../tmp/tasks/map/dagster-placement-1212/README.md)

- [WAIT] Reconcile historical Dagster records from Pacific v5 and Central v6 with West. Wait:
  the second subtask.
  - [x] Restore the exact S3 versions and compare them with West, the West run storage, and Map
        PostGIS. On December 12 both archives matched their receipts. West holds all 273
        archived runs, and live PostGIS holds every archived dataset with a DJI capture key.
        The archives alone keep 171 older reports, the step outputs of those runs, five June
        SQLite runs, and the Central i360 proof. Live code reads the approval manifests at
        their default paths, so no old report goes back to a live path. Of the 304 Pacific
        files that were never captured, 11 have exact Central copies. The others are step
        outputs, caches, and set parts.
        [Comparison](../tmp/tasks/map/dagster-history-reconcile-1212/README.md)
  - [ ] Enter the June 11 decisions of the eight sets that the approval manifests skipped,
        through the review-table Dagster job, as we decided on December 28: F for
        `DJI_202603251241_001`, `DJI_202603251254_002`, and `DJI_202606031337_005`, P for
        `DJI_202606031227_003`, route Big 3 for `DJI_202606051241_003`, route Big 4 for
        `DJI_202606081156_002`, and creek for `DJI_202603261335_001`. Find the June 11 block of
        `DJI_202603141620_003` before its entry.
        [Sets](../tmp/tasks/map/dagster-history-reconcile-1212/june11-unapplied-decisions.csv),
        [decision](../tmp/tasks/dev/decisions-1228b/README.md#visual-reviews-december-28)

- [WAIT] Include sorted I360 telemetry in glasses time and location matching. Wait: the third
  subtask.
  - [x] Add the three July 23 recordings and their 41,813 GPS samples to the reference input.
        Keep the filename time and Pacific timezone for videos. The reference file already
        holds them, and all 25 glasses files match an I360 sample within 0.1 seconds.
        [Evidence](../tmp/tasks/map/glasses-i360-conflict-1212/README.md)
  - [x] Flag location conflicts with time-matched I360 GPS. A set now needs review when native
        GPS is more than 150 m from the time-matched sample. All 23 July 23 files are 817 to
        940 m away.
  - [ ] Cut I360 chunk 002 of July 23 (`VID_20260723_092316_00_002.insv`, sorted under H5) at
        17:05:37 UTC into an H4 part and an H5 part, with a Dagster job, and keep the original,
        as we decided on December 28. Its GPS is in H4 from 16:53:20 to 17:05:37 (40.6%) and in
        H5 after (57.5%). Each part keeps the GPS and gyro data of the Insta360 trailer, or
        gets its samples as a sidecar. Chunk 002 matches eight glasses captures that we
        approved for H4 and two for H5, on the matching sides of the cut.
        [Split](../tmp/tasks/map/glasses-i360-conflict-1212/chunk002/blocks.out),
        [decision](../tmp/tasks/dev/decisions-1228b/README.md#visual-reviews-december-28)
