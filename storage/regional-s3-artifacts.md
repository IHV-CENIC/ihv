# Regional S3 artifact copies

The existing `ihv-cenic/s3-credentials` Secret authenticates to the public West, Central, and
East S3 endpoints. Each pool has its own `ihv-cenic` bucket. Central and East bucket versioning
read back as `Enabled` after tenant-owned creation on September 30. The East portal still
reported temporary unavailability, but the S3 API accepted the same credential.

The [copy manifest](k8s/regional-s3-artifacts.yaml) has separate Central and East CronJobs. It
copies the Dagster `IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs/` prefix and the
content-addressed approval archives under `IHV/BACKUPS/direct-odm-state/v1/`. Each Job reads
West, checks a source object-count floor, copies without deleting destination objects, and
compares all current source and destination bytes. Bucket versioning retains overwritten
objects. It does not by itself set a retention period. A separate tenant-owned probe read
current and older versions in each bucket, then removed its exact test versions. Both CronJobs
are suspended pending first-run verification.

The [CronJob reliability rules](../k8s/monitoring/ihv-cronjob-alerts.yaml) include both copy
schedules. After they are enabled, the rules alert on a terminal failure, a run near its
deadline, or more than 30 hours without success. Suspension suppresses stale-success alerts.
Suspension does not reset that 30-hour clock. If a CronJob has no recorded success when it is
enabled, the stale alert can fire until its first successful owned Job. Check the live
`status.lastSuccessfulTime` and watch the first scheduled run. The September 30 rule update
loaded in Prometheus: its live rules API listed both regional names in the failure recording
rule, stale-success alert, and near-deadline alert.

The ConfigMap and both suspended CronJobs were applied in the namespace on September 30. The
live CronJobs read back `suspend: true`. Reapply the maintained manifest after changes:

```bash
kubectl apply -f storage/k8s/regional-s3-artifacts.yaml
```

After the first regional copy, run a Job from each CronJob and check its final status and logs.
Run only one copy to a given destination at a time:

```bash
kubectl -n ihv-cenic create job --from=cronjob/regional-s3-artifacts-central regional-s3-artifacts-central-manual
kubectl -n ihv-cenic create job --from=cronjob/regional-s3-artifacts-east regional-s3-artifacts-east-manual
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-central-manual --timeout=43200s
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-east-manual --timeout=43200s
kubectl -n ihv-cenic logs job/regional-s3-artifacts-central-manual
kubectl -n ihv-cenic logs job/regional-s3-artifacts-east-manual
```

Run the [readback Jobs](k8s/regional-s3-artifacts-readback.job.yaml) after those copies pass.
Each Job configures only its destination S3 endpoint, reads every compute-log object to a
temporary local directory, checks the log count, and checks the SHA-256 digest of each approval
archive. The copy Job compares log bytes with West at copy time. The destination-only Job
proves the copied logs remain readable; its count check does not independently prove their
content hashes. The Jobs use the same credential Secret because it works in all three pools.
Each readback Pod has 1 GiB of temporary space; check log growth before rerunning and increase
the limit if the downloaded history approaches it.

```bash
kubectl create -f storage/k8s/regional-s3-artifacts-readback.job.yaml
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-readback-central --timeout=43200s
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-readback-east --timeout=43200s
kubectl -n ihv-cenic logs job/regional-s3-artifacts-readback-central
kubectl -n ihv-cenic logs job/regional-s3-artifacts-readback-east
```

Enable each daily schedule only after its manual Job and a separate destination-only readback
pass. Check that both buckets still have versioning enabled and that no other copy Job is
active:

```bash
kubectl -n ihv-cenic patch cronjob regional-s3-artifacts-central --type merge -p '{"spec":{"suspend":false}}'
kubectl -n ihv-cenic patch cronjob regional-s3-artifacts-east --type merge -p '{"spec":{"suspend":false}}'
```

## September 30 evidence and limits

West held 17,251 compute-log objects totaling 47,234,723 bytes and two approval archives
totaling 72,089,600 bytes. The two archives passed `rclone check --download` against each
regional copy. A separate East Pod, with only the East endpoint configured, downloaded both
archives and matched each SHA-256 digest to its content-addressed filename. A separate Central
Pod passed the same check. Neither readback Pod configured the West endpoint. A tenant-owned
version probe read both versions of a test object in Central and East, then removed the test
versions. The initial combined log Job was stopped after partial Central progress. The
maintained `regional-s3-artifacts-central-manual-20260930` and
`regional-s3-artifacts-east-manual-20260930` Jobs now copy the logs separately. A West S3
outage drill has not run. Completed Job logs and status are in
`/tmp/ihv-s3-regional-artifacts-20260930/`.

The S3 Dagster report prefix held 67,057 objects totaling 188,305,559,033 bytes. It is outside
this log and approval schedule. Its independent regional copy remains open, as does the full
East CephFS Dagster receipt and readback. Do not treat these limited S3 copies as full Dagster
artifact recovery or a production failover test.
