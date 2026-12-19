# East alert-audit backup restore at 05:31 UTC

The scheduled East backup finished at 05:31:19 UTC on `nautilus2.sox.net`. An independent
reader verified the two private object versions and the encrypted archive hash. The local
restore used those exact versions. Both restored table fingerprints matched the receipt. The
archive held 5,944 audit events and zero uplinks.

The restore used a temporary PostgreSQL 18.6 instance with a private Unix socket. Both reads
and the restore made zero S3 writes. The temporary database and recovery identity file were
removed.

The first monitoring read still showed the prior completion. At 05:33:25 UTC, both named
Prometheus replicas and the public endpoint showed the same native 05:31:19 UTC completion time
and the new Job's Complete condition.

At 05:31:03 UTC, both replicas recorded the same live container set and Pod UID for each of the
four tracked memory warnings. Each latest set came from the same evaluation as its request
snapshot. All four timers kept their original start time. The next natural exporter gap under
the deployed rule still needs verification.

The GitLab write dry run still failed at macOS Keychain retrieval. The unchanged CASPAR
readback still failed server admission on account utilization. Its original West claim remained
Bound with the same UID and specification. No CASPAR Job was created.

- [Native Job and Pod](terminal.json), [independent readback](east-readback.json), and
  [isolated restore](east-restore.json)
- [First monitoring read](regional-monitoring-first.json) and
  [aligned read](regional-monitoring-second.json)
- [Live membership and timer check](../memory-snapshot-membership-0506-VzjnXmGU/live-membership-control.json)
- [GitLab result](gitlab-write-recheck.json) and [CASPAR admission](caspar-admission.err)
