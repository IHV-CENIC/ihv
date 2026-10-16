# Nightly S3-to-CephFS recovery, October 15, 2026

The corrected continuation succeeds at 19:15:56 UTC. All containers exit zero. The Lease is
absent, the CronJob success time advances, and current mirror alerts are clear. The user
requested this repair after the stack health check found the failed nightly run.

## Original failure

The October 15 Job failed at 02:28:52 UTC with `BackoffLimitExceeded`. Its first Pod was
absent, but its unexpired Lease blocked the second Pod with exit 14. The sync container never
started. The captured native lock code reproduces that failure.

Monitoring places the original holder on `nautilus-ext-gpu01.fullerton.edu`. GPU faults and
readiness loss occur near its disappearance. A fresh node read shows remediation quarantine.
These observations support an infrastructure interruption. They do not establish the exact
process termination cause. The original failed Job remains intact.

## Guarded recovery and placement

Fresh guards confirmed a terminal original Job, an absent holder, and no active mirror writer.
They also checked the original Bound claim and unchanged CronJob template. The atomic Lease
patch tested its UID, resource version, and holder before clearing only the holder. Native
acquisition then succeeded on the original claim.

The live mirror template now excludes the unqualified Fullerton host through the
`s3-cephfs-mirror` profile. The profile retains Hartford. The free-space Job keeps its existing
profile. The guarded patch changed only one hostname exclusion. It preserved the live image,
resources, claim, region preference, scripts, and schedule. The review remains due October 19.
Normal client and native mirror controls must qualify this host before removing the exclusion.

## Completed intake and corrected checks

The first recovery attempt completed its full `IHV_UPLOAD/` sync at 18:08:53 UTC. Its
subsequent check found 648,172 matches and eight missing files. All eight were Dagster logs
uploaded after the attempt began. The added whole-prefix check treated these late arrivals as
incomplete work. That verification design was incorrect for a live prefix. No sorted copy had
started.

The first attempt released its Lease normally after the check failed. The automatic retry then
started another full intake scan. A guarded TERM stopped only that redundant sync process. Its
exit trap and release sidecar completed normally. The Job is terminal with both failed attempts
retained. No Job, Pod, source object, or claim was deleted.

The new continuation reuses the completed intake checkpoint. Before each phase, it captures a
finite filtered source key list. It checks that cohort's presence and sizes against the claim.
It repairs only missing or differing selected members, once, with separate backup paths. It
then checks the same cohort and requires its complete match set to equal the selected key list.
Source omissions and I/O errors fail. Later arrivals belong to the next cycle. These checks do
not freeze object versions or prove bytewise equality.

The sorted phase retains the native full additive copy of `IHV/SORTED/` and metadata
exclusions. Selected repairs use only their already-filtered file lists. Rclone does not permit
additional filters with `--files-from-raw`.

The continuation retains native images, resources, acquisition, release, deadline, and owner
reference. A temporary hostname selector uses the healthy host that mounted this claim during
the first recovery. Fresh guards require that host to be Ready, schedulable, and free of hard
taints. Native locking remains authoritative.

## Preserved data and evidence

The first attempt retains replaced files under
`/data/_recovery/s3-mirror-20261015t1720/<pod>/{sync,copy}`. Two replaced report files pass
full readback and SHA-256 capture through the existing claim consumer. No pre-recovery hashes
exist, so this does not establish before-and-after hash parity. Final readback reproduces both
retained hashes. The continuation repairs missing files only and creates no replacement
backups.

The continuation writes key lists, check reports, hashes, and completion time under
`/data/_recovery/s3-mirror-20261015t1830/<pod>/proofs`. Its backups use separate phase
directories under that Pod's `backups` directory. The original source objects and failed Jobs
remain.

The [launch receipt](evidence/continuation-launch.json) records the actual Job UID. The
[continuation audit](evidence/continuation-audit.json) retains exact reviewed payloads,
reviews, controls, late-arrival evidence, and launch response with hashes. Executable incident
tools remain outside repository `tmp/`, at `/tmp/ihv-mirror-recovery-20261015T1720Z/`.

## Validation and next scheduled run

All 18 focused placement tests pass. The full gate passes 5,316 main tests and 148 Dagster
tests, with eight expected skips. The generated shell passes syntax and ShellCheck checks. Four
actual rclone 1.75.0 controls pass: late arrivals stay outside the cohort, selected missing
files recover, changed files retain backups, and vanished selected sources cannot pass. The
guarded API-server dry-run and both independent reviews pass.

Require native Job success, both complete cohort receipts, preserved backups, normal Lease
release, fresh CronJob success time, and current alert recovery before closing this repair. The
next natural schedule remains October 16 at 02:00 UTC. The existing runtime also skipped SMTP
failure notification because Python was absent. That separate repair is recorded in the root
TODO. S3 diagnostic upload and Prometheus alerts remain separate evidence.

## October 16 scheduled-run acceptance

The next scheduled mirror completes at 02:54:45 UTC. Native execution, placement, the original
claim, Lease release, and monitoring pass their acceptance checks. Both retained backups and
six cohort proof files keep their hashes. See the
[acceptance record](../s3-mirror-natural-2026-10-16/README.md).

The original October 15 failed Job now returns NotFound. Its prior state remains archived, and
the checked backup bytes remain. The removal cause is unproved. No Job or Pod was deleted by
the acceptance check. The SMTP failure-notification task remains open.
