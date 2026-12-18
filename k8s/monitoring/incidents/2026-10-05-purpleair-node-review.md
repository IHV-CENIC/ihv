# PurpleAir node qualification: October 5, 2026

Remove `hcc-nrp-pki-c1703.unl.edu` from only the PurpleAir exclusion profile. The maintained
collector image completed a full source read and both sink writes on this node. Exact readback
found the same 25 fields and values in ThingsBoard and primary InfluxDB at the reported source
timestamp. The live CronJob now uses that image and module, the project resource floor, and the
scoped exclusion release. API readback, mounted West payload acceptance, and a natural
scheduled West execution all passed.

## Maintained collector check

The node was Ready with no blocking NoSchedule taint. A normally scheduled Job used the
maintained digest `7665abc10268a2748db70944e1790dcce925cf6fe8c5c597eb68b7da19c5f71d` and
`python -m sensors.purpleair.sync`. It retained the existing collector Secret reference and
sink identities. It requested and limited 1 CPU and 2 GiB memory, had no Kubernetes API token,
and mounted no storage. The Job used no added tolerations, a 300-second deadline, and no retry.

Job `ihv-purpleair-node-qualification-20261005` completed at 15:25:42 UTC on the target Central
node. Its source timestamp was `1791213819000`. The collector reported one ThingsBoard write,
one InfluxDB write, and `dryRun: false`. Both stores returned one canonical record with all 25
reported fields. Their values matched exactly. This is a full collector check on the excluded
node, after the September 29 maintained-image source-only pass.

The image resolved with Always policy in 22 ms. This does not prove a fresh layer download. The
earlier ContainerCreating failure did not recur. The changed resource request and current node
state prevent a causal comparison with the September dry-run duration. This result qualifies
the current collector path and does not establish the cause of the historical failure.

## Readback fixes

The first Influx query returned HTTP 401 through the standby read route. The same token and
query returned HTTP 200 through `/public/api/v2/query`, the documented primary read route. The
live proxy configuration confirms that split. The operator token needed no rotation. Metadata
discovery still uses the root API route. Exact parity checks use the primary route.

That successful query exposed a shared CSV parser defect. `csv.DictReader` retained the first
table header across blank table boundaries. It yielded a subsequent header as data, causing
`ValueError: Invalid isoformat string: '_time'`. The
[InfluxDB CSV format](https://docs.influxdata.com/influxdb/v2/reference/syntax/annotated-csv/)
defines new headers at those boundaries. The shared reader now resets its header after an empty
row and maps each table's records with that header. It preserves quoted newlines and valid data
that resembles a header. It rejects records whose column count differs from their header.

The repeated-header regression failed before the fix. All four new cases and the existing
transport, PurpleAir, sensor-history, manifest, and registry tests passed afterward: 66 tests.
The original live parity check then passed with the corrected reader. The collector image does
not include this query module. Packaged sensor-reader publication remains a separate TODO item.

## Scoped rollout

The applied CronJob patch changes only the image, module command, resource values, and c1703
exclusion. The old live digest is
`e691864d845496f4c992bd681f54d553cff867f1715585f8e2b66c66f4aabe44`. The live CronJob keeps the
ten-minute schedule, timezone, deadline, retry policy, West preference, Secret reference, and
sink identities. Resource requests and limits both use the project floor of 1 CPU and 2 GiB
memory.

The applied ConfigMap removes only c1703 from the PurpleAir profile and deletes its unused node
record. All other profiles, targets, records, and script bytes remain intact. UID,
resource-version, and original-spec tests protected live application. The source registry has
49 nodes, while the deployed payload has 44. Their pending unrelated drift remains open. The
native review command still reports 28 due nodes and exits 1. It is not a green weekly review.

API readback matched both reviewed candidates. The mounted ConfigMap Job completed on
`pas.losa.net.internet2.edu` in West at 15:52:33 UTC. It verified the exact payload hash and
all 28 expected due names. The native command exited 1; the wrapper exited zero after
confirming that backlog. This is payload acceptance, not a clean weekly review.

The repository gate `make lint build test` passed 4,654 Python tests with 38 skips, plus the
repository build, lint, and type checks. Independent Standards and Intent reviews found no
blocker. A small possible duplication in test setup was retained as an explicit case setup.

All 106 PVC names and UIDs match the initial inventory. Of 111 controller specifications, only
the reviewed PurpleAir CronJob changed. Six unrelated TimescaleDB StatefulSet UIDs changed
during the interval, with identical specifications. No cause is attributed to this slice. The
Pacific file pause remains intact.

Job `ihv-purpleair-sync-29853600` was created by the unchanged ten-minute schedule. It
completed at 16:00:32 UTC on `fiona-dtn-1.calit2.uci.edu` in West, with container exit zero.
Its Job template matched the reviewed candidate. Pod admission retained the image, command, 1
CPU, and 2 GiB memory values; it added only the normal ephemeral-storage defaults to resources.
The original API token projection remained intact, and no PVC was mounted. Both sink writes
reported success. Exact primary InfluxDB and ThingsBoard readback matched all 25 fields at
source timestamp `1791215979000`. Sensor identity is stored as a string, as defined by the
canonical PurpleAir schema. The natural production Job remains under ordinary controller
history and TTL.

Normal guarded deletion removed both completed probe Pods and Jobs after evidence capture. Keep
the parent West placement task in progress. Preserve the Pacific file pause and verify
successful natural sorter and sync runs after file recovery. See the
[placement record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/west-compute-preference-2026-10-01.md)
and
[structured evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-05-purpleair-node-review.json).

Private inventories, logs, sink readback, patch candidates, and the immutable baseline are in
`/tmp/ihv-purpleair-task-20261005T152252Z/`. No credential appears in the evidence record.
