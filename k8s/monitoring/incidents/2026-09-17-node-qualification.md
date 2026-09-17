# September 17 node qualification checks

The retained exclusions remain in place. These checks add evidence for the four earliest review
dates and retry the two incomplete image pulls. The task remains open. Repeat workload checks
on separate days before removing an exclusion.

## Scope

The initial nine disposable Jobs used normal hostname scheduling and a five-minute deadline.
Each requested 1 CPU and 2 GiB RAM with matching limits. No scheduler taints or production
workloads changed. These Pods disabled API tokens. The two corrected CVAT probes used the
existing Redis secret reference to read queue counts. They did not call the scaling API.

The Dagster probes used the maintained image and mounted the West RWX claim read-only. The Map
probe used the maintained PostGIS image with a disposable database in `emptyDir`. It did not
mount a production database claim or connect to a production database.

## Results

- `nrp-c17.nysernet.org` and `pas.hart2.net.internet2.edu` reached `DeadlineExceeded` after
  five minutes. Both remained in `ContainerCreating`. Events ended at image pull. Nysernet also
  reported successful volume attachment. These results do not identify the pull-delay cause or
  establish a successful mount inside a running container.
- `hcc-chase-shor-c4705.unl.edu` reached `DeadlineExceeded` without a node assignment.
  Scheduler events reported unavailable placements. No taint was bypassed. This result does not
  reproduce the earlier application failure.

- `k8s-haosu-07.sdsc.optiputer.net` and `k8s-haosu-15.sdsc.optiputer.net` loaded the maintained
  autoscaler module. Both read authenticated Redis queue counts and exited zero. Each reported
  zero queued and active imports. These checks do not verify API access or sustained recovery.
- `gp-engine.usd.edu` started PostgreSQL, created the PostGIS extension, and passed an isolated
  SQL write and read. Both attempts emitted a missing-locale warning. The second attempt used
  `--locale=C` and still warned. Treat this as incomplete qualification pending warning review
  and disposable persistent-storage checks. Production PVC recovery remains untested.

The initial CVAT probes failed because the probe incorrectly imported the `redis` package. The
maintained autoscaler uses the standard library. Corrected probes loaded the actual module and
passed. This harness error does not establish a workload or node failure.

The Map exclusion first appears in manifest history in commit `8b339e42`. The available records
do not establish its original failure cause. The earlier Haosu and Nebraska incidents remain
described in the [September 12](2026-09-12-alert-investigation.md) and
[September 13](2026-09-13-alert-investigation.md) notes.

## Remaining checks

The four early reviews are now complete with retention decisions. Recheck them by September 24,
with the other 40 retained exclusions. Complete separate-day checks before removal. Their
earlier [review](2026-09-17-node-exclusion-review.md) remains the baseline. Today is the same
UTC day, so these checks do not satisfy separate-day validation.

Evidence is in `/tmp/ihv-node-qualification-20260917T043434Z/`. It includes the original local
changes, submitted Jobs, Pod states, events, and logs. The record preserves failed probes.

## Validation

The registry consistency check and `direnv exec . make lint` passed. The new note passed scoped
Markdown and prose checks. No runtime source or exclusion policy changed, so semantic code
review and runtime regression tests were not required. Existing local TODO and changelog edits
were preserved.

## Cleanup

Normal deletion removed all nine Jobs and both probe ConfigMaps. At 04:43 UTC, one Nysernet Pod
still had a deletion timestamp: `ihv-node-qualification-0434-0-rx5j9`. It never started a
container. No other probe Pods remained. Confirm normal termination before closing cleanup. Do
not treat API deletion alone as proof that node-side volume cleanup finished.

## Follow-up checks

The continuation adds read-only CVAT API checks on both Haosu nodes. Each used the maintained
service account, read the Redis queue, and fetched the worker scale state. Both exited zero
with zero queued imports, zero active imports, and zero replicas. Neither called the PATCH
path. This verifies the bounded dependency path, but does not establish separate-day recovery.

Small Python Pods started on Hartford and Nysernet without PVCs. Both reached the GitLab and
Docker registry endpoints over HTTPS and reached West S3. Anonymous registry requests returned
401, as expected. These results establish Pod-level connectivity, not kubelet connectivity.

Hartford fetched all eight monitoring-image layers and verified their SHA-256 digests. The
compressed layers total 18,506,584 bytes. Nysernet read 1,048,576 bytes from the largest
Dagster layer in 1.109 seconds. It did not verify that layer's full digest. The Dagster
manifest lists 580,703,994 compressed bytes. These checks do not verify unpacking or explain
the original stalled pulls.

The first layer probes forwarded registry authorization to the redirected storage endpoint and
returned HTTP 400. Corrected probes dropped authorization on cross-host redirects and passed.
These probe outcomes do not establish the cause of the container-runtime failure.

## Locale investigation

The pinned PostGIS image contains PostgreSQL 18.6 on Alpine 3.24.1, with ICU support. It lacks
the `locale` executable. PostgreSQL imports system collations by invoking `locale -a` and warns
when that enumeration finds none. It imports ICU collations separately. See the
[PostgreSQL implementation](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/commands/collationcmds.c#L791-L955).

The disposable UTF-8 database used C for both locale settings. It contained two libc collations
and 908 ICU collations. Explicit C and `en-US-x-icu` ordering checks passed. PostGIS extension
creation and a spatial write also passed. The missing enumeration command explains why changing
`initdb --locale=C` did not remove the warning.

For these isolated qualification checks, accept only the known missing-command and
system-locale-enumeration warnings from this pinned image. Require explicit C and ICU checks
when using this exemption. It does not exempt other warnings, add libc locales, or establish
support for arbitrary locale requirements. Production images and database settings remain
unchanged. The warning investigation is complete.

The package inspection also reported absent local APK index caches. It did not install or
change packages. This diagnostic output is not a database-startup failure.

Continuation evidence is in `/tmp/ihv-node-qualification-20260917T043434Z/continuation/`.

## Persistent storage result

A disposable 2 GiB `rook-ceph-block` claim bound and mounted on `gp-engine.usd.edu`. The
database wrote `persistent-0448` and `POINT(-122 38)`, checkpointed, and stopped. After its Pod
was deleted, a fresh Pod reopened the same database. It verified exactly one matching row and
loaded PostGIS 3.6. Both completed checks exited zero. This establishes bounded PVC write and
reopen behavior on this node. It does not establish production database recovery or sustained
storage health.

The first storage draft was withdrawn to correct shell quoting. The first reopen recovered the
row but failed its dollar-quoted SQL assertion. The corrected assertion avoided dollar quoting
and passed. These harness corrections remain in the evidence directory.

All continuation Jobs and Pods were removed, followed by the disposable PVC. The older Nysernet
Pod also disappeared through normal deletion before final validation. No probe Pods remain. No
forced deletion or node privilege changes were used. API cleanup does not independently prove
node-side volume cleanup.

## Retention decisions and isolated startup checks

The September 17 review retains `k8s-haosu-07.sdsc.optiputer.net`,
`k8s-haosu-15.sdsc.optiputer.net`, `hcc-chase-shor-c4705.unl.edu`, and `gp-engine.usd.edu`.
Their next review date is September 24. The registry links these decisions to the checks above.
Dates changed after individual review. No node was removed or moved between exclusion profiles.
Nebraska remains unqualified because normal scheduling blocked its probe. The successful nodes
still need checks on separate days.

Four additional Jobs isolate image startup from storage and ConfigMap setup. They use no
volumes or API tokens, request 1 CPU and 2 GiB RAM, and have ten-minute deadlines. Nysernet
passed Dagster startup using its existing image cache. Haosu-07 passed both the monitoring and
Dagster images. Their reported pull times were 22 milliseconds, 2.348 seconds, and 27.43
seconds respectively. Cache state and elapsed time prevent attributing Nysernet's recovery to
removal of the PVC.

A later Nysernet Job repeated the Dagster import, nine DNS lookups, sensor API connection, and
read-only West claim checks. It passed. This is bounded recovery evidence, not proof of the
earlier image-pull or deletion cause.

Hartford's node-wide counters show recurring container-removal errors and one image-pull error
increase in the sampled hour. Those counters do not identify the affected container or image.
Hartford reports containerd 1.7.28. Nysernet and Haosu-07 report 2.2.1. The runtime difference
is not proof of cause. No runtime upgrade or node change was made.

Evidence for these checks is in `/tmp/ihv-node-qualification-20260917T0502/`.

All five isolated-startup and storage-check Jobs and their Pods were removed normally. The
existing West claim was mounted read-only and was not changed or deleted. Profile memberships
and generated workload exclusions remain unchanged. The 12 focused registry tests passed. The
September 21 dated review check reports no due records. Scheduled-path verification still
requires the September 21 controller run.

## Reviewed registry deployment

Standards and Intent reviews cleared the six retained-node record changes. Captured metrics
confirm `CPUFailed=true` for Haosu-15 and issue `1733`, unschedulable, and unreachable taints
for Nebraska. These samples support retention. They do not establish the earlier failure
causes.

A resource-version-guarded ConfigMap patch deployed the maintained registry. Exact readback
matched the registry and checker. All exclusion memberships and render targets remain
unchanged. The 12 focused registry tests passed. The September 21 dated check reports no due
records. Separate-day qualification and the actual September 21 scheduled run remain open.

The frozen deployment diff, metric samples, reviews, and live evidence are retained in
`/tmp/ihv-node-qualification-deploy-20260917/`.

Job `ihv-node-review-qualification-20260917` completed at 05:38:17 UTC. Its container exited
zero on `nautilus-it-cpu15.fullerton.edu` and reported no due reviews. This manual run verifies
the deployed payload, but does not verify the scheduled controller path.
