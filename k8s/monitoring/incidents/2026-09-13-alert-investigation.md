# September 13 alert investigation

All times are UTC. Evidence is in `tmp/alerts-20260913-day/`.

## PurpleAir and Dagster startup failures

Both affected Pods were placed on `hcc-chase-shor-c4705.unl.edu` near 16:40. PurpleAir Job
`ihv-purpleair-sync-29821960` reached its five-minute deadline at 16:45:06 and became
terminally failed at 16:45:37. Historical metrics show `ContainerCreating` throughout its
lifetime, with no container ID. The collector never started. The Pod and its events are no
longer retained.

Dagster Pod `dagster-run-56a45d39-05c6-43df-9ce7-4ff2e16d2146-kbhnx` first waited in
`ContainerCreating`, then repeatedly entered `ImagePullBackOff` and `ErrImagePull`. The health
checks at 17:00, 17:20, and 17:30 correctly reported this Pod. A container ID appeared in the
17:50 metric sample. The run used the same image digest before and after startup, so a changed
image was not needed for recovery. Dagster now records `map_direct_odm_batch_job` as `SUCCESS`.

These observations establish delayed container startup on a shared node. They do not establish
the underlying registry, network, or container runtime fault. The expired events prevent
recovery of the exact image pull error.

The node was already excluded from monitoring and several other workloads. The maintained
registry now also excludes it from PurpleAir and Dagster run placement. Review is due
September 20. This is a scoped mitigation; node repair remains open. Existing workloads, image
versions, and alert thresholds are preserved.

## Archive recovery at 13:34

The dead-man had no successful run between 13:24:38 and 13:31:02, a gap of 6 minutes 24
seconds. Job history metrics contain no Jobs for 13:25 through 13:28. The 13:29 Job was created
at 13:29:44. Mac heartbeats remained healthy throughout this interval, arrived roughly every
minute, and had delivery delays below one second. This was another cluster scheduling or
startup gap, not a nightly upload failure. Its controller-level cause remains unresolved.

## PostgreSQL memory recovery

Replica `thingsboard-native-postgres-3` retained the same Pod UID and node from 19:30 through
21:10. Memory use rose from about 2.18 GiB to 2.48 GiB during that interval. The recovery is
consistent with increased memory use, without a Pod replacement. No memory allocation change is
needed from this notification.

## Verification

The current alert query contains none of the reported archive, PurpleAir, Dagster health, or
replica-3 alerts. Other memory-underuse alerts remain for `influxdb-standby-0` and
`map-postgis-0`.

The live PurpleAir template and Dagster instance configuration now contain the new exclusion.
Both Dagster services were restarted and became ready. Their mounted configuration was checked
inside each replacement container. The node review ConfigMap was also updated. Patches tested
resource UID and previous values, and changed only the incident placement settings.

Scheduled PurpleAir Job `ihv-purpleair-sync-29822390` inherited the exclusion, ran on
`usra-sti-02.uah.edu`, and completed at 23:50:31 after 25 seconds. It reported one write to
ThingsBoard and one to InfluxDB. This verifies the deployed mitigation and collector recovery;
it does not prove repair of the excluded node.

The intermediate Dagster recovery notifications do not prove that the run was already running.
Its container ID appeared later. The checker can ignore recognized transient image pull
messages, so different retry states can change its verdict. The deleted Pod and events prevent
an exact reconstruction of those transitions. No alert threshold or classification change was
made in this investigation.

All 15 focused registry, PurpleAir deployment, and Dagster health manifest tests passed. The
PurpleAir manifest contract was updated to include the new exclusion.

The full repository gate passed: formatting, lint, types, builds, 3,667 main tests, and 126
Dagster tests. Command:
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all`. The log
is `tmp/alerts-20260913-day/make-all.log`. The final alert query still contains none of the
alerts in this batch. Documentation checks also passed.
