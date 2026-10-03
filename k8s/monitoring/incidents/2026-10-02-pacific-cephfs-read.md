# Pacific CephFS read failure: October 2, 2026

The 12:21 Pacific recheck found sorter and sync Pods assigned to West. Both remained blocked
before application startup. The sorter reached its ten-hour deadline at 11:00:13 Pacific. Its
Job reports `FailureTarget` with `DeadlineExceeded`; one Pod remained terminating. The sync was
still active after seventeen hours. It had not started either init container. The sync lease
was absent. Preserve both Jobs and the original claim.

## Repeated mount failures

The latest health Job, `ihv-cephfs-free-space-health-29849460`, reached `suncave-13`. Its
events show a mount timeout, followed by an existing-operation error for `ihv-data-cephfs`. The
Job failed at 12:05:16 Pacific with `DeadlineExceeded`. The two earlier retained health Jobs
also reached their five-minute deadlines. The latest sync event reports the same
existing-operation error on `k8s-haosu-24.sdsc.optiputer.net`. These events do not identify the
underlying CSI or storage cause.

## Existing-node read check

The existing WebDAV Pod runs on `k8s-usra-01.calit2.optiputer.net` in West. Its read check
returned metadata for `/data`, but the directory listing did not finish. The local client was
closed after observation. The earlier October 1 listing had passed on this node. That earlier
result no longer proves current directory access.

The read-only Job, `ihv-cephfs-existing-node-read-20261002`, used the same claim and node. It
kept the maintained architecture selector and hostname exclusion. Normal scheduling placed it
on the requested node. Its image pulled and its Python container started. The process then
showed `State: D (disk sleep)` and wait channel `iterate_dir`. The mount table showed `/data`
as a read-only Ceph mount.

This reproduces a directory-read stall after successful mount and container startup. It rules
out missing image startup as the cause of this probe's failure. It also shows that placement on
the existing WebDAV node alone does not provide usable directory access. The process syscall
file was inaccessible, so no syscall trace was obtained. The diagnostic Job and Pod were
removed through normal deletion. No claim was detached.

## Pacific read check

The second read-only Job, `ihv-cephfs-pacific-read-20261002`, used normal scheduling in
Pacific. It kept the same image, resources, claim, architecture selector, and hostname rule.
Its script logged each read stage without buffering. Its Pod reached `yge-nrp-01.kreonet.net`
in Pacific.

The Pod remained in `ContainerCreating`. Events report a mount timeout, then an
existing-operation error for the same claim. The Job failed at 12:29:17 Pacific with
`DeadlineExceeded`, after its three-minute bound. No container start was observed. This check
did not find a usable Pacific read path. The Job was removed after its terminal state and
events were saved. Both diagnostic Jobs and Pods are absent from the API.

## Recovery scope

The confirmed failure includes both new-Pod mount errors and a mounted directory-read stall.
The underlying Ceph service, network, or client cause remains unproven. No application-code
change can be verified against this failure with the current storage path.

Keep the normal Jobs, existing consumers, and original claim. Do not force a detach. Do not
change production placement based only on a successful mount. Verify complete directory reads
and a fresh health Job before rerunning the normal sorter and sync.

Use isolated tenant-owned reads to qualify any other storage path. Preserve the source claim.

Only evidence and task records changed. Semantic code review is skipped because no runtime
contract or production configuration changed. A repository unit test does not exercise this
live kernel or CSI path. The read-only Job lifecycle and kernel wait state supply the
diagnostic evidence.

Evidence: `/tmp/ihv-west-placement-20261002/` contains the immutable pre-edit baseline, current
inventories, claim identity, events, both probe definitions, Pod states, and read results. The
updated [TODO](../../../TODO.md) retains the placement and filesystem recovery requirements.

## October 3 UTC recheck

A fresh read-only Job on `55m-ps.sox.net` in East failed its mount and reached its three-minute
deadline at 04:04:58 UTC. Events show the same timeout and existing-operation error. West
placement alone cannot explain this failure.

A fresh ten-GiB Pacific backup claim also failed provisioning with a timeout and an
existing-operation error. Its backup Job never scheduled or started. The unused candidate claim
and diagnostic Jobs were removed through normal UID-guarded deletion after evidence was saved.
The original Pacific claims and their production consumers remain intact.

A new East ODM backup claim passed capture and an independent archive restore. Its catalog
check found 14 approval differences and still blocks activation. See the
[backup recovery record](2026-10-02-odm-backup-recovery.md). This restores an independent
storage copy. It does not repair the original Pacific claim, nightly mirror, or sorter.
