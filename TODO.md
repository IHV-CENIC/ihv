# IHV - TODO Tasklist

## Pending

### Urgent

<!-- working-on: Finish the remaining November 18 recovery checks for shared Prometheus and East shared-media readback. -->

- [/] Finish the remaining November 18 recovery checks for shared Prometheus and East
  shared-media readback. Prevent false alert transitions while preserving real failures,
  notification state, failed evidence, stored versions and storage holds. See the
  [delivery audit](tmp/tasks/dev/bridge-posthold-audit-20261130-F7amwXtG/README.md) and the
  [recovery history](CHANGELOG.md#2026-11-25).
  - [/] Review the alert email hold on Chico DGX node 01 by December 2. Repeated pulls of the
    pinned runtime delayed two scheduled Jobs. Verify native registry access and normal bridge
    startup within the minute cadence before clearing the hold. On November 30 both nodes
    pulled the two production images and ran the packaged query against both replicas. The
    read-only probes finished in nine and twelve seconds. Keep the hold through the review of
    live state and delivery. See the
    [paired startup checks](tmp/tasks/dev/chico-bridge-startup-20261130-m7MPqhCw/README.md) and
    the [original incident](tmp/tasks/dev/bridge-deadline-2351-20261129-9xxRVtmI/README.md). A
    second Chico 01 probe read 660 saved transitions and confirmed 35 native Job UIDs in 13
    seconds. An isolated retry and capture fixture passed in 11 seconds. The 01:59 UTC
    production Job passed with the hold active. Production delivery and capture on Chico 01
    still need qualification. See the
    [state and retry checks](tmp/tasks/dev/chico-bridge-live-20261130-a3MPGMAs/README.md). Both
    replicas found 21 historical successes on Chico 01 with the previous failure runtime.
    Neither observed the current runtime start in the two original Pods. See the
    [image history](tmp/tasks/dev/urgent-owner-waits-20261130-MLRKolJK/README.md).
  - [/] SKIP: Deploy the Pacific attachment alert guard in the shared rule. The candidate
    covers exporter gaps and matches each IHV attachment to consumers on its node. The
    monitoring owner needs to install and verify both recording rules and the alert. See the
    [exporter gap replay](tmp/tasks/dev/attachment-rule-1337-wQzy5keA/README.md) and the
    [node matching qualification](tmp/tasks/dev/pacific-attachment-rule-0437-20261129-Q18SdZon/README.md).
    At 07:14 UTC both replicas still loaded the old rule. The full candidate replay added only
    the unused Tide-04 attachment. It kept the existing alert result in the other namespace.
    See the
    [full live comparison](tmp/tasks/dev/pacific-attachment-recheck-0713-20261129-2ZhCxRor/README.md).
    Both replicas still used the old rule at 14:44 UTC. The candidate again added only the
    unused Tide-04 attachment. The project account still lacks access to change the rule or
    inspect the attachment directly. See the
    [current rule recheck](tmp/tasks/dev/east-audit-1431-20261129-o36UnY/README.md#pacific-attachment-rule).
    At 03:17 UTC on November 30 both replicas kept the original rule. The candidate adds the
    unused Tide-04 attachment and keeps the other namespace's result. See the
    [latest replay and permissions](tmp/tasks/dev/urgent-wait-recheck-20261130-PDgKxdIN/README.md).

  - [/] SKIP: Apply the terminal phase guard to the shared waiting rule. The 09:19 UTC bridge
    Job failed before the main container started. Both replicas still reported the retained Pod
    as waiting. The maintained rule guard removed that result in both live replays. Both
    replicas kept the failed Job metric. On November 28 both replicas still loaded the original
    rule and marked two failed CI Pods as pending. The candidate removed both waiting results
    and kept the Job failure. See the
    [current replay](tmp/tasks/dev/replacement-proxy-0210-20261128-Izk9w6T3/proof.json). The
    project account cannot patch the shared rule. See the
    [live replay and native failure](tmp/tasks/dev/urgent-1316-goBW1gBt/waiting-alert.md). The
    November 29 replay found 112 firing samples for each failed Pod on each replica. The
    candidate removed every false waiting result and kept the native Job failure signal. No
    terminal waiting alert was firing at the current check. See the
    [24-hour replay](tmp/tasks/dev/terminal-waiting-recheck-20261129-mtpgjn/README.md). On
    November 30 both replicas kept the original expression. Neither reported a false firing
    terminal Pod alert in three hours. See the
    [latest replay and permissions](tmp/tasks/dev/urgent-wait-recheck-20261130-PDgKxdIN/README.md).
  - [/] SKIP: Trace the intermittent NRP ingress peer `137.164.28.180`. A check from the
    workstation and a cluster Pod timed out on 17 of 20 requests to that peer. The same five
    hostnames answered all 20 requests through `67.58.51.132`. At 06:25 UTC the workstation and
    two cluster Pods timed out on 21 of 30 requests to the first peer. All 30 requests to the
    second peer returned HTTP. The platform owner needs ingress and Fullerton kubelet pull
    logs. See the
    [first observation](tmp/tasks/dev/ingress-peers-0527-20261129-pRrDD5ZD/README.md) and the
    [three-source recheck](tmp/tasks/dev/ingress-peer-recheck-0625-20261129-TzgXC8YD/README.md).
    The 06:47 UTC East CVAT backup hit the same address during its registry pull on
    `ucm-fiona01.ucmerced.edu`. A separate Pod on that node timed out on both registry requests
    through the affected peer. The alternate peer returned the expected HTTP 401 both times.
    See the
    [native pull and same-node controls](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/ingress.md).
    The same peer also blocked Kubernetes sign-in. A CLI-only route through a verified TLS peer
    refreshed access, and the standard CLI passed again. A standalone East CVAT fallback passed
    admission on the previous successful host. The handoff waits for the original deadline and
    checks that the backup container never started. See the
    [access recovery and fallback checks](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/fallback.md).
    The original Job reached `DeadlineExceeded` at 07:07:02 UTC without starting its backup
    container. The standalone catch-up started its backup container at 07:07:22 UTC on the
    admitted host and passed independent East readback. The next natural schedule still needs
    its own result. See the
    [original failure and catch-up startup](tmp/tasks/dev/east-cvat-natural-1129-6jBQ5BAY/handoff.md).
    All three monitoring routes reported the original schedule failure at 07:10 UTC. The
    delivery audit records one SMTP acceptance. At 11:01 UTC, the workstation and two cluster
    Pods recorded 26 timeouts in 30 requests through `137.164.28.180`. The same 30 requests
    through `67.58.51.132` returned HTTP. The platform owner still needs the ingress and node
    logs. See the
    [11:01 peer comparison](tmp/tasks/dev/ingress-peer-recheck-1102-20261129-je2YqpZm/README.md).
    At 13:37 UTC the workstation resolved the old IPv4 address while a fresh DNS query returned
    the alternate. The old address failed five of six Prometheus checks. The alternate returned
    HTTP 200 six times and answered a Prometheus API query. Both internal replicas answered
    directly. See the
    [current DNS and peer checks](tmp/tasks/dev/urgent-waits-1336-20261129-zCoPr3Qj/README.md).
    At 15:03 UTC all six authoritative answers from the workstation and its default resolver
    omitted the old IPv4 address. The workstation and both test Pods reached Prometheus through
    their default routes. The old address still timed out on all seven forced requests. The
    advertised IPv6 route worked from only one test Pod. See the
    [authoritative DNS and TLS comparison](tmp/tasks/dev/ingress-dns-convergence-20261129-wbN8R6/README.md).
    At 17:41 and 17:44 UTC all six authoritative servers again returned `137.164.28.180`. The
    workstation's default Prometheus and CVAT checks timed out. The alternate peer answered all
    six pinned workstation checks. Both internal replicas were ready. The NRP owner needs the
    DNS routing decision and ingress logs for this window. See the
    [DNS recurrence and route checks](tmp/tasks/dev/ingress-peer-recurrence-1741-20261129-ajTfKf/README.md).
    At 21:28 UTC all six authoritative servers again returned the alternate IPv4 address. The
    default Prometheus, registry, and CVAT requests reached that address. The affected peer
    still timed out on 18 of 20 requests from the workstation and a cluster Pod. See the
    [DNS and paired route checks](tmp/tasks/dev/ingress-peer-recheck-2128-20261129-cCbm3i1A/README.md).
    At 21:35 UTC Kubernetes sign-in stalled on the affected peer again. Four direct IPv6 checks
    also timed out from the workstation. The default IPv4 checks passed, and the ordinary
    Kubernetes CLI recovered at 21:39 UTC. See the
    [issuer and IP family checks](tmp/tasks/dev/ingress-recurrence-2135-20261129-9h6Hcmpu/README.md).
    On November 30 the same peer timed out for Map and Splat. At 03:42 UTC all six authoritative
    servers returned the alternate address. Chrome rendered the full public model at 03:43 UTC.
    The affected peer still timed out on pinned Splat and registry requests. See the
    [browser and DNS checks](tmp/tasks/dev/ingress-splat-0342-20261130-D3z8ywG3/README.md).
    At 04:37 UTC all six authoritative servers returned the affected address again. The
    alternate ingress served the full default model, and Chrome rendered it over the local
    tunnel. See the
    [recurrence and full model check](tmp/tasks/dev/ingress-splat-0437-20261130-20e8b802/README.md).
    The 04:40 UTC alert bridge on Fullerton timed out on the same address during its runtime
    pull. It pulled the same digest on retry and completed at 04:42:32 UTC. See the
    [native events and monitoring comparison](tmp/tasks/dev/urgent-rule-recheck-0453-20261130-1otPJWSF/README.md).
  - [/] SKIP: Match the CVAT Redis stall to the backing Ceph placement groups. Both replicas
    saw the client's queued requests stop completing. The next nine write completions added
    96.816 seconds of combined write time. Redis throttling counters stayed flat. The disk
    behind `osd.151` reached 253 in-flight requests. The storage owner needs to match the Redis
    RBD image's acting groups and check the client and OSD logs from 18:21 to 18:28 UTC. The
    project account cannot read those logs. See the
    [raw I/O and CPU comparison](tmp/tasks/dev/cvat-redis-io-window-20261126-iawGDI/README.md),
    [OSD, disk, and image comparison](tmp/tasks/dev/cvat-rbd-attribution-20261126-BmgoVk/README.md)
    and the
    [storage and probe evidence](tmp/tasks/dev/cvat-autoscaler-1826-20261126-o4MmlL/README.md#storage-and-probes).
  - [/] SKIP: Obtain the platform logs for the two November 29 CVAT host reboots. Both
    monitoring replicas recorded two host outages. The second also had simultaneous exit
    records for the frontend and utility worker. The backend still has one ready endpoint, and
    the public API returned HTTP 200. The project account cannot read host logs. The platform
    owner needs the host, kubelet, and runtime logs for both windows. See the
    [host and workload timeline](tmp/tasks/dev/cvat-host-reboots-20261130-HZpVu62d/README.md).
  - [/] Qualify CPU-only verification for unchanged nightly reference ingestion. The original
    GPU Job completed at 12:13:09 UTC and reused all 777 PDFs. Separate CPU checks matched all
    source objects, the checkpoint, and both Qdrant indexes. MCP commit `a29edfa` adds the
    suspended CPU-first schedule and preserves one GPU writer for changed inputs. The candidate
    passed server dry run. The CPU image context matches the CI plan. The protected MCP branch
    has no runner with the required tag. The project account cannot create the admission policy
    binding for the restricted launcher. Keep the GPU schedule active. See the
    [native checks](tmp/tasks/dev/reference-gpu-admission-1202-Lf5RGmXI/README.md) and
    [build and access checks](tmp/tasks/dev/reference-cpu-ci-0044-CYqbZf/README.md).

- [/] Verify the November 30 04:13 UTC East Dagster backup and survey journal. The exact
  scheduled writer is running. One observer verifies its file receipt from the East claim.
  A second observer starts the full journal parse after the checksum reader passes. Confirm
  the same receipt, schema version, and product records. See the
  [writer and parser follow-up](tmp/tasks/dev/east-journal-1130-0410-y38e5gMO/README.md).

<!-- working-on: Create and verify daily East and Pacific mirrors of West ihv-data. -->

- [/] Create and verify daily East and Pacific mirrors of West ihv-data. Preserve the daily
  West refresh and its writers. Reuse the existing Pacific claim and paths in place. Keep
  replaced destination files and disable destination deletions. The East seed and all five
  checksum readers finished. Keep both schedules suspended until each full receipt passes
  independent destination-only readback. See the
  [East seed and readback handoff](tmp/tasks/dev/east-seed-completion-0401-20261129-dRdR3SOs/README.md).
  - [/] Shorten the East writer's destination metadata checks during proof merge. The local
    writer overlaps up to eight checks and preserves proof order and atomic output. Both
    reviews and the full gate passed. A Linux fixture produced identical output for 2,048 paths
    with a modeled metadata delay. GitLab job 199708 published the change. Measure proof merge
    on a full native run and qualify its independent readback. See the
    [writer wait and validation](tmp/tasks/dev/priority-waits-0146-20261127-bR8LiJ/README.md).
  - [/] Test releasing reader reservations after each checksum report. The operator tool starts
    indexed Jobs for a published round after earlier Jobs complete. It binds the relay to the
    exact writer UID and limits reader time to the writer's remaining budget. Both reviews and
    the full gate passed. The current admission check passed after the scratch fixture used
    separate node selector terms. A fresh reader verified all 500,000 proof rows on a second
    node. GitLab job 199708 published the one-round worker. Native indexed Jobs on two scratch
    claims released four reader Pods before round two started. The new readers verified the
    retained proofs and the independent readback checked all eight files. See the
    [indexed reader and readback check](tmp/tasks/dev/mirror-indexed-0143-xwXVym/README.md) and
    the
    [current fixture and admission checks](tmp/tasks/dev/continued-waits-1643-igcjLfYc/README.md).
    The original East seed and all five of its readers have completed. The maintained
    launcher created both indexed readers for a native scheduled writer on disposable claims.
    The writer and a separate readback verified all eight files. Qualify the launcher and
    full readback on the production data.
    See the
    [scheduled launcher and readback test](tmp/tasks/dev/mirror-scheduled-1128-y7AsdxG9/README.md),
    [live reservation and merge checks](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md),
    [launcher and native admission checks](tmp/tasks/dev/priority-waits-0102-20261127-d3wEa7/README.md)
    and
    [one-round reader validation](tmp/tasks/dev/priority-waits-0050-20261127-98zJh7/README.md).
  - [/] Apply bounded directory reads to the East destination inventory. Preserve path checks,
    writer ownership, and the full validation pass before transfer. The generated East writer
    uses four workers. GitLab job 199708 published the change. A native fixture on that digest
    verified the copy and destination readback. Qualify the full dataset and its independent
    readback before changing the live schedule. See the
    [implementation and validation](tmp/tasks/dev/east-destination-implementation-U5m8xy1E/README.md).
  - [/] Reduce retained memory in the destination-only readback. The worker releases the parsed
    receipt before rclone and reloads the path set from a verified checksum manifest. A Linux
    fixture verified all 998,928 files. Container peak fell from 2,048 to 1,651 MiB with zero
    memory limit events. Both reviews and the full gate passed. GitLab job 199708 published the
    change. Qualify the full scheduled readback at its existing limit. See the
    [readback measurements](tmp/tasks/dev/priority-waits-0031-20261127-1PG4e3/README.md) and
    the
    [parser peak comparison](tmp/tasks/dev/east-readback-decode-2356-20261126-IVkf7l/README.md).
  - [/] Qualify the published readback metadata change on the full production dataset. Verify
    the destination receipt without source access and record peak memory use. Keep the ongoing
    readback on its pinned digest. GitLab job 200062 published the verified image. A Kubernetes
    fixture checked 998,928 empty files and peaked at 1,896 MiB with zero memory limit hits or
    OOM events. See the
    [published image and smoke checks](tmp/tasks/dev/bridge-mirror-ci-95178-20261129-W6hmgz/README.md)
    and the [native fixture result](tmp/tasks/dev/mirror-full-size-ci-1951-20261129/README.md).
  - The active East readback mounts only the destination claim, read-only. It requests one CPU,
    4 GiB of memory, and 2 GiB of scratch. From 03:57 to 04:51 UTC on November 30, it read
    another 144 GB at 44.78 MB/s. At that rate it needs about 34 hours and has 47 hours
    before the deadline. The original Pacific writer still waits on CephFS metadata. Keep
    both schedules suspended until the independent readbacks pass. See the
    [current process comparison](tmp/tasks/dev/mirror-readback-0451-20261130-EoqGbWFJ/README.md)
    and the [readback budget](tmp/tasks/dev/east-readback-budget-2256-TVncWT/README.md).
    The East activation dry run changed only the suspend field. Enable East after its
    independent readback passes. See the
    [admission check](tmp/tasks/dev/east-readback-budget-2256-TVncWT/east-activation-preflight.json).
  - Pacific's read-only inventory checked 1,000,768 paths and cleared the reserve check. The
    original writer was OOM-killed during the initial copy. The pinned retry requests one CPU
    and 2 GiB on the original claims. It started after a West claim mount timeout and began
    inventory at 01:46 UTC. Both verification observers track the new writer UID. Keep both
    schedules suspended through independent readback. See the
    [retry and mount checks](tmp/tasks/dev/pacific-oom-0130-20261129-taRULWcT/README.md).
  - The Pacific retry opened its destination lock file and waited on CephFS metadata before the
    initial transfer. Its CPU counters stayed flat through 03:04 UTC. The cgroup had zero limit
    hits or OOM events. Both monitoring replicas saw slow Pacific metadata I/O and requests
    throughout the sampled window. The storage owner needs the pending request and client
    session for this writer. See the
    [writer, claim, and Ceph checks](tmp/tasks/dev/pacific-metadata-wait-0301-20261129-YuDbJq0P/README.md).
    At 05:59 UTC the kernel showed the Pacific writer already held its exclusive lock. The East
    reader held its shared lock. Both waited on CephFS metadata in both samples. The Pacific
    writer's CPU and I/O counters stayed flat. Both monitoring replicas still reported Pacific
    slow metadata requests and five incomplete data placement groups. See the
    [kernel locks and storage evidence](tmp/tasks/dev/regional-metadata-wait-0558-20261129-9zTwsWdp/README.md).
    On November 30 at 02:04 UTC, the read-only check on SDSC node 2-6 reached the same lock
    inode. CephFS refused a shared lock while the Tide-02 writer held it. The writer's read and
    write counters stayed flat. The suspended replacement passed a fresh server dry run. Before
    a handoff, verify that the original writer has stopped and the destination lock is
    available. See the
    [cross-node lock and admission checks](tmp/tasks/dev/pacific-cross-node-lock-20261130-DTwlnlP4/README.md).
    At 03:55 UTC the original writer still held the same lock with unchanged CPU and disk
    counters. Both replicas reported Pacific metadata delays and five incomplete placement
    groups. The operator trace now includes both mounted filesystem IDs and the exact client
    host. See the [live client trace](tmp/tasks/dev/pacific-client-trace-0354-20261130-CxjiJWFQ/README.md).
  - [/] Reduce the East reader metadata scan time with bounded concurrent file checks. Preserve
    both fingerprint checks and sorted checksum proofs. The full gate and a Linux fixture
    passed. GitLab job 199708 published the change. Measure a full East run with independent
    readback. The active seed continues on its pinned image. See the
    [metadata samples and verification](tmp/tasks/dev/east-metadata-rate-1236-20261126-KKsXk1/README.md).
  - The November 25 West refresh replaced four sampled files in the active East selection after
    its checksum pass began. The active worker requires an unchanged source inventory. The
    scratch snapshot check returned permission denied, and the namespace cannot create
    VolumeSnapshots. Qualify an immutable source view or reconcile changed paths before another
    seed. Keep the West refresh running. See the
    [source change and snapshot checks](tmp/tasks/dev/east-source-cohort-20261125-24Rsfp/README.md).
  - GitLab job 199336 published the worker that retains unchanged checksums and verifies
    changed paths in up to three passes. The running writer's source hash matches that release.
    Native CephFS copy and readback checks passed before release. Verify the current seed
    receipt and independent readback before activation. See the
    [reconciliation checks](tmp/tasks/dev/mirror-source-reconcile-20261125-hRfjcH/README.md)
    and the
    [live image check](tmp/tasks/dev/east-mirror-progress-1635-20261126-rsX700/README.md).
  - The third East seed reached 347,763 source checksums at the throughput check. Its observed
    rate puts one full source read at 21.8 hours. The East-node sample matched all six files on
    both claims. The West-node control timed out on East. The 20-hour daily limit remains
    unqualified. See the
    [throughput checks](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/README.md).
  - Two East read-only tests matched all 192 files. The hash rate with 32 workers rose by 28%
    to 31% over eight workers. Peak throughput was 50.4 MB/s. The daily job needs about 124
    MB/s for one read pass. Keep the schedules suspended. See the
    [checksum worker comparison](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/README.md).
  - Parallel East readers matched 128 files at 76.3 MB/s on two nodes and 192 files at 141.5
    MB/s on three nodes. The fourth node missed the start while pulling the image. Measure
    sustained read rates on both claims before changing the daily job. See the
    [parallel read checks](tmp/tasks/dev/east-four-node-check-20261125-613dNz/README.md).
  - Two West and three East readers verified the same 396 files in one start window. Rates were
    177.3 MB/s on West and 132.0 MB/s on East. The sample exceeded the one-pass floor on both
    claims. Qualify sustained throughput and exact result reconciliation before changing the
    daily job. See the
    [paired claim check](tmp/tasks/dev/regional-paired-check-20261125-UZh8a3/README.md).
  - A disposable CephFS fixture verified the cross-node receipt handoff. Both readers mounted
    the data read-only, observed the writer lock, and rejected stale plans and duplicate
    receipts. Next qualify exact receipt merging and source changes under the writer lock. See
    the [handoff check](tmp/tasks/dev/mirror-proof-transport-20261125-dsvvL7/README.md).
  - A native prototype merged read-only West and East receipts under the writer lock. It
    identified exact repairs and paths for recheck after source changes. A separate Linux test
    merged 997,122 paths in 45.4 seconds under a 2 GiB limit. Integrate the reducer with the
    scheduled worker. See the
    [merge checks](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/README.md).
  - The mirror worker now uses the receipt merger when parallel verification is requested. The
    full gate, native CephFS tests, independent readback and no-push image check passed. Verify
    the immutable image from
    [GitLab job 199336](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/jobs/199336). Qualify
    sustained throughput and relay storage before a complete production run. See the
    [worker checks](tmp/tasks/dev/mirror-relay-integration-20261125-hKdHbU/README.md).
  - The native verifier processed 997,122 synthetic paths with the exact committed modules. The
    2 GiB run came within 96 KiB of its limit. The 4 GiB run peaked at 3.01 GiB and reported
    zero memory limit events. Both runs finished in about 99 seconds. Three scheduled Jobs ran
    one writer and five readers on disposable claims. The writer retained the replaced data,
    and an East-only Job verified the exact receipt. Use 4 GiB and the tested scheduling
    pattern for the next production qualification. See the
    [native scale and schedule checks](tmp/tasks/dev/mirror-relay-native-scale-20261125-coRPr6/README.md).
  - The maintained renderer creates the suspended writer and indexed reader CronJobs from a
    matching GitLab CI receipt and bound claims. Two native scheduled slots completed with the
    first Pods retained. The independent reader verified both receipts. The renderer rejected
    the older CI image. Publish the current image and qualify the full-data copy and readback.
    See the
    [maintained schedule checks](tmp/tasks/dev/mirror-scheduled-plan-20261125-tvJmBS/README.md).

- [/] Trace the Central S3 redirects that interrupted the 12:21 Pacific alert-audit backup.
  Three conditional PUT attempts returned HTTP 302 without creating an object version. A later
  17:21 Pacific run retained an encrypted archive but could not upload its receipt. Preserve
  private versions and placement exclusions. The published diagnostics are live, and later
  scheduled backups passed independent restore. Use the next HTTP 302 to match gateway request
  logs and the HAProxy server slot with the gateway owner. The matched HEAD request reached an
  HAProxy Pod that recorded one new 3xx from `srv002`. See the
  [receipt failure](tmp/tasks/dev/priority-waits-1715-20261126-KXK2zL/central-failure/README.md),
  [release and redirect fixture](tmp/tasks/dev/central-audit-candidate-0014-xXsBPm/README.md),
  [route comparison](tmp/tasks/dev/central-route-1950-20261126-aEyc9h/README.md) and
  [prior scheduled restore](tmp/tasks/dev/central-audit-0221-20261130-2FADcKcf/README.md).
  Neither replica shows a Central 3xx counter increase in the 24 hours through 04:04 UTC on
  November 30. Signed reads recovered for the separate November 29 transport failure. Both
  exact failed prefixes contain zero retained versions or delete markers. See the
  [version and ingress checks](tmp/tasks/dev/central-redirect-window-0405-20261130-PDPgMRh4/README.md).
  The 05:21 UTC backup passed independent restore. All three monitoring routes matched its
  completion, and both named replicas recorded zero Central 3xx increases during the run.
  See the [scheduled restore and counter checks](tmp/tasks/dev/central-audit-0521-20261130-Vgd9CxPD/README.md).

- [/] Recover and verify the approved model and image-list bindings for the four held CASPAR
  Jobs. The retained performance and recovery receipts point to their own canonical model
  directories. Both camera screens classify these inputs as partial diagnostics. The shared
  list matches 14 of 1,307 performance images and 13 of 1,270 recovery images. Both models
  contain only clip 0006. The shared list covers clips 0006, 0007, and 0008. Recover the
  separate approved image lists and match the registered images before rendering a replacement.
  See the [native source readback](tmp/tasks/dev/caspar-source-lineage-20261130-ndfNIq3b/README.md) and the
  [source and registration checks](tmp/tasks/dev/caspar-cohorts-jBvQIkBi/README.md).
  - The separate temporal PINHOLE candidate passed native CASPAR on an RTX 2080 Ti. It kept all
    1,348 image bindings and the fixed intrinsics. The independent CPU readback matched all
    five model files. The candidate claim stays separate from the original scratch claim. See
    the
    [full candidate qualification](tmp/tasks/dev/caspar-retained-solve-0246-20261128-HfvOX45s/README.md).
    A new read-only Job matched all 1,348 registered names to both immutable approval lists.
    It verified five saved model files and listed the 18 approved images absent from the model.
    See the
    [native approval comparison](tmp/tasks/dev/caspar-frozen-list-0359-20261130-0rGVNzFg/README.md).
  - Keep the four original Jobs suspended and preserve their claims and ConfigMaps. The
    November 29 live check matched all four UIDs and specifications, both image lists, and both
    claim UIDs. A replacement needs a distinct Job because an existing Pod template cannot
    change. Run only after its input binding passes. See the
    [live hold check](tmp/tasks/dev/caspar-queue-reconcile-20261129-zvQ5Q7Eb/verified.json) and
    [template check](tmp/tasks/dev/caspar-hold-recheck-20261129-0RPQck/README.md).
  - All 11 archived worker versions have tracked sources. Preserve the nine retained ConfigMaps
    while Jobs still reference them. See the
    [source provenance](tmp/tasks/dev/splat-worker-source-ownership-20261125-tGQ8zx/README.md),
    [published runtime](tmp/tasks/dev/colmap-runtime-1303-20261126-lyG9vB/README.md), and
    [dedicated CASPAR release](tmp/tasks/dev/caspar-ci-replay-0100-anpbux/README.md).

- [/] SKIP: Further reception evidence is needed to assign the cause of 706 historical
  positions absent from searched gateway frames. The timing contains repeated five-minute
  spacing, with 696 positions before October 22 and ten afterward. New CRC-invalid capture
  supports future diagnosis but cannot recover previously discarded frames. Keep RF,
  transmission and gateway forwarding causes separate. The seven authenticated historical
  application omissions remain preserved without backfill. See the
  [timing and limits](tmp/tasks/sensors/atmos-gap-fix-20261117/README.md).

- [/] SKIP: Diagnose four November 26 scheduled Job deadlines from platform logs. Three 07:05
  UTC Jobs ran on Haosu-09 with cached images. Their Pods share a taint eviction cancellation
  at 07:10:09. The 07:00 bridge Job on `k8s-gpu-1.ucsc.edu` spent nearly its entire deadline
  waiting for image pulls. All four schedules later passed. Get kubelet and runtime logs for
  both nodes from 06:59 to 07:12 UTC. The outage and bridge freshness notification records are
  available. See the
  [deadline and delivery audit](tmp/tasks/dev/replica1-replay-0711-20261125-MxMMaO/README.md).

- [/] SKIP: Determine why fresh Pods lost access to the InfluxDB primary on
  `node-2-6.sdsc.optiputer.net`. Both replicas saw the node and its Calico Pod alternate
  readiness. Kubernetes recorded taint eviction events and replaced the primary on the same
  node. Two Multus socket refusals delayed the new Pod. Compare the exact Pod UIDs and times
  with the platform's kubelet, Calico and Multus logs. The alternate placement and a separate
  Ceph mount passed preflight. See the
  [network and replacement evidence](tmp/tasks/dev/influx-network-recovered-1244-KtNmshrW/README.md)
  and the
  [alternate placement preflight](tmp/tasks/dev/purpleair-recurrence-1050-Zshj7DUp/README.md#alternate-node-check).

- [/] SKIP: The Haosu-07 image pull delays need platform runtime logs. The November 25 13:28
  Pacific CVAT autoscaler had 12 seconds left after startup. A later Central backup reader
  missed its deadline on the same node. Its image pull took 403 seconds including wait time.
  Both Prometheus replicas show that a 424-second pull of a 10 to 20 GB image overlapped the
  reader's wait. The node then reported disk pressure and removed 47 images for space. Two
  scheduled CVAT Jobs subsequently completed on the node. Ask the platform owner for kubelet
  and runtime logs for both pull windows and the effective pull configuration. See the
  [Central reader recurrence](tmp/tasks/dev/haosu-recurrence-20261125-aGOzJs/README.md).

  The original CVAT Job reached its deadline after its image pull took 256 seconds including
  waiting. The same node recorded 44 image removals for space after the image was last seen
  cached. A PurpleAir pull waited more than two minutes. A separate 144-second runtime pull
  overlapped the CVAT request. On Sphinx, a Dagster pull waited 143 seconds and started as the
  autoscaler pull ended. The 14:24 Pacific scheduled Job completed on Haosu-07. See the
  [image pull evidence](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/README.md) and
  the [same-node recovery](tmp/tasks/dev/east-checker-rate-20261125-fPlwAD/haosu-cvat.md).

- [/] SKIP: The PAS registry timeout needs platform resolver and runtime logs. The November 25
  scheduled CVAT Job and a separate pinned-image probe on `pas.minn.net.internet2.edu` timed
  out at `128.206.234.79:443`. An unchanged DNS control on the node resolved `163.253.29.25`
  and received HTTP 401. Ask the platform owner to trace both kubelet pull attempts. The CVAT
  autoscaler excludes the node. Review the hold on December 2. Require the original pinned
  image pull and autoscaler Job to pass on the node before release. The next three scheduled
  Jobs finished in 16 to 17 seconds. The public API returned HTTP 200. See the
  [recurrence and placement check](tmp/tasks/dev/pas-registry-followup-20261125-eFAwnY/README.md)
  and the
  [original failure](tmp/tasks/dev/cvat-autoscaler-cold-pull-20261125-ODmm3q/registry-address-followup.md).

  The November 27 01:21 UTC Central backup hit the same registry address and port on PAS.
  Kubernetes marked the original Job failed at 01:36:08 UTC. Both Prometheus replicas and the
  public endpoint saw the terminal failure. The 02:21 UTC backup passed off PAS with
  independent readback. Keep the PAS hold until both original workloads pass their node checks.
  See the
  [02:21 placement and readback](tmp/tasks/dev/priority-waits-0221-20261127-2jMXYX/README.md)
  and the
  [terminal result](tmp/tasks/dev/pas-central-placement-0126-20261127-Khdb4Q/original-central/README.md).

- [/] SKIP: Explain the 18:20 Pacific CVAT autoscaler Pod exit from kubelet and runtime logs.
  The main container ran for 15 seconds and exited 255 with reason `Unknown`. Both image pulls
  passed. The observer captured empty logs. Both Prometheus replicas recorded the replacement
  Pod and successful Job completion on the same node. Neither replica recorded a Job failure
  alert, and the delivery archive has no notification for the retry. Both replicas record a
  02:16 UTC host reboot onto a newer kernel and a 02:18 kubelet start. Node counters show
  sandbox start and stop errors around the Pod exit. Get kernel, kubelet and runtime logs for
  November 26 from 02:10 to 02:25 UTC. See the
  [host and runtime evidence](tmp/tasks/dev/cvat-exit255-followup-20261125-jbFBgv/README.md),
  the [Pod retry evidence](tmp/tasks/dev/cvat-autoscaler-recurrence-20261125-tGuIAn/README.md)
  and the
  [alert audit](tmp/tasks/dev/urgent-readiness-0239-20261125-d0d03Y/cvat-alert-audit.md).

- [/] SKIP: The older CVAT autoscaler failures still lack some original Pod logs and a proven
  Redis fsync cause. Preserve the captured logs and events. Reopen runtime diagnosis if
  failures recur. The current Redis Pod reports 206 slow-fsync warnings and successful AOF
  writes. One warning preceded application startup for the 04:48 UTC timeout. Neither of the
  two captured deadline Jobs overlapped a warning after application startup. Two Jobs that did
  overlap warnings completed. Keep the original logs for future comparison. The exact West
  version search found no archives for three older deadline failures and the exit-255 Pod. See
  the
  [older Job and Pod search](tmp/tasks/dev/cvat-autoscaler-archive-20261126-QEaazP/README.md)
  and the
  [fsync timing check](tmp/tasks/dev/cvat-redis-fsync-followup-20261125-hBckLv/README.md), the
  [repeat failures](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#cvat-autoscaler),
  the [deadline evidence](tmp/tasks/dev/urgent-20261124-jIn6Jf/README.md#cvat-autoscaler) and
  the [Redis checks](tmp/tasks/k8s/redis-resume-20261117/spot-check-20261123-nkwudF/README.md).
  On November 27 Haosu-05 refused a containerd connection. A new autoscaler Job reached its
  deadline after the worker logged an empty queue. The next three scheduled Jobs completed.
  Obtain the platform logs from 20:51 to 20:59 UTC for the missing container task and delayed
  Pod removal. See the
  [new runtime and recovery evidence](tmp/tasks/dev/cvat-sandbox-2052-PvoyGM/README.md).

  The 22:02 UTC failure on SDSC node 2-9 followed a kubelet restart. CVAT and GitLab runner
  image pulls each waited about 314 seconds. A later same-node CVAT check passed with the
  images cached. Obtain the platform kubelet and runtime logs from 21:53 to 22:08 UTC to
  identify what held both pulls. See the
  [restart and paired pull evidence](tmp/tasks/dev/cvat-node29-pull-timeline-2214-CgAV45/README.md).

  On November 30 the 03:57 UTC autoscaler Job reached its deadline. Its retained Pod exited
  with code 255 at 04:00:48 UTC, 34 seconds after `prp-gpu-2.t2.ucsd.edu` rebooted on the
  same kernel release. Later scheduled Jobs passed. Obtain host, kubelet, and runtime logs
  from 03:57 to 04:05 UTC to determine why the node rebooted and the Pod did not recover.

- [/] SKIP: The readings API standby's initial HTTP stall has no established cause. Diagnose
  the two probe-triggered restarts from new recurrence evidence before selecting a database
  repair. Historical metrics show no OOM or sustained CPU or memory exhaustion. Private
  failure-phase and runtime diagnostics are now active. On November 25 six direct health
  requests passed within five seconds. Both Prometheus replicas showed no failed liveness
  samples in four hours. On November 26 both replicas recorded about 5,760 successful probes
  over 24 hours and no failed-probe samples. The public read and the API Pod's standby service
  checks passed. The public client also downloaded 21,635 readings in three pages. All six
  five-second Pod health checks passed. The original request parameters and runtime samples are
  unavailable. Keep the historical stall open for matching recurrence evidence. See the
  [three-page download and probe checks](tmp/tasks/dev/standby-download-recheck-20261126-x7wEqb/README.md)
  and the
  [24-hour and service-path checks](tmp/tasks/dev/standby-recheck-1708-20261126-wlvwYk/README.md).
  Preserve previous logs, query activity and exact container identities on recurrence. Preserve
  probes, limits, source downloads and scientific results. See the
  [probe check](tmp/tasks/dev/urgent-standby-20261125-dQuCZQ/README.md#standby-health) and the
  [failure metrics](sensors/influxdb/public_api/README.md#upstream-failure-evidence).

- [/] Reduce Qdrant requests on its next coordinated restart. The live template holds 800
  millicores and 1,280 MiB. The original Pod and Bound claim remain in use. The observer checks
  the December 1 02:00 UTC restart, verifies both services, and restores the original update
  strategy after the replacement passes. See the
  [resource and restart checks](tmp/tasks/dev/resource-audit-2037-20261129-rPnoDkYx/README.md).
  An East-only restore at the staged budget matched the exact snapshot checksum and all 19,923
  points. Peak memory was 576.5 MiB, and two vector searches matched. See the
  [data restore check](tmp/tasks/dev/qdrant-east-budget-2056-20261129-nmvCWUUT/README.md).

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

- [/] Ask NRP to deploy the Kafka memory accounting correction in the portal. The reviewed
  patch applies to upstream and passes the full Go suite. The project account cannot deploy it.
  Verify that the deployed query reads only the current container after a restart. Retired
  samples aged out at the November 30 check. Both formulas then gave 41.28% across all three
  monitoring routes, and no broker cgroup recorded a memory limit hit or OOM event. Keep the
  current StatefulSet placement hold. See the
  [patch and rollout evidence](tmp/tasks/dev/kafka-accounting-fix-0232-20261128-yZiDSDRl/README.md),
  [prepared commit](tmp/tasks/dev/purpleair-kafka-2250-20261129-xfjqNP2S/README.md) and the
  [age-out and broker checks](tmp/tasks/dev/kafka-ageout-0217-20261130-cG90n3oD/README.md).

- [/] SKIP: Trace the Ceph stalls during the ThingsBoard Kafka replication failures. On
  November 28 all three brokers stayed Ready while 653 partitions lost replicas and up to 622
  fell below minimum ISR. The controller timed out on broker heartbeats. All three broker
  volumes use the `rook` RBD pool. The storage owner needs the acting placement groups and
  operation logs for the affected broker volumes. See the
  [live checks](tmp/tasks/dev/kafka-accounting-fix-0232-20261128-yZiDSDRl/README.md#live-recheck).

  - Both monitoring replicas identified four down OSDs on two NotReady UCR hosts. All three
    Kafka mounts match their exact CSI handles. Broker 0 lost readiness, and the 03:33 UTC
    check found 653 partitions below minimum ISR. See the
    [RBD and host evidence](tmp/tasks/dev/kafka-rook-0327-20261128-ll8LUZPJ/README.md).
  - On November 30, all 666 partitions passed the native Kafka checks. The 00:20, 00:30, and
    00:40 UTC PurpleAir records matched in InfluxDB and both ThingsBoard database copies. Both
    replicas still saw four down OSDs and 12 slow operations in `rook`. The project account
    cannot read Rook logs. See the
    [replication and delivery checks](tmp/tasks/dev/kafka-recovery-20261130-EfMjYOng/README.md).

- [/] Reduce the extra West ThingsBoard recovery copy's memory after its RBD pool recovers. The
  six-day total memory peak across both monitoring replicas was 3.03 GiB. Kubernetes accepted 8
  GiB requests and limits in a server dry run. The exact pool has 211 degraded placement
  groups. Keep the current copy streaming on its original claims. Recheck storage and
  replication before the resource change. See the
  [memory and pool preflight](tmp/tasks/dev/thingsboard-west-recovery-1948-20261129/README.md).

- [/] Qualify 8 GiB for the ThingsBoard Pacific PostgreSQL replica at its next coordinated
  restart. Its seven-day total memory peak was 3.37 GiB, and Kubernetes accepted the candidate
  in a server dry run. The Pacific RBD pool has 32 clean placement groups. Check the owning
  Pod, original claims, and WAL catch-up after the restart. Keep the West production Cluster
  at 16 GiB per instance. Its current primary reached 12.55 GiB. See the
  [memory and replication preflight](tmp/tasks/dev/cnpg-memory-0346-20261130-4sENpzR5/README.md).

- [/] Identify clients that still use the legacy ThingsBoard MQTT hostname. Confirm the
  hostname's intended routing with its owner before changing public DNS or removing the
  ingress. The production LoadBalancer answers MQTT on port 1883. See the
  [live route comparison](tmp/tasks/dev/thingsboard-mqtt-route-20261129-POfsfn/README.md). No
  project checkout, live Pod specification, controller, ConfigMap, or Studio container command
  or environment referenced the legacy hostname. The hostname owner still needs to identify
  independently configured clients. See the
  [client inventory](tmp/tasks/dev/legacy-mqtt-inventory-2020-20261129-E10e7Ubk/README.md).

- [/] Review overdue node exclusions against their original workloads. The live registry
  matches Git. On November 25 the reviewer found 56 due node entries and three due process
  entries. A native Job using the weekly template returned the same list and the expected
  exit 1. On November 26 the reviewer found 57 node entries and four process entries. The two
  newly due GPU holds have platform `NoSchedule` taints on Chase CI 01 and Haosu-21. Their
  original workload probes remain blocked. The November 23 scheduled Pod reached a terminal
  error. Its logs have expired. See the
  [newly due GPU rules](tmp/tasks/dev/node-review-1013-20261126-3yAIqN/README.md). Both
  replicas also reported zero allocatable GPUs and two `NoSchedule` taints on Haosu-22. Cisco1
  and `bak-hpc1.csub.edu` reported Ready and had no blocking taints. The NRP account
  utilization gate denied the 100-millicore reviewer dry run at 16:30 UTC. After admission
  recovered, the native reviewer matched the local report for all 57 node and four process
  entries. The diagnostic wrapper advanced the CronJob's success time while the reviewer still
  reported overdue entries. Both replicas cleared the stale alert, and SMTP accepted a recovery
  email. Use standalone Jobs for future diagnostics and verify the next natural schedule. The
  wider audit matched 47 recorded success times to scheduled Job evidence. Three older success
  times still lack supporting Job records. Keep each hold until its workload passes. See the
  [54-CronJob audit](tmp/tasks/dev/cron-integrity-2330-20261126-KHDsmC/README.md#cronjob-ownership),
  [schedule and alert audit](tmp/tasks/dev/node-review-2325-20261126-tJeMSA/README.md), the
  [native reviewer output](tmp/tasks/dev/native-followups-1802-20261126-lct1ZP/reviewer.md) and
  [current review and admission checks](tmp/tasks/dev/node-review-1629-20261126-GNePp2/README.md).
  The standalone November 27 reviewer matched all 57 node entries and four process entries in
  the local report. It had no CronJob owner. The weekly schedule retained its prior success
  time. See the
  [native reviewer result](tmp/tasks/dev/admission-recovery-0756-Z6opRLfg/reviewer.md).
  November 25 metrics showed 37 Ready hosts without a reported blocking condition, taint or
  scheduling flag. Sixteen other Ready hosts had a blocker. Six hosts lacked Ready
  confirmation. Cisco1 passed the idle CVAT autoscaler read in 187 seconds. Cisco1 and
  `bak-hpc1.csub.edu` read healthy archive heartbeats from the deployed image. Cisco1 also
  passed the live Dagster health check against an active direct ODM launcher. The same launcher
  later succeeded. A Cisco1 check used the deployed bridge to read saved state and confirm 108
  terminal Job UIDs. Delivery, capture and active CVAT import still need native checks for this
  hold. See the [alert bridge read](tmp/tasks/dev/cisco1-bridge-read-20261125-LHNtTT/README.md)
  and the
  [scheduled reviewer audit](tmp/tasks/dev/urgent-alert-drift-20261125-ppYbD4/README.md), the
  [live review and node comparison](tmp/tasks/dev/node-review-live-20261125-gzJm3j/README.md),
  [Cisco1 checks](tmp/tasks/dev/cisco1-cvat-review-20261125-fVkvVw/README.md), the
  [active Dagster check](tmp/tasks/dev/cisco1-dagster-review-20261125-z6wQuq/README.md) and the
  [CSU heartbeat check](tmp/tasks/dev/csub-heartbeat-review-20261125-tscxbm/README.md). The
  November 27 standalone CSU bridge check read 70 firing alerts and confirmed 60 Job UIDs. Both
  named replicas answered. The 13:18 UTC fixture missed startup due to CPU capacity. The 19:38
  UTC retry completed on the same node and passed simulated delivery retry and capture.
  Production delivery and capture still need qualification. Review again on December 4. See the
  [native CSU bridge check](tmp/tasks/dev/csub-bridge-1200-3yN7NThI/README.md) and
  [successful fixture and registry review](tmp/tasks/dev/csub-retry-nPJEGi/README.md).

  The 23:02 UTC control captured and encrypted 56 CVAT backend files on Fullerton GPU 06. The
  source mount was read-only and the control made zero object storage writes. Scheduled backup
  and coordinated cloud capture on the node still need qualification. See the
  [CVAT workload and held-node checks](tmp/tasks/dev/held-node-recheck-2259-wuNhL2/README.md).

  The 23:05 UTC coordinated capture failed before its cloud inventory. Fullerton opened TCP
  connections and received the PostgreSQL SSL reply from the service and primary Pod. Both
  connections timed out during TLS negotiation. The last successful backup host passed both
  paths. Keep the hold and trace the Fullerton path with the platform owner. See the
  [paired TLS evidence](tmp/tasks/dev/fullerton-coordinated-capture-2304-XF52Bk/README.md).

  The next paired test passed TLS on both Fullerton paths at an effective TCP MSS of 1,388
  bytes. Both default paths timed out at 1,398 bytes in the last pair. The control host passed
  at its default size. Keep the hold pending a platform trace. See the
  [segment-size evidence](tmp/tasks/dev/fullerton-tls-packet-size-2310-6bUkP6/README.md).

  On November 29 all ten Fullerton default TLS attempts timed out. All ten smaller-segment
  attempts passed. Four traces received the PostgreSQL SSL response but zero TLS bytes. The
  control host passed all 20 attempts. Keep the backup hold pending a platform trace. See the
  [paired TLS checks](tmp/tasks/dev/fullerton-cvat-recheck-2025-20261129-plcywMdN/README.md).

  In four more Fullerton traces, the client recorded TCP acknowledgments for all 1,536
  ClientHello bytes and received zero TLS bytes. Both PostgreSQL routes had the same result.
  The platform owner needs the server-side TLS and packet trace. See the
  [socket counters](tmp/tasks/dev/fullerton-cvat-tcp-acks-2029-20261129-hGEH3gEF/README.md).

  On November 30 both replicas agreed that 27 of the 51 hosts due for review were Ready and had
  no reported scheduling blocks. The East alert-audit schedule permits Fiona after full backup
  and independent restore. The first scheduled backup after that change also passed restore and
  monitoring checks. See the
  [scheduled restore](tmp/tasks/dev/fiona-east-placement-20261130-6dJdrlNB/east-0231/README.md).

  USD passed two native Dagster health checks during an active ODM run. The live Dagster health
  schedule now permits USD. Its shared monitoring hold still needs a separate workload check.
  See the [USD release evidence](tmp/tasks/dev/usd-dagster-review-20261130-M8R8HKBF/README.md).
  The backup deadman also read its live heartbeat on USD with the deployed image. The isolated
  probe made zero transition writes. The original monitoring workflows still need
  qualification. See the [backup heartbeat check](tmp/tasks/dev/usd-backup-deadman-0402-20261130-5wFso7Dt/README.md).

  Shore c5930 is eligible for the ThingsBoard backup after the image, dump, and production
  claim checks passed. Verify the next natural backup at 02:30 UTC on December 1 and record its
  actual node. See the
  [placement checks and observer](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/README.md).

  - [/] Verify the November 30 16:00 UTC natural node review. The live registry predicts 46 due
    node entries and four due process entries. The active observer checks the exact scheduled
    Job, reviewer log, and last success timestamp. See the
    [observer checks](tmp/tasks/dev/shore-c5930-placement-20261130-trDitJhp/weekly/armed.json).

<!-- working-on: Diagnose the recurring InfluxDB standby writer timeouts. -->

- [/] Diagnose the recurring InfluxDB standby writer timeouts. Three retained watchdog failures
  report HTTP 500 write timeouts. The primary logs 279 timeouts. In the worst overlapping
  minute, the standby data disk averaged 36.5 seconds per completed write. On November 25 the
  primary logged ten more timeouts. Four fell in a minute with 4.45-second mean writes. Longer
  disk delays also occurred without logged timeouts. Standby HTTP 500 counters match all ten
  primary timeout logs in six scrape intervals. The first six responses averaged 10.175
  seconds. The later four averaged 20.002 seconds. The live stream returned HTTP 204 at the
  latest check with 7.52 MB queued. Logs and HTTP counters show no new write timeouts from
  21:11 to 23:09 UTC. The standby monitor now exports the single storage-writer timeout counter
  on both replicas and the public endpoint. Compare its next increase with the primary errors
  and standby HTTP responses. Identify the cause before changing standby or replication
  settings. In the next six hours, both replicas kept the writer counter at 1,036 and the HTTP
  500 count at 961. Both database logs had no new timeout entries. Replication returned HTTP
  204 with 8.24 MB queued. The observer captured two new timeouts at 19:13 UTC on November 26.
  The primary logged one replication HTTP 500. The standby recorded one 20-second HTTP 500. Its
  `Date` label can come from the primary replication header, as the pinned parser check
  confirms. The writer counter measures timeouts while waiting for shard writes. The disk
  showed higher write latency in the same window. Both Pods stayed Ready, and replication
  returned HTTP 204. Correlate individual requests and writer stages before changing settings.
  See the
  [new timeout and disk comparison](tmp/tasks/dev/influx-writer-recurrence-1913-20261126-kT3LUG/README.md),
  the [counter follow-up](tmp/tasks/dev/influx-timeout-followup-20261125-ehEdT2/README.md), the
  [writer counter verification](tmp/tasks/dev/influx-writer-stages-20261125-D9GxsN/README.md),
  [standby response comparison](tmp/tasks/dev/influx-replication-target-metrics-20261125-lZvMJ9/README.md),
  [live replication check](tmp/tasks/dev/influx-replication-live-20261125-hYEt4K/README.md),
  [November 25 comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#influx-replication-and-snapshot-timing)
  and the
  [earlier comparison](tmp/tasks/k8s/health-recovery-2026-11-18/resume-2345-20261123-dQQT0n/README.md).
  - At 04:11 UTC on November 27, both replicas recorded eight writer timeouts and four
    20-second HTTP 500 responses. The pinned wrapper can wait on a failed data write and a
    second write to the error bucket before returning one HTTP error. The isolated replay
    verifies that path. The standby disk completed one or two writes during the 04:11 minute,
    and both replicas recorded Ceph slow operations. Replication returned HTTP 204 at recheck.
    The active observer captures writer stacks on the next increase. See the
    [timeout correlation and pinned replay](tmp/tasks/dev/influx-writer-recurrence-0411-20261127-Bmpwxj/README.md).
  - The 21:33 UTC observer captured WAL writes in three profiles. Two showed waits on the WAL
    mutex. Both replicas recorded 21 writer timeouts and 11 HTTP 500 responses across two
    windows. The primary logged 11 replication timeouts. The live stream returned HTTP 204. The
    new observer stays active after a capture. See the
    [writer profiles and disk comparison](tmp/tasks/dev/influx-wal-2133-2322-6AlYH4/README.md).
  - From 00:56 to 00:59 UTC on November 28, both replicas recorded 16 writer timeouts and eight
    HTTP 500 responses. Eleven profiles showed writers waiting on the WAL mutex. The changed
    reverse bridge started after the last timeout. Replication later returned HTTP 204. See the
    [new profiles and disk comparison](tmp/tasks/dev/influx-wal-0056-aob5x3/README.md).
  - The prior observer finished at 23:29 UTC on November 28. Both replicas and the public route
    held the timeout counter at 118 through 03:55 UTC on November 29. Both replicas also kept
    the write HTTP 500 counters flat. A new 24-hour observer uses the same standby container.
    The idle profile had zero writer groups. See the
    [gap review and live observer](tmp/tasks/dev/influx-observer-rearm-0355-20261129-RxR9UzYs/README.md).
  - At 06:07 UTC on November 29, six replication requests timed out. Both monitoring replicas
    recorded six HTTP 500 responses and 12 standby writer timeouts. Both saw two disk requests
    in flight and no completed writes across 90 seconds. Three writer profiles showed waits on
    the WAL mutex. Replication returned HTTP 204 afterward. The storage owner needs the RBD
    client and OSD records for that window. See the
    [writer, disk, and response evidence](tmp/tasks/dev/influx-wal-0607-20261129/README.md).
  - Bind the standby timeout to its exact southeast RBD image. Both replicas show 90 seconds
    without a completed image write. The next reported 27 writes averaged 8.84 seconds. The
    three largest OSD write delays occurred on `sdmz-dtn.sox.net`. The storage owner still
    needs the acting placement groups and operation logs. See the
    [RBD client, image, and OSD evidence](tmp/tasks/dev/influx-rbd-binding-0643-20261129-24lmA7mr/README.md).
  - The same standby image stalled again at 06:46 UTC. Both replicas recorded five HTTP 500
    writes and nine internal timeouts. They saw 75 seconds without an image write completion.
    The next 16 writes averaged 10.53 seconds. Replication returned HTTP 204, and the two
    databases matched 311 rows across the incident window. See the
    [recurrence and data comparison](tmp/tasks/dev/influx-standby-recurrence-0646-20261129-DqaK3ufQ/README.md).
  - On November 30 the primary logged two replication timeouts near 00:17 UTC. Both replicas
    recorded three standby writer timeouts and two HTTP 500 writes. The same RBD image
    continued completing writes. Both replicas found their highest sampled OSD write latency on
    `osd.36` at `dtn.365dc.sox.net`. The storage owner still needs the image's acting placement
    groups and operation logs. Replication returned HTTP 204, and both databases matched 392
    typed rows. See the
    [new timeout and data comparison](tmp/tasks/dev/influx-wal-0017-20261130-Ta3PtxDW/README.md).
  - At 02:58 UTC on November 30 both replicas recorded ten writer timeouts and five HTTP 500
    writes. The standby RBD image recorded 90 seconds without a completed write. The longest
    gap across seven active images in the same pool was 45 seconds. Nine profiles showed WAL
    mutex waits. Replication returned HTTP 204, and both databases matched 501 typed rows.
    The storage owner needs the acting placement groups and operation logs for the exact
    client. See the
    [client and comparison evidence](tmp/tasks/dev/influx-wal-0258-20261130-1QbrylK7/README.md).
  - From 04:17 to 04:21 UTC both replicas recorded 12 standby writer timeouts and 12 HTTP 500
    writes. Two completions on the same RBD image averaged 59.92 seconds. Both replicas saw
    their largest OSD write mean on `osd.18` at the same host as the 02:58 incident.
    Replication returned HTTP 204 and both databases matched 357 typed rows. See the
    [second recurrence and readback](tmp/tasks/dev/influx-wal-0419-20261130-gSO1KWSX/README.md).
  - At 04:26 UTC, both replicas recorded eight writer timeouts and eight HTTP 500 writes.
    The image completed writes in every sample. Its highest sampled write mean was 47.38 ms.
    Six profiles showed WAL mutex waits. Replication returned HTTP 204 and both databases
    matched 247 typed rows. See the
    [04:26 comparison](tmp/tasks/dev/influx-wal-0426-20261130-fP8h3Dwm/README.md).
  - At 05:12 UTC, both replicas recorded nine writer timeouts and five HTTP 500 writes. The
    same RBD image had 45 seconds without a write completion. The next three writes averaged
    25.88 seconds. The mutex and block profiles showed WAL contention. Replication returned
    HTTP 204, and both databases matched 317 typed rows. The storage owner still needs the
    image's acting groups and operation logs. See the
    [05:12 incident checks](tmp/tasks/dev/influx-wal-0512-20261130-4izegGgM/README.md).
  - From 05:56 to 06:00 UTC the primary recorded 16 replication timeouts. Replication then
    returned HTTP 204. Direct reads matched all 506 typed rows across 34 measurements. See the
    [timeout log](tmp/tasks/dev/influx-wal-0556-20261130-D9CRju9j/logs.json) and
    [typed readback](tmp/tasks/dev/influx-wal-0556-20261130-D9CRju9j/typed-readback.json).

- [/] SKIP: Determine why the Kueue manager probes failed on November 25. The Kueue Deployment
  had zero available replicas from 12:08:30 to 13:48:30 UTC. The two managers recorded 15
  exit-137 restarts near failed liveness probes. All 11,912 Job CREATE errors matched Kueue
  webhook call errors by API server. The CVAT autoscaler, alert-email bridge and InfluxDB
  snapshot schedules recovered. Obtain the Kueue manager logs, kubelet events and webhook
  EndpointSlice history for the two Pod UIDs. The project account cannot read those records.
  See the
  [Kueue and admission timeline](tmp/tasks/dev/admission-webhook-recheck-20261126-wr86sS/README.md)
  and the
  [admission comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#job-admission-during-the-snapshot-gap).
  Both replicas show zero CPU throttling around all 15 restarts. Other Pods continued passing
  probes on both nodes. Confirm the effective manager probes and get the kubelet HTTP results.
  See the
  [restart controls](tmp/tasks/dev/priority-waits-0207-20261127-Iht2iT/kueue-pressure.md). Both
  replicas recorded Deployment generation 10 throughout the outage. The same ReplicaSet
  replaced its USRA manager with a Pod on Haosu-20 at 12:07:28 UTC. The first zero-availability
  sample followed within 48 seconds. Include the replaced Pod UID in the platform log request.
  See the
  [rollout and Pod history](tmp/tasks/dev/kueue-rollout-history-20261129-vYP176/README.md).

- [/] Qualify the existing Pacific shared-media claim for daily replication. Two West controls
  and two Pacific controls previously failed to mount `ihv-data-cephfs` before code started.
  CSI reports `DeadlineExceeded` and an existing operation after successful attach. The
  November 23 probe confirms the original claim UID and spec. A November 24 read-only probe on
  the node named in the attachment alert reproduced the existing-operation error. Both
  Prometheus replicas previously reported the November 23 attachment as attached without a
  consumer Pod. The November 25 history shows 470 attachment samples, all attached. Both alerts
  fired in the 14:23 Pacific check. Two later failed kube-state-metrics scrapes preceded alert
  resets. Both alerts returned to firing by 19:53 Pacific. The original claims remain Bound and
  attached with no live consumer. Both replicas saw the shared-media attachment present with
  the alert pending at 10:37 UTC on November 26. The pool still had five incomplete placement
  groups and slow metadata warnings. See the
  [latest Pacific comparison](tmp/tasks/dev/east-reader-stage-1035-20261126-enCs4R/README.md).
  Both attachment alerts were firing at 11:25 UTC. Both replicas showed zero mounted-volume
  capacity series for 67 Pacific claims. Three Pacific OSDs report down and out. Their
  `activate` init containers report `CrashLoopBackOff`. Have the storage owner match the
  affected OSDs to the five incomplete groups and check the init logs. See the
  [Pacific OSD evidence](tmp/tasks/dev/urgent-recheck-1126-20261126-JgqNGb/README.md#pacific-cephfs).
  The 13:48 UTC metrics show pool totals. The storage owner still needs the acting OSDs for the
  five incomplete groups. Both attachments remain present. See the
  [Pacific metric checks](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#pacific-cephfs).
  Both replicas saw the same five incomplete groups and three OSDs down and out in all returned
  samples from November 19 at 18:05 UTC through November 26 at 20:00 UTC. The three `activate`
  containers report errors and 2,355, 6,191, and 13,201 restarts. See the
  [Pacific OSD and pool timeline](tmp/tasks/dev/pacific-osd-timeline-20261126-fIdPUp/README.md).
  The two attachment nodes and their CephFS CSI Pods report Ready. Have the storage owner
  inspect the captured CSI Pod identities, mount attempt, and Pacific pool. CSI Pod logs and
  direct attachment and Ceph filesystem reads require platform access. Preserve the original
  claim and qualify its mount and in-place copy before activation. Both replicas still saw five
  incomplete groups and two firing attachment alerts at 23:02 UTC. Both original claims
  remained Bound. See the
  [23:02 Pacific recheck](tmp/tasks/dev/regional-audit-2302-20261126-xomKLj/README.md) and the
  [attachment alert reset](tmp/tasks/dev/mirror-proof-merge-20261125-v6bRim/pacific-alert-reset.md),
  [CSI node and attachment check](tmp/tasks/dev/pacific-csi-node-health-20261125-ZEA4ud/README.md),
  the [mount control check](tmp/tasks/dev/pacific-mount-inventory-20261125-FKIes4/README.md),
  the [attachment and pool comparison](tmp/tasks/dev/pacific-csi-20261125-EJZJOO/README.md),
  the
  [latest raw read](tmp/tasks/dev/urgent-runtime-20261125-bVpHGD/README.md#waits-and-holds),
  the
  [attachment evidence](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#pacific-attachment)
  and the
  [native evidence](tmp/tasks/k8s/health-recovery-20261124-VuUXMx/README.md#shared-media). At
  02:40 UTC both replicas still saw five incomplete groups. The provisioner logged 2,547
  failures for an old replacement claim that the native API could no longer find. Both replicas
  still saw the original volume and attachment. The storage owner can trace the old operation
  by its UID. See the
  [exact claims and CSI events](tmp/tasks/dev/priority-waits-0239-20261127-gljmFf/README.md#pacific-storage).

  At 15:55 UTC both replicas missed the current attachment samples while the exporter was down.
  All 57 earlier samples still showed both attachments. Both claims remained Bound. The pool
  still had five incomplete groups. Keep the schedule suspended. See the
  [scrape and claim checks](tmp/tasks/dev/bridge-node2-6-1552-DZ5rI5yp/pacific-recheck.md).

  At 21:29 UTC two native Jobs mounted the original claim read-only. The second found
  `IHV_UPLOAD` and no `IHV` or `.ihv-mirror`. Both replicas still reported five incomplete
  groups. A read-only inventory mounted West and Pacific and started the capacity comparison.
  Verify its transfer estimate and reserve before seeding. Keep Pacific suspended until a
  complete seed and independent readback pass. See the
  [mount and inventory checks](tmp/tasks/dev/pacific-reattach-2128-vJ7aSP/README.md). Two
  additional West hosts passed read-only mounts of both claims. The published mirror image and
  original claim UIDs are pinned in the seed plan. Server dry runs admitted the writer and both
  indexed reader Jobs at one CPU and 2 GiB requested per Pod. Check the completed capacity
  receipt before creating the seed. See the
  [seed plan and admission](tmp/tasks/dev/pacific-seed-plan-2206-axlFhH/README.md).

  A handoff watches the original inventory Job. After it passes the 256 GiB reserve check, the
  handoff verifies the claim identities and runs a fresh admission check before creating the
  pinned writer. Start the reader Jobs after the writer publishes its checksum assignments. See
  the [writer handoff and tests](tmp/tasks/dev/pacific-seed-handoff-2223-tgHawF/README.md).

  Extend the original inventory deadline to four hours. Both observers follow the same Job. See
  the
  [deadline and handoff checks](tmp/tasks/dev/pacific-inventory-deadline-2234-rUI75X/README.md).

  The checksum reader handoff waits for all five assignments and the same running writer
  container. Keep the schedule suspended until the seed and destination-only readback pass. See
  the [reader handoff and tests](tmp/tasks/dev/pacific-reader-handoff-2240-hfvKXG/README.md).

  The independent readback observer waits for the writer and both checksum Jobs to complete. It
  checks the exact receipt from the original Pacific claim on a separate host. See the
  [destination-only readback handoff](tmp/tasks/dev/pacific-readback-handoff-2247-hsHywr/README.md).

<!-- working-on: Qualify consistent alert state across both public Prometheus replicas. -->

- [/] Qualify consistent alert state across both public Prometheus replicas. The email bridge
  now reads both named replicas and combines firing alerts by logical identity. Recovery
  requires readable rule state from both replicas. From 16:33 to 16:43 UTC, the public route
  and both named replicas agreed at all 21 sample times. The project account cannot patch the
  shared rules. See the
  [current three-route comparison](tmp/tasks/dev/continued-waits-1643-igcjLfYc/compared-live-range.json).
  An earlier public Thanos window failed consistency checks. Shared monitoring workload reads
  and deployment writes remain denied. The November 22 named-replica check found four
  `KubeJobFailed` identities seen on only one replica. Repair the shared service through its
  monitoring owner. The November 24 fixed-time check matched 133 identities across both
  replicas and the public endpoint. The November 23 check passed 16 of 21 samples. Five sample
  sets had a timeout. On November 25 both named replicas answered but disagreed on one Splat
  failure alert in two samples. Their last failure samples were 34 seconds apart. The latest
  completed window matched 20 of 21 samples. The 13:21 Pacific Central backup success appeared
  135 seconds apart in a fixed range query. The five missing evaluations on replica 0 match
  five failed kube-state-metrics scrape samples. Across six hours, 19 successful scrapes took
  more than the 60-second interval. A 119.747-second scrape preceded a 121.493-second gap near
  the 17:21 Pacific backup. Replica 0 peaked at 132.440 seconds. The 14:21 Pacific backup
  appeared 15 seconds apart. The CVAT recovery trace links a 30-second alert clear difference
  to scrape completion across two rule evaluations. A replay still shows a public instant and
  range difference. Both CVAT alerts have one SMTP acceptance each for failure and recovery.
  The 15:21 Pacific backup exposed another public freshness change. Public runtime fingerprints
  and raw metric samples match both named Prometheus servers across requests. Each sampled
  response comes from one replica, even when the request sets `dedup`. The two longest scrapes
  in the November 26 window lasted 124 and 131 seconds. The exporter samples point to time
  outside the measured HTTP handler. Ask the monitoring owner to compare per-request proxy,
  transfer and sample append timings and confirm the public route. At 13:32 UTC both main
  scrapes reported a TCP reset. Kubernetes recorded an OOM kill for the main proxy, which has a
  40 MiB limit and now reports 60 restarts. The extended history matches all eight paired
  failures with proxy OOM kills. Each failed container recorded a lifetime memory maximum
  between 41.16 and 42.86 MiB. The exact image passed two overlapping synthetic scrapes under
  40 MiB. Both replicas kept the CPU warning active during the live gap. The monitoring owner
  still needs logs from the proxy and kubelet to qualify a resource repair. Preserve routing
  and notification state. See the
  [deployment identity and eight failure windows](k8s/monitoring/incidents/2026-11-26-kube-state-metrics-proxy-oom.md),
  [production memory and failure comparison](tmp/tasks/dev/ksm-production-memory-1400-20261126-aZvi3W/README.md),
  [isolated proxy memory test](tmp/tasks/dev/pacific-live-blockers-1347-20261126-jZhzNM/README.md#main-kube-state-metrics-proxy),
  [matched OOM events and live alert check](tmp/tasks/dev/ksm-cpu-gaps-1330-20261126-shYKPb/README.md),
  [exporter timing comparison](tmp/tasks/dev/ksm-scrape-stage-1026-20261126-yJRoJC/README.md),
  the
  [scrape duration and gap comparison](tmp/tasks/dev/central-scrape-0121-20261125-DLcHf8/README.md),
  the
  [public replica routing check](tmp/tasks/dev/central-prometheus-dedup-20261125-8NseRU/README.md),
  the [CVAT recovery trace](tmp/tasks/dev/cvat-replica-recovery-20261125-w9tmG4/README.md), the
  [14:21 replica comparison](tmp/tasks/dev/central-audit-followup-20261125-a4hqOt/prometheus-trace-comparison.json),
  the
  [Central backup scrape trace](tmp/tasks/dev/central-freshness-replicas-20261125-YEvtJ7/README.md),
  [replica timing](tmp/tasks/dev/urgent-readback-20261125-CxMh6I/README.md#prometheus-replicas),
  the [fixed-time check](tmp/tasks/dev/urgent-followup-20261124-eptj7m/replica-single.json) and
  the
  [21-sample check](tmp/tasks/k8s/health-recovery-2026-11-18/followup-delivery-20261123-D3Z7vp/replicas-5OUSsQ/README.md).
  - Four proxy OOM kills between 21:24 and 21:36 UTC interrupted both replicas. All recorded
    RAM ratios for four ThingsBoard database Pods stayed below 20 percent. Both replicas reset
    their pending timers four times and last restarted them at 21:38:07 UTC. Both Pacific
    attachment alerts also reset. See the
    [first two failures](tmp/tasks/dev/memory-underuse-2131-20261126-EMhTK2/README.md) and the
    [later failures](tmp/tasks/dev/memory-gap-watch-2305-20261126-HrrjiL/README.md).
  - On November 29 at 07:19:22 UTC, another main proxy OOM kill coincided with one failed
    scrape on each replica. Both saw the replacement Pod's restart count rise from 14 to 15.
    The project account still cannot patch the shared Deployment. See the
    [paired scrape and proxy history](tmp/tasks/dev/east-audit-0731-20261129-CT6TjNEm/scheduled-0731/README.md).
  - The maintained rules reproduced a pending memory timer reset during exporter recovery. A
    local guard passed 13 cases and the existing behavior tests. It requires fresh memory for
    every expected container under the same Pod UID. A bounded observer checked both replicas
    every 15 seconds. Five live reads failed on replica 0. Retained samples show that both
    replicas kept all four timers at those timestamps. The 30-minute capture observed no new
    recording gap. Both replicas kept the same four pending timers. Two local Prometheus
    processes then reproduced the reset and verified the candidate through exporter recovery
    with a shorter timer. See the
    [live gap capture](tmp/tasks/dev/memory-triggered-2350-20261126-vj7l2T/README.md), the
    [local Prometheus recovery test](tmp/tasks/dev/memory-native-replay-2340-20261126-XdmhhM/README.md),
    [completed observation window](tmp/tasks/dev/urgent-2335-20261126-xphKK9/README.md#prometheus-observer),
    [missed read comparison](tmp/tasks/dev/central-audit-2321-20261126-NNVEWj/README.md#observer-reads),
    [full-rule replay](tmp/tasks/dev/memory-rule-replay-2256-20261126-Yy69Xc/README.md) and the
    [retained gap inputs](tmp/tasks/dev/memory-pending-2250-20261126-Q6rF5O/README.md).

<!-- working-on: Qualify retained Job logs and unpublished checkpoints before further cleanup. -->

- [/] Qualify retained Job logs and unpublished checkpoints before further cleanup. All 31
  encrypted Pod archives match their recorded hashes. Nine checkpoints have verified private
  exact versions. The private archive preserves 120 persisted logs. All 14 Pods tied to missing
  execution streams are absent. West S3 has five Pod records with one matching UID. The West
  version scan checked all 14 Pod names and 414 metadata versions. The ten candidate log
  versions contain two distinct runtime diagnostics. Continue from an archive with the original
  Pod UIDs and execution streams. A separate West reader verified three other absent Splat Job
  UIDs and their three saved execution logs. Another reader verified seven more Job UIDs and
  found execution logs for five. Historical metrics identify the other two Pod UIDs. Their
  exact West version listings contain no execution logs. Central and East S3 each completed
  exact-prefix version checks for all 16 Pod UIDs and found no matching archive metadata or
  execution streams. Ten local encrypted archives match their export hashes. Their receipts
  show no available native log in 20 requested streams. Dagster's worker-start event ties one
  missing Pod's Job to its step. An exact S3 version holds 3,133 bytes of that step's stderr.
  Three more prefetch Pod UIDs have no log match in the West, Central, or East version
  listings. Both replicas saw two containers waiting. One replica saw the third container
  running before the Job reached terminal failure. Keep that execution stream and the original
  16 open for an archive with the original UIDs. The retired Splat check found four execution
  streams and three gaps. The two known Pod UIDs had no regional log match. The Central stage
  Job's archived event identifies a Pod name. The first namespace monitoring sample available
  in the latest check comes more than three hours after the failure. Obtain a retained native
  Pod record or execution log for the original UID. The November 27 17:17 UTC audit verified 28
  private captures for 12 retired Jobs. Five have execution logs. Thanos recovered all seven
  other Pod identities and recorded two OOM kills and two errors. Exact-version searches across
  all three regions found no execution streams for those seven. Preserve the records, claims
  and data. Every retained sample for three of the seven Pods showed Pending and unscheduled.
  Their last samples fell 8 to 33 seconds before the Job deadlines. Reopen the log search for
  those three if new records show a scheduled attempt. Continue the log search for the other
  four. See the
  [historical scheduling evidence](tmp/tasks/dev/urgent-recheck-1725-6ooLdzZe/retired-deadlines.md),
  [17:17 UTC archive and historical checks](tmp/tasks/dev/urgent-recheck-1715-0Lw0wuwc/README.md),
  the
  [two newly retired Job captures and historical Pod UIDs](tmp/tasks/dev/terminal-audit-0430-20261127-bs0dMW/README.md),
  [monitoring coverage and archive checks](tmp/tasks/dev/stage-pod-uid-2125-20261126-v9RmnN/README.md),
  [retired Splat Job archives](tmp/tasks/dev/retired-splat-2003-20261126-YSEAzd/README.md),
  [three prefetch Pod checks](tmp/tasks/dev/prefetch-retirement-1643-20261126-8IbydM/README.md),
  [Dagster log and local archive checks](tmp/tasks/dev/queue-recheck-1134-20261126-4ID8yI/README.md),
  [regional version checks](tmp/tasks/dev/retained-log-regions-0926-20261126-9d4112mj/README.md),
  [seven Job captures](tmp/tasks/dev/terminal-retired-check-0826-20261126-PqN0mb/README.md),
  [three Splat captures](tmp/tasks/dev/removed-splat-capture-0718-20261125-plx7mg/README.md),
  the
  [retained version check](tmp/tasks/dev/retained-log-version-audit-20261125-tiD8cZ/README.md),
  [exact-version search](tmp/tasks/dev/urgent-diagnostics-20261124-rTNBNy/README.md#retained-execution-logs)
  and the
  [log retention check](tmp/tasks/k8s/retained-log-checkpoint-qualification-2026-11-17/recheck-20261122-fMUHFG/README.md).

<!-- working-on: Verify Splat GPU recovery before clearing its placement hold. -->

- [/] Verify Splat GPU recovery before clearing its placement hold. The November 25 smoke on
  `ry-gpu-08.sdsc.optiputer.net` reached the four-minute deadline during the 9.78 GB image
  pull. After a CPU-only warm-up, the pinned trainer passed CUDA on one RTX 3090. DCGM still
  reported Xid 79 for GPU 4. The 13:14 Pacific read shows Xid zero on eight devices, including
  the matching UUIDs for GPUs 4 and 6. Ten-minute samples peaked at 100% utilization on both
  devices. The NVLink bandwidth samples remained zero. Active Pods request all eight GPUs. On
  November 26 replica 0 recorded 52 Xid 79 samples for GPU 4 from 07:00 to 07:31 UTC.
  `GPUFailed` and `NVRMRPCFailed` were true in the same window. Replica 1 had no matching
  coverage then. Both replicas recorded another Xid 79 interval on the same GPU 4 from 18:03 to
  18:10 UTC on November 26. Both fault conditions persisted through 18:15 UTC. Current samples
  show Ready and Xid zero. Keep the hold. Require a platform review and native checks of both
  affected GPUs and their NVLink topology before release. Direct node access remains
  unavailable. See the
  [recurring GPU fault](tmp/tasks/dev/splat-gpu-recurrence-0408-20261127-eZNLu8/README.md),
  [November 26 fault window and live hold](tmp/tasks/dev/regional-audit-1737-20261126-G8OyK3/splat-gpu.md),
  [current device comparison](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-current-xid-comparison.json),
  [GPU activity](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-recent-gpu-util.json),
  [NVLink samples](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-recent-nvlink.json),
  [GPU requests](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/ry-gpu08-requested-current.json),
  [GPU smoke evidence](tmp/tasks/dev/central-native-canary-20261125-A1zaRr/README.md#splat-gpu-smoke)
  and
  [native review](tmp/tasks/k8s/health-recovery-2026-11-18/resume-2345-20261123-dQQT0n/README.md).

  The November 29 check found no later nonzero Xid samples for either target GPU. Both replicas
  reported the host Ready and all eight GPUs requested. The live registry still excludes this
  host for Splat GPU work. Keep the hold pending native checks of both GPUs and their NVLink
  topology. See the
  [72-hour fault and current capacity checks](tmp/tasks/dev/splat-gpu-recheck-0552-20261129-K8vUh803/README.md).

- [/] SKIP: Central deployment identity and escaped stored-value access remain unavailable.
  Match the actual backend, database and parser before activating the prepared CSV adapter. The
  pinned-source candidate passes all 54 upstream and regression tests plus the full race run. A
  native nine-value Flux fixture preserves string bytes, native types, metadata and nanosecond
  timestamps through the real Go client. Require exact central source-record comparisons and
  deployed readback. Preserve source text and local values. See the
  [adapter qualification](tmp/tasks/dev/central-csv-adapter-2026-11-15/README.md).

- [/] SKIP: The goals-stream cutoff needs service-side route and backend evidence. Independent
  H02A and workstation clients receive HTTP 200 and 882 bytes, then fail about 60 seconds after
  headers on both HTTP/1.1 and HTTP/2. HTTP/2 reports INTERNAL_ERROR. Changing protocol or user
  agent does not fix the reproduced failure. A shared service idle cutoff is a candidate, but
  the deployed proxy and backend remain unidentified. Inspect effective timeouts and correlate
  service logs before selecting a repair. Preserve local deadlines, retry behavior, rules and
  the qualified image. Require a sustained idle stream and actual subsequent goal delivery
  after repair. See the
  [protocol and client controls](tmp/tasks/dev/scheduler-http2-2026-11-16/README.md).

### Maintenance

## Deferred

- [ ] Test a read-only bridge from the Govee account to IHV MQTT for the H5901 timer and H5044
      gateway. Check which events the timer exposes through the
      [Govee MQTT event API](https://developer.govee.com/reference/subscribe-device-event). If
      watering events are missing, check the account stream from the
      [H5901 hardware test](https://github.com/lasswellt/govee-homeassistant/issues/135). Run a
      short watering cycle from the app. Compare valve open and close timestamps and any
      reported water volume with the app history. Publish verified fields on a dedicated IHV
      MQTT topic.

- [ ] Add soil probe depth history to the
      [PostGIS sensor catalog](map/SCHEMA.md#sensor-record). Key depth by DevEUI and probe
      channel, with a stable key for single probes. Add an assigned depth of 18 in (45.72 cm)
      to each probe's historical deployment. At deployment or redeployment, record the new
      depth and the actual UTC timestamp. Use the prior depth before that timestamp and the new
      depth from that timestamp onward. Prevent overlapping depth periods. Expose `depth_cm`
      through the public API and [export scripts](sensors/sensor-exports/README.md). Join each
      reading by its observation time. Test both sides of a redeployment and the exact
      transition time.

- [ ] Recheck the retained script ConfigMaps after rollback revisions and held workloads
      retire. Keep the CVAT and runner rollback sources, TimescaleDB handoffs, and suspended
      ODM activation. Nautilus denies direct deletion of the inactive PostGIS revision and nine
      resource lists remain unreadable. The November 26 scan found no active script mounts in
      the readable workloads. The corrected scan found the legacy node-review script ConfigMap
      in `nrp-thingsboard` with no readable references. The live CronJob uses its data-only
      replacement. Complete the Argo and PodTemplate reference check before cleanup. The
      rollback revisions and held workloads still exist. See the
      [corrected namespace and reference check](tmp/tasks/dev/active-waits-1656-20261126-DgOcXO/README.md),
      [November 26 comparison](tmp/tasks/dev/configmap-recheck-1114-20261126-5yO8jo/README.md)
      and the
      [migration checks](tmp/tasks/k8s/image-owned-remaining-20261119/active-closeout-dx3EQn/README.md).
      The November 27 recheck included binary ConfigMap keys and ephemeral containers. It found
      zero active script mounts in readable lists. Helm rollback records and held workload
      references remain. The project account cannot list namespaced or cluster-wide Argo
      templates or PodTemplates for the node-review cleanup. See the
      [current references and access checks](tmp/tasks/dev/configmap-waits-1457-QIIh9xke/README.md).
      On November 29, Helm rollback revisions, TimescaleDB handoffs, a PostGIS revision, and a
      suspended ODM schedule still held the cleanup. The legacy node-review ConfigMap still had
      zero readable references. Argo and PodTemplate access remains incomplete. See the
      [live dependency recheck](tmp/tasks/dev/retained-configmaps-20261129-dDkRSY/README.md).

- [/] SKIP: Wait for a separately approved 2026 direct ODM recovery journal. The live queue
  contains only the completed September 25 journal. Its four plan hashes match, and all four
  public rasters and both index tiles per area pass readback. Keep the December 2025 H4 work
  deferred under its [Map task](map/TODO.md). Preserve the historical approval and snapshot.
  Qualify new recovery plans for native bytes, geometry, coverage and exclusive publication.
  See the [maintained recovery owner](ingestion/README.md#publish-verified-recovery-cogs) and
  [live queue and tile checks](tmp/tasks/dev/recovery-journal-audit-1340-20261126-RVK5LF/README.md).
  The November 29 West claim check found the same journal hash and four completed products. See
  the
  [current queue check](tmp/tasks/dev/west-audit-1411-20261129-nzQsqQ/README.md#direct-odm-recovery-queue).
