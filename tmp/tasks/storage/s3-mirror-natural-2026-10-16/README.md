# Next scheduled S3-to-CephFS mirror acceptance

The October 16 02:00 UTC scheduled mirror passes its acceptance checks. It completes at
02:54:45 UTC, or 7:54 p.m. PDT on October 15. All four containers exit zero without restarts.
The CronJob success time matches that completion. The Lease is absent, and current mirror
alerts are clear. The checks make no changes to cluster resources or stored data.

## Native execution and preserved storage

Job `ihv-s3-to-cephfs-nightly-29868600` has UID `915fd6dc-24d3-4116-9f6e-42abaf539cf0`. Its Pod
runs on `node-2-11.sdsc.optiputer.net`. The actual Pod retains the scoped Fullerton host
exclusion. Its owner matches the original CronJob. Both native copy phases finish, and the
release log records normal Lease deletion. Native success does not prove bytewise equality for
the entire mirror.

The actual Pod mounts `ihv-data-cephfs-west-v1`. That claim remains Bound with its original UID
and complete specification. Readback through the existing WebDAV consumer reproduces eight
retained recovery hashes. These cover both replaced report backups and six cohort proof files.
The [acceptance receipt](evidence/qualification.json) records those hashes and object
identities.

## Historical failure retention

The original October 15 failed Job now returns NotFound. Its recorded TTL is 86,400 seconds,
and its age exceeds that TTL. The removal cause was not established. These checks do not claim
that the original Job remains live. No Job or Pod was deleted during this acceptance check.

The [archived failed Job](evidence/original-failed-job-archived.json) retains its prior
identity, specification, and failure state. The existing recovery record and all checked backup
bytes remain. The SMTP failure-notification repair stays open as a separate task.

## Verification

Fresh tenant reads verify Job ownership, Pod completion, every container exit, actual
placement, claim identity, Lease absence, and CronJob success time. Scoped in-cluster
Prometheus queries return no current mirror alerts and confirm the success timestamp. The
evidence directory retains native completion logs, monitoring responses, readback hashes, and
an artifact manifest.
