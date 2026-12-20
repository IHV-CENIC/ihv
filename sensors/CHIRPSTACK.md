# ChirpStack

**[Open ChirpStack](http://137.164.38.253:8080/)** · [ThingsBoard](https://tb.nrp-nautilus.io/)
· [InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/). Sign in with the account for
each service.

IHV uses ChirpStack as the LoRaWAN network and application layer between field devices and a
durable local PostgreSQL/MQTT archive. The archive-owned replay worker now delivers each
application uplink to ThingsBoard, InfluxDB v2, and the Postgres-backed HTTPS sensor sink. The
server-owned global MQTT transport also retains the application and pre-deduplication gateway
streams locally. The repository does not store credentials. Local operator commands read
`CHIRPSTACK_API_URL`, `CHIRPSTACK_API_KEY`, and `CHIRPSTACK_TENANT_ID` from `.env`, with
process environment values taking precedence.

See [the sensor architecture](ARCHITECTURE.md) for system boundaries and telemetry data flow.

Use the [firmware procedure](FIRMWARE.md) for version checks, LA66 preparation, OTA updates,
and device verification.

The Python client is installed through unbounded `chirpstack-api` in `requirements.txt`. The
repository does not impose extra lower bounds on its generated-stub runtime dependencies.

## Server Deployment

The live server runs ChirpStack Docker Compose on the Mac Studio under account `ihv`. The
[running image record](chirpstack/server-patches/README.md#running-image) gives the active tag
and image ID. The image includes the signed-margin parser repair, persistent MQTT 5 sessions,
and ordered processing of queued gateway uplinks. Both enabled US915 regions use QoS 1, fixed
client IDs and the persistent `ihv-local-gateway` shared group. The server excludes receptions
explicitly marked BAD_CRC from application processing. The independent gateway archive can
retain those receptions for diagnosis.

See [build and rollback](chirpstack/server-patches/README.md) and the
[activation evidence](../tmp/tasks/sensors/chirpstack-fresh-build-20261209/README.md). The
rollout preserved the other ten Compose containers, including one stopped container. The
Compose checkout, bind mounts and Docker runtime remain under `ihv`. The full archive deployer
also refreshes the complete shared failure-alert package used by the bundled watchdog. This
keeps `watchdog.py` and its transition API in one deployment closure. Deploying new archive
code cannot leave an older alert sender behind for the minute LaunchAgent.

Docker Desktop has `AutoStart=true`, the Compose services retain `unless-stopped`, and macOS
automatic login is configured for `ihv`. FileVault is off, as macOS requires for automatic
login. This deliberately weakens physical-login security. Configuration readback passed. A
reboot test remains pending. `ihv` owns the migrated rollback bundle at
`/Users/ihv/chirpstack-backups/20260804T025600Z`, with mode `0700` on its directories and
`0600` on its files.

The previous 4.13.0 image remains locally tagged for rollback. See
[chirpstack-upgrade.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/chirpstack-upgrade.json)
for credential-free verification details.

The Postgres copy uses the authenticated JSON HTTP boundary because the existing `map-postgis`
Service is intentionally ClusterIP-only. Exposing PostgreSQL to the Mac Studio would create a
broader credential and network boundary. The archive replay worker calls the narrow public
endpoint at `https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration`. Its Bearer token
exists only in the `map-sensor-ingestion-runtime` Kubernetes Secret and the owner-only local
archive environment.

Use the following synchronization command for provisioning or rollback of the former direct
integration path. Do not apply it while archive replay owns delivery. After the service
preflight returns HTTP 204, it synchronizes and rereads all applications:

```bash
export SENSOR_INGESTION_TOKEN='<same value as the Kubernetes Secret>'
./.venv/bin/python -m sensors.chirpstack.integrations.sync_postgres_http_integration
./.venv/bin/python -m sensors.chirpstack.integrations.sync_postgres_http_integration --apply
unset SENSOR_INGESTION_TOKEN
```

The apply path creates or updates only the HTTP integration, preserves any InfluxDB and
ThingsBoard integrations, verifies all applications by rereading them, and rolls back partial
mutation failures. Reports never contain the token.

## Sage H02A Forwarder (Deployed)

H02A can consume the existing ChirpStack application stream directly. No ChirpStack
integration, codec, or Mosquitto bridge change is required. Read-only checks from H02A on
2026-09-01 verified that `ihv-mac-studio.localdomain` resolves to `192.168.1.200`, the address
is reachable over the site LAN, port 1883 accepts connections, and a bounded MQTT subscriber
received a current decoded uplink on `application/+/device/+/event/up`. This is narrower than
adding a second server-side output path and leaves all existing archive and sink owners intact.

The canonical app is maintained in the standalone
[`ihv-cenic1/sage-lorawan`](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan) repository,
with the public [`ordingj/sage-lorawan`](https://github.com/ordingj/sage-lorawan) mirror used
by Sage ECR. The earlier in-tree staging application has been retired. This repository keeps
[Sage integration guidance](../sage/README.md). The standalone app adapts the existing
IHV-CENIC decoded-object shape to Sage measurements. It preserves the source nanosecond
timestamp and LoRa device identity. It subscribes with a fixed persistent QoS-1 session. It
acknowledges each MQTT delivery only after PyWaggle accepts every scalar.

The stock Sage LoRaWAN Listener expects `object.measurements[]`, while the IHV-CENIC codecs
intentionally emit named fields directly under `object`. The adapter keeps that difference at
the Sage boundary instead of changing every live codec and downstream sink.

The retained 0.2.5 qualification records production job `5792` as the sole forwarder on Sage
ECR version `0.2.5`, with MQTT client ID `ihv-sage-h02a`. It suspends previous job `5789`.
Jenkins build `8` published the AMD64/ARM64 manifest list at digest
`sha256:587d318403966ad82010378fbda6cae81c37094982a37e0bd2e51c0d05c6f498`. Canary `5791` ran
for 10 minutes 50 seconds with 53 decoded uplinks and zero invalid sentinel measurements,
runtime failures, or restarts before suspension. The initial production Data API proof returned
110 `0.2.5` records from 17 uplinks across 13 devices with complete identity metadata, four
explicit false availability records, and no filtered sentinel values.

H02A Secret `django-token` contains the separately supplied node-auth credential, and the
dedicated read-only tenant-scoped ChirpStack API key is mounted from
`ihv-cenic-chirpstack-api`. The long-running `0.2.5` Tracker deployment reconciled all 27
enabled devices at startup, subscribed to QoS-1 live refreshes, and remained at zero restarts
on the published image digest. A fresh cross-system audit matched the 27 exact ChirpStack
DevEUIs to 27 H02A Sage connections with exact current timestamps and no sensitive key,
session, or device address fields. Tracker remains inventory-only: it did not install a second
ChirpStack or change gateway packet forwarding.

On November 12, the published `0.2.6` ARM64 image passes a native dry-run canary on H02A. It
runs for 664.5 uninterrupted seconds, processes 62 uplinks and renders 478 measurements. There
are zero warnings, errors, invalid sentinels or restarts. The owned Pod and MQTT session are
cleaned up. Cloud admission, destination delivery and Tracker mode remain separate gates.

Production and Tracker remain on `0.2.5`. Node InfluxDB health and role-specific credentials
recover after guarded repairs. Job `5792` runs again in namespace `ses`, but the public node
query returns no recent records. The local loader separately fails on expired batches. No
candidate job is submitted. Preserve the queues and require fresh delivery proof before
activation. Tracker retains the same UID, container and 314 pre-existing restarts. See the
[current Sage qualification](../sage/README.md).

The November 13 readback confirms fresh `0.2.5` destination records with complete source
identity. The previously empty cloud interval now contains data. Its earlier availability cause
remains unknown. Use the [bounded Sage delivery check](../sage/README.md) for future readbacks.
Local loader retention recovery remains separate. The fresh 0.2.6 canary logs two empty
decoded-uplink rejections and fails its zero-error gate. Its Pod and MQTT session are cleaned
up. Keep production and Tracker on 0.2.5 pending source evidence and a passing canary.

Exact archive replay identifies both rejected Sage events as SDI-12 device 4 FPort 6 packets
whose decoded objects are deliberately empty. The standalone forwarder's candidate 0.2.7
applies its existing unsupported-port policy before empty-object validation. Both valid FPort 2
controls retain exact output hashes. No codec or source data changes. Publication, live canary
and cutover remain required. See the
[repair record](../tmp/tasks/dev/sage-empty-uplinks-2026-11-13/README.md).

Jenkins build 10 publishes Sage candidate 0.2.7 from reviewed source `ecbb0d2`. Hosted pipeline
92826 and both published image checks pass. The earlier image digests remain unchanged.
Production and Tracker stay on 0.2.5 pending a passing live canary and verified cutover. See
the [publication record](../tmp/tasks/dev/sage-publication-2026-11-13/README.md).

We accept the clean 3,019-second live 0.2.7 run despite its one-event coverage. The original
two-event result remains unmet. Job 5792 is suspended, and native checks prove goal withdrawal
and old-writer absence before new job 5871 starts. The published 0.2.7 image is the sole API
and runtime writer. Fresh destination readback verifies 112 records from 12 events across nine
devices, with complete identity, expected units and no invalid sentinels. Tracker retains its
original 0.2.5 container at that forwarder cutover. Preserve the stable MQTT session and
suspended rollback. The local loader remains paused at that cutover. See the
[activation record](../tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

Tracker also runs 0.2.7 after separate native qualification on November 13. The old Tracker
stops before the canary, and the canary stops before production starts. Both reconcile all 27
devices at startup and acknowledge real live updates. The final production check records 45
updates across 21 devices, with zero warnings, errors or restarts. Three inventory audits
preserve every connection ID and hardware link, with exactly 27 active connections.
Credentials, settings and the stable MQTT session remain unchanged. Both owned helpers are
removed. The forwarder keeps its Pod and container, and 86 fresh cloud records pass the
maintained destination check. See the
[Tracker rollout record](../tmp/tasks/dev/sage-tracker-027-2026-11-13/README.md).

The captured local loader backlog recovery passes. All 431,205 originals remain archived.
Cumulative database verification covers 110,641 source records, including the final 8,955.
Another 320,564 older records remain outside the live window. These counts are not a current
database point count. All 104 fresh observations from 13 source events match complete local
tags, values and nanosecond timestamps. The queue is empty and helpers are removed. Preserve
all raw history, live retention, the claim and production applications. See the
[local recovery guide](../sage/H02A_INFLUX_RECOVERY.md) and
[recovery result](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

## Dragino Decoder and Sink Safety (Live)

The live `SDI-12-LS`, `SDI-12-LS-Apogee`, `SE01-LS`, and `SE0X-LS` device profiles are hardened
at the decoder boundary so all downstream consumers receive the same safe object. SDI-12 admits
the deployed periodic-data, status, and debug FPorts 2, 5, and 100. Other ports return an empty
object: observed FPort 6 packets contain a timestamp/length wrapper around ordinary data and
were previously decoded as false battery and sensor values. FPort 3 history remains
deliberately withheld until the sink contract can retain its embedded observation timestamps
and the guarded history-recovery task authorizes those requests. The decoder also removes the
known false `BatV == 7.2` value. The soil profiles remove the disconnected external-probe
sentinel `temp_DS18B20 == 327.6` and emit `externalTemperatureSensorAvailable` instead.

Apply or audit the complete four-profile transaction from the repository root:

```bash
.venv/bin/python -m sensors.chirpstack.sync_dragino_codec_safety
.venv/bin/python -m sensors.chirpstack.sync_dragino_codec_safety \
  --apply \
  --snapshot tmp/tasks/sensors/chirpstack/evidence/dragino-codec-safety-before.json \
  --report tmp/tasks/sensors/chirpstack/evidence/dragino-codec-safety-rollout.json
```

The synchronizer validates fixed live-derived samples before mutation. It requires the exact 14
device assignments and empty downlink queues. It snapshots complete protobuf profiles and
rereads every profile script. If any step fails, it restores every profile that it tried to
update, in reverse order. The restore includes a profile whose update call failed, because
ChirpStack can apply an update and still fail the call. A failed restore does not stop the
others, and the error names each profile that it did not restore. The Milesight profile
synchronizer uses the same transaction from `sensors/chirpstack/guarded_profile_sync.py`. The
2026-09-03 rollout updated all four profiles. Its subsequent 86-event boundary contained no
FPort 6 event, `BatV == 7.2`, or `temp_DS18B20 == 327.6` value and did contain 23 explicit
unavailable-probe flags.

`sensors.chirpstack.sensor_telemetry_safety` applies the broader documented sentinel policy at
the archive replay boundary before ThingsBoard, InfluxDB, and Postgres HTTP rendering. It also
covers disconnected Dragino soil probes, TEROS-22 errors, and Milesight EM500 CO2 and pressure
errors.

The raw PostgreSQL archive remains byte-for-byte and object-for-object exact. Only
external-sink delivery receives sanitization. The code-only rollout recreated only the archive
and replay containers. Both became healthy, QoS counters did not regress, receipt and delivery
counters advanced, and every replay batch reported zero failures.

## Durable Local Archive (Live)

The [sensor architecture](ARCHITECTURE.md#durable-archive-and-replay) owns archive topology,
commit and replay guarantees, sink independence, and failure limits. This section retains
installation, backup evidence, and watchdog procedures.

An isolated September 28 PostgreSQL restore matched all archived application and gateway
payloads at its dump snapshot. See the
[restore record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/chirpstack-archive-restore-2026-09-28.md).
A separate encrypted dump on the Studio external volume also passed off-host restore and full
S3 byte readback. The daily backup wrapper and key-custody limits are in the
[backup runbook](../storage/recovery/protection/chirpstack-archive-backup.md).

Deploy from the repository root with:

```bash
sensors/chirpstack/deploy_local_archive.sh
```

The installer creates an owner-only `.env.local-archive` through `common.io.private_files`, a
timestamped rollback bundle, the separate database and least-privilege core-database grants,
and the Compose overlay. It stops the old publishers before subscribing the archive, then
requires a new QoS-1 application event and gateway frame within 60 seconds. The installer
copies a successful credential-free result to
`tmp/tasks/sensors/chirpstack/evidence/local-archive-rollout.json`. The 2026-08-21 result is
kept in
[local-archive-rollout.json](../tests/fixtures/operational_evidence/sensors/chirpstack/evidence/local-archive-rollout.json).

Detailed implementation ownership is recorded in
[the sensor guide](README.md#archive-implementation-contracts).

### Mac Studio Archive Watchdog

The watchdog code is in `storage/scripts/mac_watchdog/`. Its runner, LaunchAgent file, and
deployer are in `storage/macos/`, because the watchdog also checks the Mac Studio storage jobs.
[The storage guide](../storage/README.md) describes those checks. The LaunchAgent label, the
installed runner, and the environment file keep their `chirpstack` names.

Replay initializes the archive schema once at startup. Health probes only read existing tables.
Schema initialization retries deadlocks in fresh transactions, with a three-attempt limit.

`com.ihv.chirpstack-archive-watchdog` runs once a minute as the `ihv` user's LaunchAgent. It
checks the primary and private Mosquitto containers, archive consumer, replay worker, and
retained `$SYS/broker/connection/ihv-archive-bridge/state`. It checks application and gateway
receipt age and QoS-0 rows after the durable-handoff cutoff. It checks delivery backlog
count/age, blocked rows, and increases in container restart counts or container replacements.
It checks each delivery sink on its own. `delivery-thingsboard`, `delivery-influxdb`, and
`delivery-postgres-http` fail when a row stays undelivered 15 minutes after its first attempt.
They also fail when rows have been due for 15 minutes and the sink had no success in that time.
It checks the encrypted archive backup receipt for a failed run or a last success older than 36
hours. A missing or invalid receipt also fails the separate `archive-backup` check. It also
checks the host filesystem and both broker plus PostgreSQL data filesystems. Current thresholds
are 180 seconds for receipt freshness and 300 rows or 300 seconds for outstanding delivery
work. Any blocked delivery or 85% disk use also triggers an alert. A restart-count increase or
container replacement alerts once and recovers on the next steady observation. Persistent
failures remain failing until fixed.

`storage.scripts.mac_watchdog.watchdog_contracts` owns `WatchdogConfig`, which reads the
configuration from the environment, and the command-runner contract. Every check module reads
that one configuration type. The typed check result comes from `k8s.monitoring.monitor_checks`,
which the external cluster monitor also uses. `watchdog_compose_checks` owns Compose service
and bridge capture plus database receipt, QoS, and backlog evaluation.
`watchdog_delivery_checks` owns the per-sink delivery query and its evaluation. Both modules
read the archive database through `watchdog_compose_checks.archive_query`.
`watchdog_state_checks` owns persisted upload deadlines, encrypted backup receipts,
checksum-audit state, state timestamp ages, and process liveness. Each check reads its state
file through `common.io.json_helpers.load_json_object_or_empty`, which gives an empty object
for a missing or invalid file. `watchdog_checks` owns host disk, restart, and Nextcloud
temporary-file checks, stable collection order, and restart-observation persistence. The
smaller `watchdog` module owns the bounded subprocess adapter, transition alerts through
`monitor_checks`, external heartbeat publication, and the command-line entry point.
`WatchdogConfig` checks the QoS cutoff with the repository's strict aware timestamp parser and
keeps the `IHV_ARCHIVE_QOS_CUTOFF` diagnostic.

The watchdog deployer ships that complete module closure as one runtime bundle.

Every check has independent state in
`~/Library/Application Support/IHV/chirpstack-watchdog-alerts.json` and uses the shared
transition-aware sender. Direct local SMTP is suppressed during the Prometheus migration. State
still advances for dual-run comparison.

SMTP values remain available for explicit delivery validation and are copied without logging
them from the existing `nrp-thingsboard/ihv-prometheus-email-smtp` Secret into the owner-only
`~/.config/ihv/chirpstack-watchdog.env`. Observation state used for restart deltas is separate
and is atomically persisted with owner-only directory and file modes through the shared JSON
state writer. Output is credential-free JSON in
`~/Library/Logs/ihv/chirpstack-archive-watchdog.log`.

After evaluating those local transitions, every run posts an authenticated heartbeat to
`/chirpstack-integration/watchdog-heartbeat`. The sensor-ingestion service persists it as a
`watchdog_heartbeat` raw event and returns the latest database receipt time and server-computed
age.

The payload holds overall health, the failed check names, and a `failures` list. Each entry in
`failures` has the check name, its summary (at most 300 characters), and its integer exit code
or `null`, in the order of the failed check names. The status route returns the same list. The
sensor API also exports the heartbeat age and the failed checks at `/metrics`, and Prometheus
alerts on each failed check. See
[the coverage map](../k8s/monitoring/MONITOR_COVERAGE.md#mac-studio-archive-checks).

The independent `nrp-thingsboard/ihv-chirpstack-archive-deadman` CronJob reads that persisted
status once a minute through the in-cluster sensor-ingestion Service. It retries transient
transport failures three times and fails when every read fails, the latest database receipt is
older than 180 seconds, or the fresh heartbeat reports an unhealthy local check. Prometheus
alerts when the dead-man's last success is older than 180 seconds. Direct dead-man SMTP is
suppressed. Its ServiceAccount can read and patch only that CronJob, and its Secret contains
only the sensor-ingestion token. This detects a stopped LaunchAgent, unreachable Mac, failed
heartbeat publisher, unavailable public heartbeat ingress, and unavailable heartbeat API
without treating a single worker-to-public-ingress TLS failure as a Mac outage.

The Mac also posts a `chirpstack-archive-backup` heartbeat with only the `archive-backup`
check. `nrp-thingsboard/ihv-chirpstack-archive-backup-deadman` reads it each minute. Its
separate Prometheus rule gives backup failures an alert identity even when the aggregate
checksum audit is already failing.

Deploy or refresh only the watchdog, without recreating any Compose service, with:

```bash
storage/macos/deploy_mac_watchdog.sh
make thingsboard-influxdb-monitoring-reconcile
```

Set `IHV_WATCHDOG_VALIDATE_EMAIL=true` for an explicit, isolated failure/recovery delivery
pair. Normal deployment runs a healthy preflight before loading the LaunchAgent. On the
2026-08-21 rollout, the first unattended minute exited 0 with bridge state 1 and fresh
application and gateway receipts. It found no post-cutoff QoS-0 rows, blocked or old
deliveries, or restart-count increase. Host disk use was 38%, with 1% use on each checked
container filesystem. The heartbeat received HTTP 204. The external evaluator then completed on
its minute schedule. A controlled stale transition persisted `failing`, and the next normal
scheduled evaluation sent recovery mail and restored `ok` from a 54.2-second heartbeat. Its
active deadline is 120 seconds so a cold image pull plus SMTP delivery cannot consume the
entire Job lifetime.

The resumed 2026-08-20 rollout identified the apparent gateway QoS mismatch at its real source:
the Kona's direct MQTT Forwarder connection, not either local Gateway Bridge. The local broker
handoff resolved it without changing gateway credentials. The guarded deployment received new
application and gateway rows at QoS 1, while retaining the eight earlier QoS-0 diagnostic rows
as historical evidence.

A controlled subscriber outage advanced gateway rows from 16 to 19 on reconnect. A second
outage plus private-broker restart advanced them from 22 to 25, proving both the persistent
session and disk-backed queue. Native `event_up` ingestion was live, all 11 ThingsBoard,
InfluxDB, and HTTP application integrations were present during archive-only validation, all 27
sink configuration snapshots existed, and the replay ledger had zero delivery attempts.
[local-archive-rollout.json](../tests/fixtures/operational_evidence/sensors/chirpstack/evidence/local-archive-rollout.json)
retains the credential-free deployment and durability evidence.

The delivery-owner cutover is complete. Stopped ChirpStack at the exact
`2026-08-21T06:04:45.742949Z` boundary. Compared all 335 archived application uplinks by
DevEUI/frame counter and decoded fields against ThingsBoard and both InfluxDB replicas.
Compared them by exact deduplication UUID, nanosecond timestamp, metadata, and decoded object
against external Postgres. The audit found zero missing packet identities, payload conflicts,
or duplicates in ThingsBoard or either Influx replica. It found six direct-HTTP delivery misses
in Postgres. Replayed all six exact source events. An exact reread reached 335 of 335 with zero
payload conflicts.

The old direct integration had no durable delivery-success ledger, so the specific transient
HTTP failure is no longer reconstructable. This isolated the historical disparity to that
delivery path rather than decoding or source-volume differences.

One controlled pre-cutover pilot created a second timestamp beside the native direct delivery,
confirming that simultaneous owners were unsafe. Deleted its ten ThingsBoard values and its
exact point on both Influx replicas. Reread and retained the native records. The audit also
treats documented representations as intentional: ThingsBoard withholds Dragino's 327.6 C
unavailable sentinel, Influx line protocol normalizes carriage-return/newline whitespace in
`data_sum`, and the Apogee DevEUI has different deliberate display names across ChirpStack and
ThingsBoard.

The 33 direct integrations (11 per sink kind) are now stored only in the local credential-
bearing rollback table under cutover ID `aba7543a-1c01-47cc-892e-eaabe1c55741` and are absent
from ChirpStack. `ARCHIVE_REPLAY_ENABLED=true`. The 1,005 pre-cutover delivery rows are marked
`direct_verified`, and the replay worker retries and records all later rows. A live
post-cutover SE01 FPort 3 event, UUID `3d7f6368-6563-47c8-8155-6ace46c48f38`, was reread at its
original timestamp and with its decoded `DATALOG`, `PNACKMD`, and `Node_type` object in all
three sinks. All 25 active devices then produced post-cutover traffic.

The final SenseCAP 30-minute slot reached all three delivery ledgers, and a stable 143-event
boundary contained 429 delivered rows with none pending, blocked, or failed. Missing RSSI, SNR,
or frequency metadata is now omitted instead of blocking an otherwise valid decoded payload.
[local-archive-sink-parity.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/local-archive-sink-parity.json)
retains exact proof.

Rollback is an emergency path that we control. Stop ChirpStack and the replay worker.
Temporarily grant the archive role only the required DML on `public.application_integration`.
Invoke `local_archive.cutover --database-only --rollback` with the recorded cutover UUID. Set
replay false. Revoke that temporary DML. Restart ChirpStack. Reread all 33 restored rows. Never
restore direct integrations while replay is running.

## Live Fleet

On November 12, 2026, we confirm no current or future EM300-DI deployment at IHV. The IHV fleet
does not include EM300-DI. Exclude it from IHV deployment health gaps, missing-device findings
and outage findings. The [historical EM300-DI record](#historical-em300-di-record) keeps its
dated evidence. The Seismic Sensor exists but is dormant and low priority. Exclude its silence
from active-fleet health gaps and defer activation work until we create an activation task.
These classifications supersede deployment expectations in the historical inventory below.

The tenant contained 27 registered devices on 2026-08-03. One of them was the EM300-DI
registration. Of the 26 project-scope registrations, 25 were actively uplinking and the
prototype seismic sensor had never joined. The table lists only the 26 project-scope devices.

| Application or family          | Devices | Current state                                                            | Stored-history recovery                                                                                                                                  |
| ------------------------------ | ------: | ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Milesight EM500-CO2            |       8 | Active at an observed ten-minute cadence. Firmware reports v1.7 or v1.17 | Data Storage, Data Retransmission, and Rejoin Mode are enabled. Earlier confirmed point and 20-minute range probes returned documented no-data responses |
| Milesight EM500-PP             |       1 | Active. Firmware version is not in current telemetry                     | Data Storage, Data Retransmission, and Rejoin Mode are enabled. Earlier confirmed point and range probes returned documented no-data responses           |
| Dragino SDI-12-LS              |       6 | Active. Units 1–3 report 1.2.0, units 4–6 report 1.3.2                   | Units 4–6 have synchronized datalog and `PNACKMD=1` enabled and behaviorally verified. Units 1–3 are below the documented firmware 1.3.0 minimum         |
| Dragino SE01-LS                |       4 | Active. All report 1.3.2                                                 | All four have synchronized datalog and `PNACKMD=1` enabled and behaviorally verified. The current codec still does not preserve replay timestamps        |
| Dragino SE0X-LS                |       4 | Active. All report 1.0.0                                                 | No datalog or history-query contract is documented for the deployed family                                                                               |
| SenseCAP S2103                 |       2 | Active                                                                   | Storage cannot be claimed: the guide's offline `0x7f` examples are S2107-specific, while S210X downlinks document only interval changes and reboot       |
| RAK WisBlock seismic prototype |       1 | Dormant. Activate only on a user-created task                            | No source telemetry exists to recover                                                                                                                    |

The
[2026-10-16 Dragino firmware audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-firmware-audit-2026-10-16/README.md)
compares the recorded versions with Dragino's public releases and lists individual devices,
locations, and retained status evidence. These recorded versions are not a fresh device
readback.

We confirmed on September 10 that the RAK seismic prototype is not deployed. It remains
inactive pending deployment. Exclude it from active-fleet delivery, RF-loss and recovery
completion criteria. It does not block tasks. Verify joining, telemetry, current credentials
and persistent buffering before deployment.

The sixth SDI-12 device is the Apogee UV profile. Its status response confirmed firmware 1.3.2,
and its datalog settings passed the same live verification as units 4–5.

## EM500-PP Profile

The isolated `EM500-PP-4842` profile is synchronized with Milesight's official decoder pinned
at commit `e79c9d8b25ec66b6aad34c9240cfaa2ccd1353e3`. Exact tests cover current battery and
pressure telemetry, stored-history timestamps and pressure, IPSo/hardware/firmware/Class A
metadata, and reset/status fields. The profile's declared uplink interval is 600 seconds,
matching the device's observed ten-minute cadence instead of the previous stale 3,600-second
metadata.

Run the guarded, dry-run-first readback with:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.device_profiles.sync_em500_pp_profile
```

The synchronizer requires the profile to be assigned only to DevEUI `24e124126e471477` in the
Iron Horse tenant and refuses to continue while its downlink queue is non-empty. The live apply
and complete pre-apply rollback profile are retained in
[em500-pp-profile-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-pp-profile-rollout.json)
and
[em500-pp-profile-before.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-pp-profile-before.json).

No historical rewrite is required. The legacy and current decoders produce identical battery
and pressure values for all 14 raw payloads in the retained ChirpStack window. Neither
ThingsBoard nor InfluxDB retains the application payload needed to derive newly supported
metadata/status fields from older events. Rewriting the existing measurement series would add
no information and could duplicate timestamps. The first post-update uplink, frame 4626,
decoded pressure 224 at `2026-08-09T20:27:28.398482054Z`. ThingsBoard and InfluxDB retained the
same frame and value within 87 ms. The credential-free evidence and explicit no-backfill
decision are in
[em500-pp-runtime-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-pp-runtime-audit.json).

## Historical EM300-DI Record

This section is historical. On November 12, 2026, we confirmed no current or future EM300-DI
deployment at IHV. Do not schedule recovery, profile synchronization, source-routing or
reconciliation work for it. The shared sensor-inventory policy excludes its name and DevEUI
`24e124136f206762` from GIS, dashboard and ThingsBoard sync outputs. The public export and the
active-field watchdog also exclude it. The checked-in device map, GIS sheet and device-health
dashboard still list it until their next regeneration. The ThingsBoard telemetry-key snapshot
lists it while the live device exists.

On December 4, 2026, the repository removed the EM300-DI audit and profile tooling, its pinned
decoder and their test fixtures. Git history keeps them. The live ChirpStack and ThingsBoard
registrations and their integrations still exist. Their removal is a live change that needs our
approval.

The observations below date from August 2026. The audit result is in
[em300-di-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-audit.json).
The audit found a healthy server contract. The device was enabled and its US915 LoRaWAN 1.0.3
profile supported OTAA. Its keys existed. Its ThingsBoard token was unique across all 27
registered devices. Its queue was empty. Its application had the expected InfluxDB, MQTT, and
ThingsBoard integrations. The profile apply and rollback state are in
[em300-di-profile-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-profile-rollout.json)
and
[em300-di-profile-before.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-profile-before.json).

On August 9, 2026, the field node was transmitting again. ThingsBoard retained a frame-counter
reset and decoded frames 1-22 through `2026-08-09T17:14:51.873Z` at a ten-minute cadence. Frame
22 reported 76% battery, DR3, -104 dBm RSSI, and 9 dB SNR. However, the ThingsBoard device kept
application ID `2f81b6fd-c77d-433b-b33f-27abbd28effc`. The EM300-DI application in the Iron
Horse tenant was `384349c9-7ae9-4520-90d6-8332c7fe0dd9`, last seen on
`2025-12-20T00:44:32.020145Z`. The Iron Horse application therefore received no active traffic.

Authenticated global-admin readback proved that the configured server had only the Iron Horse
tenant, resolved the DevEUI only to the canonical application, and returned
`Object does not exist` for legacy application `2f81b6fd-c77d-433b-b33f-27abbd28effc`. The live
route therefore originated from a second ChirpStack server. The project accepted that
unresolved split. The
[em300-di-source-admin-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/6cc63578e342d56874e582eacf3ddef120337f04/tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em300-di-source-admin-verification.json)
file keeps that evidence.

## Apogee SU-221 UV-A

The deployed SU-221 is `SDI-12-LS-US915-6`, DevEUI `a8404117585fd05d`, on the isolated
`SDI-12-LS-Apogee` profile. A bench SDI-12 sensor with DevEUI ending `B1F0` carries the same
label. On December 20 we decided that the deployed sensor keeps the name, and our records call
the bench sensor `SDI-12-LS bench B1F0`. The vineyard reference manual is
`IHV_UPLOAD/sensor reference/Apogee UV sensor/SU-221-SS.pdf` in the `ihv-cenic` S3 bucket. The
current [Apogee SU-221 manual](https://www.apogeeinstruments.com/content/SU-221-SS.pdf) defines
the default `M`/`M0` result as UV-A energy flux in W/m² and places the one-character SDI-12
address before the signed measurement response.

The Dragino uplink prepends two non-text control bytes before that response. The original
profile-local branch incorrectly inspected byte 3 as if it were the address, so it never
emitted its attempted UV field. The corrected codec filters those control bytes, preserves
`data_sum`, removes the one-character SDI-12 address, and emits one canonical
`uv_a_irradiance_w_m2` number. Small negative nighttime readings remain unmodified. A malformed
response omits the canonical field instead of inventing zero.

The guarded codec rollout is complete. Its assignment, retained-payload decode, hashes, and
live readback remain in
[apogee-uv-codec-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/apogee-uv-codec-rollout.json).
Correlate the newest ChirpStack object with ThingsBoard through the current runtime audit:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.audit_apogee_uv
```

The audit uses the shared `sensors.chirpstack.retained_uplinks` selector with the existing
whole-millisecond ordering contract, then retains its Apogee-specific missing-evidence
diagnostic at the command boundary.

ThingsBoard stores the value as `data_uv_a_irradiance_w_m2`. ChirpStack's InfluxDB integration
maps it to `device_frmpayload_data_uv_a_irradiance_w_m2`. The repaired integration delivered
frame 76673 to InfluxDB at `2026-08-09T15:43:17.406847815Z`. ThingsBoard retained the same
18.5823 W/m² value and frame counter 20 ms later.

ThingsBoard retained 150,239 raw rows from `2026-05-28T21:08:49.769Z` through the live codec
repair. The missing-only replay wrote 150,210 canonical values at their exact raw timestamps.
One post-repair value already existed, and a complete reread found zero remaining decodable
rows. The 28 omitted rows are address-only `0<cr><lf>` service responses, not measurements. Run
`PYTHONPATH=. .venv/bin/python -m sensors.thingsboard.apogee_uv.backfill` to preview the same
idempotent plan. Apply mode requires `--apply --report PATH` and persists per-chunk
checkpoints. `sensors/thingsboard/apogee_uv/records.py` owns pure decoding, conflict rejection,
and missing-record projection. `sensors/thingsboard/apogee_uv/replay_execution.py` owns typed
chunk/write policy, bounded ThingsBoard replay, retry accounting, and checkpoint state behind
that command.

There is no earlier ThingsBoard source to replay. The entity now named `Apogee SU-221 UV` was
created at `2026-05-28T21:08:01.935Z`, only 47.834 seconds before its first raw packet, first
battery value, and frame counter 26,244. The nonzero first counter proves earlier device
transmissions existed outside this ThingsBoard entity. The old InfluxDB inventory includes this
DevEUI, but its pre-May boundary cannot be audited until the shared token is repaired.

## Outage-Recovery Result

ThingsBoard retained no historical-message indicator after either 2026 outage window. Across
the affected Dragino and SenseCAP devices, the audit found no FPort 3 replay, Dragino
`DATALOG`, Milesight `history`, or SenseCAP offline `0x7f` packet. Counter gaps therefore do
not show that devices retransmitted their missing observations after ChirpStack recovered.

The initial unconfirmed time-point query to `EM500-CO2-915M-1` produced no device response.
Later event capture recovered its `txack`: gateway `647fdafffe01a382` transmitted queue item
`33da8647-3b6b-4b9f-9e72-01cec64e20e2` at `2026-08-03T23:45:53.962838966Z`. A gateway
transmission acknowledgment does not prove that the device radio received an unconfirmed
downlink.

A controlled repeat targeted the device's known ThingsBoard observation at
`2026-08-04T00:05:57Z` and required confirmation. Gateway transmission of queue item
`1d075de3-c56c-4ad7-a102-7486bb2224c9` occurred at `00:15:59.276239634Z`. The device returned
both `acknowledged=true` and the Milesight application response `fc6b02` at `00:16:01Z`.
Milesight defines `fc6b02` as no data at the requested time. This proves that the repeated
query reached the device and that it had no stored record for a periodic observation that
ThingsBoard received ten minutes earlier.

The result does not prove the storage setting during the May/June outages or that every slot in
the current device buffer is empty. The LoRaWAN protocol exposes a command to set Data Storage,
but no read-only command or historical setting audit. A broad range query could trigger up to
300 battery-consuming historical uplinks, so it was not sent after the targeted no-data proof.

The controlled proof was then extended to all eight active EM500-CO2 devices and the active
EM500-PP. Each confirmed point query targeted an exact, known ThingsBoard observation and
returned `fc6b02`. Each device was then asked for only the 20-minute range centered on that
observation, an inclusive window containing no more than three ten-minute records. All nine
range queue items have a matching gateway `txack`, `acknowledged=true`, and `fc6c02` response,
and all nine queues are empty. This rules out a seconds-level timestamp mismatch for those
probes, while retaining the older-outage and whole-buffer limits above. The redacted correlated
[milesight-fleet-history-proof.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-fleet-history-proof.json)
retains evidence.

On 2026-08-04, all nine active EM500 devices received confirmed enable commands for Data
Storage and Data Retransmission and returned the exact device-side responses `fe6801` and
`fe6901`. They also acknowledged Rejoin Mode with the documented legacy success response
`7e850600007e`. Each command has a correlated gateway transmission, confirmed device ACK, exact
application response, and empty final queue. No fresh ChirpStack join event or frame-counter
reset followed the Rejoin Mode reply, so this proves the device accepted the setting but does
not claim that an immediate OTAA rejoin occurred. This protects future outages. It cannot
retroactively create May/June records.
[milesight-reliability-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-reliability-rollout.json)
retains redacted evidence.

A separate live status readback tested whether the deployed EM500-CO2 firmware exposes its
current CO2 calibration configuration. All eight confirmed `ff28ff` requests have correlated
gateway transmissions, device acknowledgements, application responses, and empty final queues,
but every response contains only current measurements. None contains the manual calibration or
seven-day automatic background-calibration setting. Units 2 and 8 needed approximately 35 and
21 minutes respectively to complete even this small confirmed exchange, which is additional
weak-link evidence.
[em500-co2-status-readback.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-status-readback.json)
retains the correlated negative readback.

The physical follow-up is complete. Milesight ToolBox NFC screenshots captured on 2026-08-05
identify all eight DevEUIs and show the same configuration on every unit: CO2 and barometric
pressure compensation enabled. Auto Background Calibration, Numerical Calibration, and the
barometric-pressure/temperature/humidity numerical-calibration channels disabled. Manual and
factory calibration are action buttons, so the screenshots do not expose or imply whether
either action ran previously. No physical or OTA calibration write was approved or applied, and
no state was inferred from low measurements. The screenshot filenames, capture times, hashes,
and reviewed configuration are retained in
[em500-co2-toolbox-calibration.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-toolbox-calibration.json).

The retained ThingsBoard measurement audit found 181,113 EM500-CO2 observation timestamps
across all eight devices. At every timestamp, CO2, pressure, temperature, and humidity have
exact timestamp-set parity. There are zero partial bundles and zero duplicate timestamps per
key. All eight also have current `data_history_enable=enable` and
`data_retransmit_enable=enable` echoes. A bounded device-local history query then returned a
recent `20ce` record with identical values for each unit. The embedded device clocks were
approximately 20-24 seconds ahead of ThingsBoard arrival timestamps. These checks prove the
integrity of data ThingsBoard retained and current post-enable device storage. They do not
restore packets lost over RF, the known sitewide gaps, or records from before storage was
enabled.
[em500-co2-history-integrity.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-history-integrity.json)
retains evidence and
[em500-co2-local-history-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-local-history-verification.json).

The same future-outage protection was applied where Dragino documents it. SDI-12 units 4–6 and
all four SE01 units received confirmed `SYNCMOD=1`, status activation, and `PNACKMD=1`
commands. Every node returned a status packet, acknowledged all three commands, switched from
unconfirmed to confirmed data uplinks after `PNACKMD=1`, and ended with an empty queue. This is
behavioral readback of the otherwise write-only setting. SDI-12 units 1–3 were not given the
datalog commands because their firmware 1.2.0 is below the documented 1.3.0 minimum. All 14
active Dragino nodes received the documented 1,200-second timer command. Thirteen acknowledged
it at the first natural uplink roughly 20 minutes later. `SE0X-LS-2`'s first slot was lost over
RF. Its next uplink arrived after two slots with `f_cnt` advancing by two, proving a missed
20-minute uplink rather than a 40-minute setting. Its timer is therefore verified behaviorally
rather than by a positive device ACK. All 14 queues are empty and ThingsBoard received the
correlated timer-boundary uplinks within 0.190 seconds of ChirpStack. No `0x31` history request
was sent.
[dragino-datalog-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-datalog-rollout.json)
retains correlated evidence.

On 2026-08-20 the reporting policy was deliberately revised: the ATMOS 41 node
`SDI-12-LS-US915-3` now transmits every 30 seconds, while the four matric-potential SDI nodes,
all four SE01 soil-moisture nodes, all four SE0X soil nodes, and the Apogee UV SDI node
transmit every 300 seconds. The ATMOS 41 samples its sensors internally about every three
seconds and returns interval aggregates, including a maximum wind gust plus accumulated
precipitation and lightning, so the shorter LoRaWAN interval increases the temporal resolution
of those summaries without changing the sensor's internal sampling loop. Correlated device
acknowledgements, two post-change uplinks per target, observed intervals, and empty final
queues confirmed the change. This rollout has no checked-in reconciliation artifact.

## EM500 Radio Reliability

The apparent 20-60 minute arrival gaps are missing ten-minute uplinks, not longer configured
report intervals. In a 12-hour ThingsBoard audit, every gap advanced the LoRaWAN frame counter
by exactly the number of absent ten-minute slots. Units 1 and 4 lost none. Units 2, 3, 5, 6, 7,
and 8 lost 5, 1, 11, 11, 4, and 17 respectively. The loss pattern follows link quality: median
RSSI/SNR was -95 dBm/9 dB for unit 1 and -97 dBm/8.5 dB for unit 4, versus about -110 dBm and
near-zero or negative SNR for units 5, 6, and 8. Batteries remained 97.6-98.8 percent.

ChirpStack showed one online gateway with steady hourly receive totals, while current weak-node
uplinks had `ADR=true`, used US915 DR3 (SF7/125 kHz), and were received by that gateway alone.
This makes marginal single-gateway RF reception the primary cause rather than a ThingsBoard
integration delay or a shared gateway outage.

The network server cannot improve the physical path's RSSI remotely, but it can improve link
budget through ADR. The shared default-ADR profile remains unchanged. Unit 5 alone was moved at
`2026-08-04T03:25:27Z` to cloned profile `79388a1f-6064-473a-83d3-8fad3aa952af`. Its initial
DR0-DR2 supported-rate override did not constrain ChirpStack's default ADR: the node
acknowledged a server request for DR3 at `2026-08-04T03:49:02Z`. The server was therefore given
a registered `default_dr2_cap` plugin, copied from the v4.19 default algorithm with only its
maximum output clamped to DR2, and the pilot profile was updated to use it at `03:53:43Z`. The
misleading supported-rate override was then removed. That field is inherited unchanged from the
shared profile, leaving the selected ADR algorithm as the sole DR2 constraint. At
`2026-08-04T04:19:07.843Z`, ThingsBoard read back unit 5's frame-counter 3789 uplink at DR2,
correlated with ChirpStack's LinkADRReq acknowledgement. Use that timestamp as the start of the
24-hour comparison window. Its completed matched result improved from 25 missing uplinks out of
a 147-uplink counter span at DR3 (17.01%) to 13 out of 149 at DR2 (8.72%). Across the full
38.4-hour DR2 span it lost 20 of 235 (8.51%). Median RSSI stayed at -111 dBm while SNR moved
from -1.2 to -2.0 dB, so the improvement comes from DR2 link budget rather than a better
physical path.
[em500-co2-rf-pilot-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-rf-pilot-audit.json)
retains the reproducible result.

That completed gate authorized the weak-node extension. Before assigning another device, the
guarded command transactionally synchronized the isolated profile with the current shared
measurement map, adding the five `history_1_*` declarations and generalizing its description.
Exact readback passed and unit 5's assignment did not change. A second clean preflight then
assigned the same profile only to units 6 and 8 at `2026-08-05T18:39:49Z`. Every Milesight
queue remained empty. Unit 8's frame 4038 reached ChirpStack at DR2 at `18:50:06.011Z` and
ThingsBoard 59 ms later. Unit 6's frame 4038 reached ChirpStack at DR2 at `18:52:39.036Z` and
ThingsBoard 75 ms later. Their independent 24-hour windows therefore start at the ThingsBoard
timestamps `18:50:06.070Z` and `18:52:39.112Z`. Both completed windows improved: unit 6 moved
from 21/148 missing uplinks (14.19%) at DR3 to 15/143 (10.49%) at DR2, and unit 8 moved from
25/148 (16.89%) to 20/142 (14.08%). Their median RSSI remained about -111 dBm and median SNR
worsened to roughly -3 dB. The improvement is link-budget evidence, not a better physical path.
A higher region-wide ADR installation margin remains a less surgical option because it affects
every device. A nearer or better-sited second gateway is still the strongest physical fix.

A 72-hour whole-fleet audit on 2026-08-09 classified 13 devices healthy, five marginal, eight
weak, and the never-joined seismic node inactive. The weak set was EM300-DI, EM500-CO2 units 2,
5, 6, and 8, SDI-12 unit 4, and SE0X units 2 and 4. EM300-DI has no IHV deployment, so its weak
link is not a current fleet finding. The online Kona gateway received 6,201 packets across all
eight US915 uplink frequencies, with per-frequency totals from 671 to 819. That balanced
channel use and the continued health of strong-link nodes give no fleet-wide interference
signature, though they are not a spectrum scan. Every assigned profile has an ADR algorithm.
Actual device output power is not carried by LoRaWAN uplinks or retained ThingsBoard telemetry,
so exact conducted/radiated power still requires vendor ToolBox readback or physical RF
measurement. Do not extend the approved unit-5/6/8 DR2 allowlist without a new bounded,
family-specific transition plan.

The plugin is version-coupled by design. On every ChirpStack upgrade, diff it against that
release's upstream default ADR implementation and re-run its execution tests before starting
the upgraded service. The only intentional behavioral difference is the DR2 ceiling.

ChirpStack's tenant gRPC event stream replayed a bounded recent event window, which was enough
to recover correlated range responses after the first concurrent capture saturated. It is not a
durable archive and retained nothing from the May/June outages. Those old gaps can only be
reconstructed from storage enabled on the device before the outage, or from an operator export
of the original ChirpStack/MQTT integration archive. Skipped frame counters alone never contain
the missing payload or its observation timestamp.

## Safe Milesight Workflow

The committed command is dry-run only unless `--enqueue` is explicit. Always start with one
time point on one idle device:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.history.probe_history \
  --dev-eui 24e124126f015410 \
  --family em500-co2 \
  --at 2026-08-01T12:00:00Z
```

After confirming device-side storage support, capture a real response into an ignored report:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.history.probe_history \
  --dev-eui 24e124126f015410 \
  --family em500-co2 \
  --at 2026-08-01T12:00:00Z \
  --capture-timeout 900 \
  --enqueue \
  --report tmp/em500-co2-1-history.json
```

Only after a confirmed point query returns `fc6b02`, a timestamp-tolerance check may use a
range no wider than 20 minutes. The command rejects broader windows before enqueueing:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.history.probe_history \
  --dev-eui 24e124126f015410 \
  --family em500-co2 \
  --from 2026-08-03T23:55:57Z \
  --to 2026-08-04T00:15:57Z \
  --confirmed \
  --enqueue \
  --report tmp/em500-co2-1-narrow-range.json
```

The probe refuses to alter a non-empty device queue and never flushes unrelated downlinks. It
captures raw bytes so reconciliation does not trust a derived codec object. Add `--confirmed`
when delivery proof is required. The report records matching gateway `txack` and device `ack`
events without treating a gateway transmission as device receipt.

Plan a ThingsBoard replay before applying it:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.history.reconcile_history \
  --probe-report tmp/em500-co2-1-history.json \
  --family em500-co2 \
  --device-name EM500-CO2-915M-1 \
  --output tmp/em500-co2-1-reconciliation.json
```

Review the source and planned record counts, then repeat with `--apply`. The reconciler
re-decodes only raw `20ce` payloads, preserves each embedded device timestamp, writes only
missing key/timestamp pairs, rejects conflicting duplicate values, and verifies that the
post-write missing set is empty. This prevents logging recovered observations at the replay
time or duplicating existing live data.

The reliability command is also dry-run-first. It operates only on the exact nine-device
allowlist, refuses non-empty queues, and verifies confirmed delivery plus the expected
device-side application reply before reporting success:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.reliability data-storage
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.reliability data-storage \
  --apply --report tmp/data-storage-applied.json
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.reliability dr2-pilot
```

Use `--target` to retry one named device without touching the rest of the fleet. The DR pilot
requires the registered `default_dr2_cap` algorithm, creates or transactionally reconciles a
dedicated profile, and rolls the profile or assignment back if post-update verification fails.
The command accepts only the pre-approved weak-link candidates, units 5, 6, and 8. Preview
selected targets together before applying them:

```bash
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.reliability dr2-pilot \
  --target EM500-CO2-915M-6 --target EM500-CO2-915M-8
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.dr2_pilot.audit_em500_dr2_extension \
  --not-before 2026-08-05T18:39:49.404868Z \
  --report tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-extension-runtime.json
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.milesight.dr2_pilot.audit_em500_rf \
  --extension-proof tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-extension-runtime.json \
  --output tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-extension-rf-audit.json
```

All 11 applications use the InfluxDB v2 integration contract, whose write token is independent
of the operator login. The 2026-08-09 rotation passed the exact-contract preflight, updated all
11 integrations, and reread every installed token with HTTP 204. Fresh EM500-CO2, ATMOS 41, and
Apogee rows then matched the ThingsBoard value and frame counter. Never copy an operator
password into the integrations as a guess.

When the replacement bucket-write token is available, supply it only through the dedicated
environment variable. First run the credential preflight, then apply the same validated change
across all applications:

```bash
export CHIRPSTACK_INFLUXDB_TOKEN='use-the-team-secret-store-value'
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.integrations.sync_influxdb_integration_token
PYTHONPATH=. .venv/bin/python -m sensors.chirpstack.integrations.sync_influxdb_integration_token --apply
unset CHIRPSTACK_INFLUXDB_TOKEN
```

The command never prints the token. Before mutation, it requires HTTP 204 from an authenticated
empty-body v2 write request on each unique endpoint/organization/bucket contract. It changes
only the token field. If a later gRPC update fails, it rolls back already-updated applications.
After apply, it re-reads and probes every integration.

The earlier password-backed attempt could not mint the token: on 2026-08-04 it resolved the
exact `ihv` bucket and listed the authorization surface, but `POST /api/v2/authorizations`
returned HTTP 401 before creating anything. The installed replacement is correctly
bucket-write-only: its empty and real writes return HTTP 204 while Flux queries return
HTTP 401. Readback now uses the separate `IHV repository operator readback` authorization: it
has one read permission on the `ihv` bucket, uses the primary-backed authenticated query path,
and rejected an empty write with HTTP 403. Its credential remains only in the ignored
mode-`0600` operator file. The archive write token was not changed.

The ATMOS authentication gap was bounded from Influx frame 66094 at `2026-07-31T16:07:43.804Z`
to recovered frame 76680 at `2026-08-09T15:42:38.38351118Z`. ThingsBoard retained 10,486
intervening raw packets and one counter-only packet. The timestamp review found exact
millisecond parity on all 4,668 paired pre-upgrade frames. The 140 paired post-upgrade frames
had non-constant ThingsBoard-minus-Influx timing from -72 to +33 ms through p99, plus one
+1,058 ms outlier, so no synthetic offset is defensible. The 2026-08-11 backfill therefore used
the retained ThingsBoard timestamp unchanged and restored 52,430 points: 10,486 rows each for
raw `data_sum`, `BatV`, `EXTI_Trigger`, `Node_type`, and `Payver`. In-cluster readback found
exact counts, tags, timestamps, and values after the same carriage-return normalization present
in the pre-outage Influx series.

The `device_uplink` fields were not fabricated because ThingsBoard did not retain their
per-packet Influx `frequency` tag. Frame 70675 has no surviving payload measurement, and the
periodic `device_status` rows are outside this packet-payload recovery scope. See
[atmos41-influx-auth-gap.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/atmos41-influx-auth-gap.json)
and
[atmos41-influx-payload-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/atmos41-influx-payload-backfill.json).

## InfluxDB Type and Replica Recovery

The live SE01-LS and SE0X-LS decoders previously used JavaScript `toFixed()`, which returns a
string, for sensor values that ThingsBoard stores in `dbl_v` or `long_v`. A standby seed had
materialized those same measurements as Influx floats, so native replication stopped on field
type conflicts. The canonical contract is now unambiguous: the decoder emits JavaScript
numbers, ThingsBoard stores numeric values, and Influx stores floats. The rebuild evidence
records The live SE01 and SE0X profile hashes, and all current fixed-point calculations perform
an explicit `Number` or `parseFloat` conversion.

After backup job `influxdb-backup-manual-163550` completed and verified, the repair deleted
only the 12 affected soil measurements from both replicas and restored 14,212,738 points from
ThingsBoard numeric columns. Both nodes now have identical per-measurement counts and report
every rebuilt measurement as a float. The fleet pass replayed 895,613 retained payload points
across all 27 matched sources. A second canonical-primary replay restored 859,576 device
payload, uplink, and status fields that ThingsBoard could not reproduce. The affected window
has exact primary/standby parity across 72 measurement/field series. Direct replication reports
zero remaining bytes. The temporary type-normalization proxy is no longer present.

The fleet timestamp rule remains conservative: use the exact existing Influx event timestamp
when a device/frame-counter match exists, otherwise use the retained ThingsBoard timestamp
unchanged. The replay applies no synthetic sink delta. A current comparison of all 49 actively
emitted payload keys found zero ThingsBoard/Influx type mismatches. EM300-DI was then routed
through an alternate source, so its two resumed packets at 18:54 and 19:04 UTC required the
final bounded ThingsBoard reconciliation. Both Influx nodes now contain the 19:04 packet. See
[dragino-numeric-influx-rebuild.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-numeric-influx-rebuild.json),
[thingsboard-fleet-influx-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/thingsboard-fleet-influx-backfill.json),
and
[influx-device-replica-replay.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influx-device-replica-replay.json).

The production watchdog now limits ingest-freshness alarms to the canonical `ihv` bucket. The
`ihv-lsn50` recovery bucket has been dormant since 2026-07-31 and is not a target of any
current ChirpStack integration, so treating it as active ingest produced false failed Jobs
despite a healthy primary, standby, and replica. A post-repair watchdog run passed all eight
checks.

## Dragino and SenseCAP Guardrails

Do not send Dragino `0x31` range requests yet. The pure builder and SE01 history decoder in
`sensors/chirpstack/history_recovery.py` are covered against the vendor byte formats and the
SE01 decoder now returns the canonical `data_*` soil keys at each embedded timestamp. The live
SE01 FPort 3 branch also works under ChirpStack 4.19 strict mode after declaring the vendor
codec's previously implicit `data_sum` accumulator. The remaining boundary is the effectful
replay: the pure SDI-12 parser preserves each vendor FPort 3 entry's embedded timestamp,
battery, version, and sensor response. A pure unit 4–6 decoder now validates one `F1` response
and emits the same flattened raw, battery, status, and UV keys as the deployed profiles. Its
tests wrap retained FPort 2 bytes from all three nodes with a constructed history timestamp. No
live SDI FPort 3 response has been decoded. A read-only audit decoded 1,077 retained SE01 FPort
3 frames. Most embedded device times follow archive arrival. Eight candidate history and normal
uplink pairs matched all 24 sampled ThingsBoard soil values at the normal uplink time; the
embedded times were 26 to 936 seconds later. Equal values do not prove event identity. Retain
embedded time as provenance and admit a replay time only with independent source proof. Require
event identity before skipping a matching value. Hold unmatched or ambiguous observations
without applying a device-wide time correction. See the
[SE01 archive audit](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/se01-fport3-archive-audit-2026-09-29.md).
The prior SE01 FPort 3 `DATALOG` divides conductivity by ten although the same raw field in
FPort 2 stays unscaled. The pure replay decoder uses the FPort 2 scale for canonical
`data_conduct_SOIL`. Live FPort 3 codec behavior and idempotent writes into both telemetry
sinks must preserve embedded timestamps before a bulk request is safe. Future storage remains
enabled and behaviorally verified on SDI-12 units 4–6 and SE01 units 1–4. Bulk retransmission
before the replay boundary is complete could still create duplicated or incorrectly timed data.

The repository's Dragino codec updater now prepares structured FPort 3 history with each
embedded timestamp and the normal measurement keys. The archive sink renderer withholds this
history from receive-time ThingsBoard and InfluxDB payloads. Retained SE01 frames and
constructed SDI history wrappers pass local decoder checks. The archive guard and three
affected profile codecs were deployed on September 30 local time. Both archive workers are
healthy, and ChirpStack readback found each profile current with empty downlink queues. A
natural post-rollout check now passes five retained SE01 frames, including a multi-entry frame,
against the unchanged live codec. Both running archive renderers withhold history values from
receive-time sensor payloads. No real SDI-12 FPort 3 frame is retained. The history
observations still need independent sample-time and event-identity proof before canonical
replay. Do not send `0x31` requests before that proof.

A bounded SE01 archive plan identifies 40 possible gap records and holds 1,240 others. Its
clock check uses 387 accepted normal/history pairs and has a maximum held-out receive-time
error of 1.167 seconds. This does not prove a missing observation's source time. The
[candidate plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/se01-replay-plan-2026-09-30.json)
records each source entry and estimate. `sensors/replay/se01/reconcile_history.py` can store
these entries in separate ThingsBoard and InfluxDB candidate series. It checks for nearby
canonical data, rejects source conflicts, and reads back both stores. It does not write
canonical soil measurements. The 40 candidate records were written and read back in both sinks.
An idempotent rerun found no missing candidate record or conflict. The October 11 readback
confirms all 40 records and their 18 original source envelopes remain retained. Both stores
preserve `sample_time_proven=false`. Keep `0x31` disabled.

Reopen natural SDI validation when its first real FPort 3 frame is retained. Reopen canonical
replay when independent sample-time and event-identity proof changes. Repeat the bounded check
after a codec, firmware, or replay-owner change. A clock estimate and matching values do not
qualify a canonical observation. See the
[bounded disposition](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/dragino-history-disposition-2026-10-11.md).
This check does not qualify complete telemetry delivery or regional recovery.

The shared ThingsBoard history planner compares an existing numeric value at each key and
timestamp before it skips that value. It rejects a conflict or a malformed stored value. This
guard also applies to Milesight history reconciliation. It does not check InfluxDB or prove
that a bounded ThingsBoard read includes every stored record. The Milesight caller now splits
raw reads when any key reaches the per-key limit. It fails if a one-millisecond window still
reaches that limit, before planning writes or verifying them.

Do not prompt SenseCAP S2103 devices for history. The current S210X guide limits its `0x7f`
offline-packet examples to S2107. Its LoRaWAN downlink section documents only interval changes
and reboot. The current official S210X decoder also has no `0x7f` branch. There is therefore no
documented S2103 storage setting, readback, or replay contract to enable or verify.

ChirpStack 4.19 evaluates JavaScript codecs in strict mode. The live SE0X codec previously
assigned `type`, `i`, `j`, and `k` without declarations and failed with `ReferenceError`. The
SE01 FPort 3 branch likewise assigned `data_sum` implicitly and returned an empty object. The
guarded repairs added declarations without changing successful decoded output, applied each
patch, and re-read it from the server. Strict local evaluation of the three retained SE01
history frames now returns `DATALOG`, `Node_type`, and `PNACKMD`, and a fresh audit passes for
all seven active profile codecs. This does not add an undocumented SE0X history protocol.

## Code Map

The shared transport, event, history, and codec modules stay at the top of
`sensors/chirpstack/`. The two application integration syncs, their command runner, and their
client are in `integrations/`. The syncs set the PostgreSQL HTTP integration and the InfluxDB
integration token. The Milesight and EM500 device modules, their audits and probes, and the
pinned EM500 decoder are in `milesight/`. `milesight/` imports the shared modules, and no
shared module imports `milesight/`. The Dragino modules stay at the top, because the local
archive image stages them by path.
`tests/sensors/chirpstack/test_milesight_import_direction.py` guards that direction.

The root of `milesight/` holds the shared fleet policy (`reliability_policy.py`), the settings
rollout (`reliability_rollout.py`), and the fleet command (`reliability.py`). Each subfolder
holds one workflow:

- `history/` probes, verifies, and replays the device history.
- `status/` reads back the device status.
- `dr2_pilot/` plans and assigns the DR2 pilot and audits its radio windows.
- `device_profiles/` syncs the device profiles and their decoders.

No workflow imports another, and no root module imports a workflow. The one exception is the
fleet command, whose `dr2-pilot` operation runs the DR2 pilot. The same test guards this
direction.

- `sensors/chirpstack/client.py` owns authenticated gRPC channel plus layered application,
  device, and tenant service construction shared by integration, management, and audit clients.
  It also owns tenant application/integration-kind inventory traversal while preserving server
  order. Protocol clients retain detail reads, presentation sorting, and mutation policy. The
  recovery client adds only bounded live-event operations and its queue/downlink policy.
- `sensors/chirpstack/device_management.py` owns complete ChirpStack device/profile reads and
  writes atop the shared authenticated transport, including tenant identity, exact profile
  discovery, assignment inventory, and queue checks, without embedding fleet-specific target or
  mutation policy.
- `sensors/chirpstack/device_event_capture.py` owns object-shaped event parsing, fail-closed
  freshness checks, validated base64 decoding, and exact queue-item delivery correlation for
  every maintained live Milesight command.
- `sensors/chirpstack/retained_uplinks.py` owns bounded newest-uplink selection shared by the
  Apogee and EM500 runtime audits, including valid-object filtering, expected deadline
  handling, caller-selected timestamp ordering, and the optional inclusive assignment boundary.
- `sensors/chirpstack/history_recovery.py` owns pure vendor query encoding, Dragino interval
  command encoding, Milesight and SE01 history decoding, Unix-second projection through the
  shared strict aware-UTC parser, and timestamp-idempotent ThingsBoard planning.
- `sensors/chirpstack/downlink_exchange.py` owns the guarded downlink exchange. It refuses a
  device with queued downlinks, opens the device event stream before the enqueue, and cancels
  the stream when the `open_downlink_exchange` block ends, also after a failed enqueue or a
  failure before the capture reads the stream. Its `consume_device_events` feeds a capture
  until the capture is done, always cancels the stream, and returns any gRPC error from that
  loop. Each caller keeps its own policy for that error. A test stops any other sensor module
  from enqueueing a downlink.
- `sensors/chirpstack/milesight/history/history_probe_capture.py` owns retained-uplink
  rejection, history-response decoding, terminal capture state, and the history stream-error
  status on top of the shared event boundary.
- `sensors/chirpstack/milesight/history/probe_history.py` owns the dry-run command, query
  selection, and report output for one device.
- `sensors/chirpstack/milesight/history/reconcile_history.py` owns dry-run-first ThingsBoard
  replay and verification.
- `sensors/chirpstack/milesight/status/status_probe_capture.py` owns the pure, resumable status
  event-to-report state machine and distinguishes measurement-only replies from actual
  calibration-configuration evidence.
- `sensors/chirpstack/milesight/status/em500_status_stream.py` owns the status deadline policy,
  state-machine finalization, and final queue evidence over the shared stream consumer.
- `sensors/chirpstack/milesight/status/em500_status_resume.py` owns completion policy, retained
  queue-item reconnection, pending-result selection, and fleet report finalization.
- `sensors/chirpstack/milesight/status/probe_em500_status.py` owns the status query, target
  selection, fleet concurrency, CLI validation, and report output for status readback.
- `sensors/chirpstack/milesight/dr2_pilot/em500_rf_window_analysis.py` owns safety-limited
  ThingsBoard RF window collection, frame-counter loss accounting, and radio summaries shared
  by both pilot audits.
- `sensors/chirpstack/milesight/dr2_pilot/em500_rf_extension_audit.py` validates correlated
  unit-6/unit-8 DR2 boundaries and owns their independent matched-window report and conclusion.
- `sensors/chirpstack/milesight/dr2_pilot/audit_em500_rf.py` owns the fixed unit-5 boundary,
  its pilot conclusion, CLI selection, and durable report output.
- `sensors/chirpstack/milesight/dr2_pilot/em500_dr2_uplink_evidence.py` correlates the selected
  post-assignment ChirpStack frame with its exact ThingsBoard RF observation and establishes
  the per-device 24-hour evaluation gate.
- `sensors/chirpstack/milesight/dr2_pilot/audit_em500_dr2_extension.py` owns live
  pilot-profile, device, and queue admission plus ThingsBoard readback, target orchestration,
  CLI status, and durable evidence.
- `sensors/chirpstack/milesight/history/audit_em500_history_integrity.py` owns full-retention,
  four-measurement timestamp parity and setting-echo verification in ThingsBoard.
- `sensors/chirpstack/milesight/history/em500_local_history_comparison.py` owns the read-only
  ThingsBoard observation projection plus exact-value and device-clock-tolerance matching.
- `sensors/chirpstack/milesight/history/em500_local_history_resume.py` owns retained queue-item
  reconnection, resumable stream capture, and fleet result finalization without new queue
  mutation.
- Status resume and local-history comparison/resume reuse the repository JSON-round-trip object
  clone before mutation while retaining their distinct completion, retry, and matching policy.
- `sensors/chirpstack/milesight/history/verify_em500_local_history.py` owns target selection,
  guarded new queries, fleet concurrency, CLI validation, and durable report output.
- `sensors/chirpstack/milesight/dr2_pilot/dr2_pilot_planning.py` owns read-only fleet
  discovery, the isolated profile contract, weak-node allowlisting, queue preflight, and the
  stable report plan.
- `sensors/chirpstack/milesight/dr2_pilot/dr2_pilot_execution.py` owns profile creation or
  transactional reconciliation, selected-device assignment, complete persisted-state
  verification, and partial-mutation rollback.
- `sensors/chirpstack/milesight/reliability_policy.py` owns the exact active fleet, canonical
  EM500-CO2 subset, and documented setting command and response bytes without ChirpStack
  transport dependencies.
- `sensors/chirpstack/milesight/reliability_rollout.py` owns the fleet queue preflight,
  concurrent confirmed delivery, queue-correlated evidence, and fleet result reporting.
- `sensors/chirpstack/milesight/reliability.py` is the thin package command that selects
  targets and composes the direct manager, policy, and rollout owners.
- `sensors/chirpstack/adr_plugins/default_dr2_cap.js` preserves ChirpStack v4.19 default ADR
  behavior while clamping the selected profile's output to DR2.
- `sensors/inventory/apogee_uv_contract.py` owns the current Apogee device identities and
  canonical ChirpStack telemetry field shared by runtime auditing and historical replay.
- `sensors/chirpstack/client.py` owns authenticated settings plus shared application, device,
  tenant, queue, and event transport construction.
- `sensors/chirpstack/integrations/application_integrations.py` owns authenticated tenant
  application and integration-kind traversal, filtered InfluxDB and HTTP detail inventories,
  and all integration mutation requests. Runtime probes, audits, backfills, and synchronizers
  import this direct owner without generic-client compatibility exports.
- `sensors/chirpstack/integrations/application_integration_command.py` owns the synchronizers'
  shared dry-run arguments, fresh command-specific parser construction, authenticated client
  construction, handled operator errors, and canonical JSON reporting. Exact secret lookup uses
  the repository-wide `common.config.environment` owner. Both protocol commands bind their
  parser and synchronization policy directly to this lifecycle without local command wrappers.
- `sensors/chirpstack/integrations/sync_influxdb_integration_token.py` owns preflighted,
  all-application InfluxDB v2 token replacement, post-apply authentication checks, and rollback
  policy.
- `sensors/chirpstack/integrations/sync_postgres_http_integration.py` owns HTTPS preflight,
  desired JSON integration construction, exact post-apply reread policy, and rollback without
  serializing the dedicated Bearer token.
- `sensors/chirpstack/local_archive/` owns the native integration configuration patch, exact
  application MQTT envelopes, opaque gateway receipts, local archive schema, durable delivery
  ledger, timestamp-safe sink payloads over repository-wide value-preserving finite-number
  validation, disabled-by-default installation, guarded delivery-owner cutover and rollback,
  continuous replay service, hardened Compose overlay, separate receipt, delivery-ledger, and
  integration persistence repositories, direct external sink adapters, shared schema, delivery
  and installation contracts, a reusable installation runtime, and the rollback-capable Mac
  Studio installer.
- `sensors/chirpstack/deploy_local_archive.sh` copies the archive runtime bundle and its direct
  shared JSON/numeric/time dependencies to the Mac Studio, runs the guarded installer, and
  retrieves its credential-free rollout report.
- `ingestion.sensors` owns authenticated live event normalization and persistence, bounded
  replay-safe Influx reconstruction, independent source-count resume checks, and the additive
  `chirpstack` Postgres schema.
- `sensors/influxdb/line_protocol.py` owns measurement/tag escaping, ordered tag rendering, and
  typed scalar-field rendering shared by the ATMOS gap backfill, fleet backfill, PurpleAir
  sink, Dragino numeric rebuild, and primary-replica replay commands. Its complete record
  renderer sorts tags and fields for PurpleAir and archive payloads without converting
  timestamps.
- `sensors/replay/atmos41/payload_plan.py` owns the bounded ATMOS source contract,
  timestamp-parity admission, typed payload rendering, exclusions, and credential-free report
  schema. `sensors/replay/atmos41/backfill_influx.py` retains live ThingsBoard and ChirpStack
  discovery, guarded Influx writes, report persistence, and CLI diagnostics.
- `sensors/transport/http_transport.py` owns shared request construction and response opening
  plus environmental decoding and complete success/HTTP-error response capture.
  `sensors/influxdb/write_transport.py` retains InfluxDB token authentication and line/payload
  media-type policy for ChirpStack token probes, ATMOS/fleet/Dragino recovery, primary-replica
  replay, and PurpleAir collection. Each caller retains its exact endpoint, precision,
  batching, timeout, accepted-status policy, and report schema.
- `sensors/influxdb/query_transport.py` owns token-authenticated JSON-dialect Flux policy and
  streaming unannotated CSV decoding over the canonical dashboard request executor for fleet
  reconciliation and primary-replica replay. Each caller retains its query, timeout, row
  interpretation, and recovery policy.
- `sensors/thingsboard/ts_kv.py` owns the typed ThingsBoard value columns, their row decode,
  and the telemetry key-ID lookups, including `packet_key_ids` for the fleet backfill. Its
  `integer_value` uses `common.values.numeric_values` for finite exact-integer normalization.
  `sensors/replay/fleet/packets.py` owns packet-correlation field validation and complete
  source-packet projection over that decode.
- `sensors/replay/fleet/planning.py` owns safe frame-counter timestamp correlation and
  missing-point selection. `sensors/replay/fleet/serialization.py` owns canonical field typing,
  tags, and Influx line rendering over the same exact-integer primitive. All three remain free
  of live service dependencies.
- `sensors/replay/fleet/sources.py` owns ChirpStack target discovery, ThingsBoard identity
  matching, and bounded typed source reads.
- `sensors/replay/fleet/influx.py` owns canonical frame/payload presence queries,
  counter-reset-aware frame-index merging, bounded writes, and shared direct-recovery defaults.
- `sensors/replay/fleet/contracts.py` owns immutable execution settings plus timestamp-window
  and replay admission. `sensors/replay/fleet/execution.py` owns the ThingsBoard connection
  lifecycle, target/source orchestration, planning, optional writes, exact identity
  verification, and credential-free report assembly over its private typed execution plan. It
  reuses `common.values.summary_values` for deterministic counts.
  `sensors/replay/fleet/backfill_thingsboard.py` retains only CLI defaults and arguments,
  environment credentials, report persistence, and diagnostics.
- `sensors/replay/thingsboard_database.py` owns the five `--tb-*` options of both replay
  commands, with the read-replica defaults, and the ThingsBoard connection with its 20-second
  connect limit. The settings name the database, and each command reads the password from the
  variable that `--tb-password-env` names.
- `sensors/replay/dragino_numeric/schema.py` owns the numeric field names shared by source
  selection, packet planning, and fleet serialization.
- `sensors/replay/dragino_numeric/planning.py` owns numeric value validation, frame-correlated
  timestamp admission, and typed packet-line planning without live service dependencies.
  `sensors/replay/dragino_numeric/sources.py` owns numeric key lookup and merged server-side
  ThingsBoard cursors.
- `sensors/replay/dragino_numeric/materialization.py` owns read-only eight-device discovery,
  concurrent target materialization, gzip assembly, count invariants, artifact hashing, and
  credential-free reporting.
- `sensors/replay/dragino_numeric/mutation.py` owns applied-state and artifact-hash admission,
  exact primary/standby measurement deletion, primary artifact writes, and repaired
  direct-replication replay. `sensors/replay/dragino_numeric/rebuild_history.py` only parses
  and dispatches the three public modes.
- [em500-co2-1-history-proof.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-1-history-proof.json)
  preserves the redacted, correlated original transmission and confirmed no-data repeat
  evidence.
- [milesight-fleet-history-proof.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-fleet-history-proof.json)
  preserves all nine confirmed point and bounded-range no-data results.
- [milesight-reliability-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/milesight-reliability-rollout.json)
  preserves all nine correlated setting responses, the isolated unit-5 profile assignment, and
  effective DR2 readback.
- [em500-co2-status-readback.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-status-readback.json)
  preserves all eight correlated status exchanges and the negative calibration-configuration
  readback.
- [em500-co2-rf-pilot-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-rf-pilot-audit.json)
  preserves the current matched-window and available-span frame-counter comparison.
- [em500-co2-dr2-profile-reconciliation.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-dr2-profile-reconciliation.json),
  `em500-co2-dr2-extension-apply.json`, `em500-co2-dr2-extension-runtime.json`, and
  `em500-co2-dr2-extension-rf-audit.json` preserve the reconciled profile, exact assignments,
  correlated DR2 boundaries, and independent 24-hour extension windows.
- [em500-co2-history-integrity.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-history-integrity.json)
  and
  [em500-co2-local-history-verification.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/em500-co2-local-history-verification.json)
  preserve the retained ThingsBoard parity audit and recent exact-value device-storage proof.
- [dragino-datalog-rollout.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/dragino-datalog-rollout.json)
  preserves the confirmed Dragino setting evidence, status responses, `PNACKMD=1` behavior
  change, empty queues, frame-counter-aware 1,200-second cadence, and ThingsBoard delivery
  boundary.
- [postgres-sensor-backfill.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/postgres-sensor-backfill.json)
  and `postgres-sensor-rollout.json` preserve the exact Influx/Postgres identity count,
  decoded- payload boundary, overlap merge, all-application HTTP integration, immutable
  deployment, and credential-free live verification.
- [sensor-delivery-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/sensor-delivery-audit.json)
  correlates all 27 configured devices with current ChirpStack and ThingsBoard timestamps
  (under one second apart for the 25 active devices) and records the InfluxDB v2 authorization
  failure without retaining credentials.
- [lorawan-fleet-rf-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/lorawan-fleet-rf-audit.json)
  preserves the current 72-hour counter-loss, RSSI/SNR, DR, profile/ADR, gateway-frequency,
  power-observability, and broad-interference assessment across all 27 registered devices.
- [influxdb-token-creation-attempt.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influxdb-token-creation-attempt.json)
  records the failed least-privilege authorization attempt and proves that no token or
  application mutation occurred.
- [influxdb-token-recovery.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/influxdb-token-recovery.json),
  `influxdb-live-recovery.json`, and `atmos41-influx-auth-gap.json` preserve the redacted
  write/read proof, all-application rotation, fresh cross-sink correlations, and bounded
  no-replay decision for the authentication gap.
- [chirpstack-upgrade.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/evidence/chirpstack-upgrade.json)
  preserves the credential-free version, runtime-owner, backup, and post-upgrade health result.
- `tests/sensors/chirpstack/test_history_recovery.py` protects query byte order, timestamp
  handling, decoding, raw-report authority, deduplication, and settings precedence.

Vendor references:

- [Milesight data retransmission](https://support.milesight-iot.com/support/solutions/articles/73000592638-how-to-use-data-retransmission-function-on-milesight-sensors)
- [Milesight EM500 communication protocol](https://resource.milesight.com/milesight/iot/document/em500-series-communication-protocol-en.pdf)
- [Milesight Rejoin Mode](https://support.milesight-iot.com/support/solutions/articles/73000611650)
- [ChirpStack ADR](https://www.chirpstack.io/docs/chirpstack/features/adaptive-data-rate.html)
- [ChirpStack changelog](https://www.chirpstack.io/docs/chirpstack/changelog.html)
- [Docker Desktop Mac permissions](https://docs.docker.com/desktop/setup/install/mac-permission-requirements/)
- [Apple automatic login](https://support.apple.com/en-us/102316)
- [Dragino SDI-12-LS datalog](https://wiki.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/sdi-12-lb/)
- [Dragino SE01-LS datalog](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se01-lb/)
- [Dragino SE0X-LS guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se0x-lb/)
- [Dragino common downlink commands](https://wiki.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/)
- [SenseCAP S210X guide](https://files.seeedstudio.com/products/SenseCAP/S210X/SenseCAP%20S210X%20LoRaWAN%20Sensor%20User%20Guide.pdf)
- [SenseCAP S210X decoder](https://github.com/Seeed-Solution/SenseCAP-Decoder/blob/main/S210X/TTN/SenseCAP_S210X_TTN_Decoder.js)

### ThingsBoard storage visibility

Archive replay verifies device identity and every source value at its original timestamp. After
ThingsBoard accepts telemetry, replay allows up to two seconds for storage visibility. Each
storage read uses the remaining wait as its timeout. Identity checks keep their existing
bounds. The wait does not repeat the telemetry POST. Missing values still fail delivery and
retain the original event for retry. Packet-counter and exact-text checks remain unchanged.

A successful delayed check writes a small log record with its poll count and elapsed time. The
record contains no credential, device identity, or source payload. Existing verified events
retain the read-only path. See the
[October 12 recovery](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/alert-reconciliation-2026-10-12.md).
