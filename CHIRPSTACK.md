# ChirpStack

IHV uses ChirpStack as the LoRaWAN network and application layer between field devices and
three application integrations: ThingsBoard, InfluxDB v2, and the server-owned global MQTT
integration. The repository does not store credentials. Local operator commands read
`CHIRPSTACK_API_URL`, `CHIRPSTACK_API_KEY`, and `CHIRPSTACK_TENANT_ID` from `.env`, with
process environment values taking precedence.

The Python client is installed through unbounded `chirpstack-api` in `requirements.txt`; the
repository does not impose extra lower bounds on its generated-stub runtime dependencies.

## Server Deployment

The live server runs ChirpStack Docker Compose on `ihv-mac-studio.localdomain`. On 2026-08-04,
the main service was upgraded from ChirpStack 4.13.0 to 4.19.0 and its schema migration
completed successfully. All seven containers, Docker Desktop, the Docker socket and disk, the
Compose checkout, and every bind mount now run under the admin account `ihv`; none of the live
container paths depend on `johngraham`. The main image is pinned to
`chirpstack/chirpstack:4.19.0`; related major-version image pins were left unchanged.

Docker Desktop has `AutoStart=true`, the Compose services retain `unless-stopped`, and macOS
automatic login is configured for `ihv`. FileVault is off, as macOS requires for automatic
login. This deliberately weakens physical-login security; the configuration has been read back
but has not been reboot-tested. The migrated rollback bundle is owned by `ihv` at
`/Users/ihv/chirpstack-backups/20260804T025600Z`, with mode `0700` on its directories and
`0600` on its files. The previous 4.13.0 image remains locally tagged for rollback. See
`dashboard/chirpstack/reconciliation/chirpstack-upgrade.json` for credential-free verification
details.

## Live Fleet

The tenant contained 27 registered devices on 2026-08-03. Twenty-five were actively uplinking;
`EM300-DI` was silent and the prototype seismic sensor had never joined. The migrated
ChirpStack database says EM300-DI was last seen on 2025-12-20, but that value is not the outage
boundary: ThingsBoard retained 5,770 newer frame-counter rows through
`2026-07-31T18:36:15.588Z`.

| Application or family          | Devices | Current state                                                            | Stored-history recovery                                                                                                                                  |
| ------------------------------ | ------: | ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Milesight EM500-CO2            |       8 | Active at an observed ten-minute cadence; firmware reports v1.7 or v1.17 | Data Storage, Data Retransmission, and Rejoin Mode are enabled; earlier confirmed point and 20-minute range probes returned documented no-data responses |
| Milesight EM500-PP             |       1 | Active; firmware version is not in current telemetry                     | Data Storage, Data Retransmission, and Rejoin Mode are enabled; earlier confirmed point and range probes returned documented no-data responses           |
| Dragino SDI-12-LS              |       6 | Active; units 1–3 report 1.2.0, units 4–6 report 1.3.2                   | Units 4–6 have synchronized datalog and `PNACKMD=1` enabled and behaviorally verified; units 1–3 are below the documented firmware 1.3.0 minimum         |
| Dragino SE01-LS                |       4 | Active; all report 1.3.2                                                 | All four have synchronized datalog and `PNACKMD=1` enabled and behaviorally verified; the current codec still does not preserve replay timestamps        |
| Dragino SE0X-LS                |       4 | Active; all report 1.0.0                                                 | No datalog or history-query contract is documented for the deployed family                                                                               |
| SenseCAP S2103                 |       2 | Active                                                                   | Storage cannot be claimed: the guide's offline `0x7f` examples are S2107-specific, while S210X downlinks document only interval changes and reboot       |
| Milesight EM300-DI             |       1 | Silent since 2026-07-31; field recovery required                         | Class A; do not leave a latent downlink while it is silent. Inspect with ToolBox/NFC and enable future-outage storage after restoring power/join state   |
| RAK WisBlock seismic prototype |       1 | Never seen                                                               | No source telemetry exists to recover                                                                                                                    |

The sixth SDI-12 device is the Apogee UV profile. Its status response confirmed firmware 1.3.2,
and its datalog settings passed the same live verification as units 4–5.

## EM300-DI Recovery

Run the read-only, credential-redacted audit with:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.audit_em300_di
```

The 2026-08-04 result is retained in `dashboard/chirpstack/reconciliation/em300-di-audit.json`.
The server contract is ready: the device is enabled, its US915 LoRaWAN 1.0.3 profile supports
OTAA, its keys exist, its ThingsBoard token is unique across all 27 devices, its queue is
empty, and its application has the expected InfluxDB, MQTT, and ThingsBoard integrations. The
final ThingsBoard uplink at `2026-07-31T18:36:15.588Z` decoded frame counter 117, 77% battery,
DR2, -117 dBm RSSI, and -4.25 dB SNR. ThingsBoard delivery was therefore working through the
final uplink. The InfluxDB HTTP 401 is the same invalid shared-token failure affecting all 11
applications, not an EM300-specific mapping defect.

EM300-DI is fixed as LoRaWAN Class A, so it can receive a network downlink only after it sends
an uplink and opens its receive windows. Do not queue a reboot command on a silent node, and do
not factory-reset it. At the device, quick-press the internal button to check whether the LED
lights; if it is off, hold for more than three seconds to power on. Read the device with
Milesight ToolBox over NFC, verify OTAA, JoinEUI `24E124C0002A0001`, the deployed US915
channels, and the ten-minute reporting interval. Enable Rejoin Mode, Data Storage, and Data
Retransmission, write and reread the settings, then power-cycle without factory reset. If it
remains silent, inspect its siting and obstacles and replace the ER18505 battery. The official
[EM300-DI guide](https://resource.milesight.com/milesight/iot/document/em300-di-user-guide-en.pdf)
documents the Class A, NFC, power-button, storage, retransmission, and rejoin contracts.

Recovery is complete only after ChirpStack records a newer join or uplink for DevEUI
`24e124136f206762`, ThingsBoard records that same timestamp with decoded EM300-DI values, and
the queue remains empty. InfluxDB must be verified separately after the shared integration
token accepts an empty write with HTTP 204.

## Apogee SU-221 UV-A

The deployed SU-221 is `SDI-12-LS-US915-6`, DevEUI `a8404117585fd05d`, on the isolated
`SDI-12-LS-Apogee` profile. The vineyard reference manual is
`IHV_UPLOAD/sensor reference/Apogee UV sensor/SU-221-SS.pdf` in the `ihv-cenic` S3 bucket. The
current [Apogee SU-221 manual](https://www.apogeeinstruments.com/content/SU-221-SS.pdf) defines
the default `M`/`M0` result as UV-A energy flux in W/m² and places the one-character SDI-12
address before the signed measurement response.

The Dragino uplink prepends two non-text control bytes before that response. The original
profile-local branch incorrectly inspected byte 3 as if it were the address, so it never
emitted its attempted UV field. The corrected codec filters those control bytes, preserves
`data_sum`, removes the one-character SDI-12 address, and emits one canonical
`uv_a_irradiance_w_m2` number. Small negative nighttime readings remain unmodified; a malformed
response omits the canonical field instead of inventing zero.

Run `PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.sync_apogee_uv_codec` for the
guarded dry-run. A live apply additionally requires `--apply`, `--snapshot`, and `--report`; it
refuses unexpected profile assignments or a non-empty downlink queue, tests retained positive
and negative payloads in JavaScript, and rolls back a failed readback. Run
`PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.audit_apogee_uv` to correlate the newest
ChirpStack object with ThingsBoard. ThingsBoard stores the value as
`data_uv_a_irradiance_w_m2`; ChirpStack's InfluxDB integration maps it to
`device_frmpayload_data_uv_a_irradiance_w_m2`. Current InfluxDB delivery remains independently
blocked until the shared application token probe returns HTTP 204.

ThingsBoard retained 150,239 raw rows from `2026-05-28T21:08:49.769Z` through the live codec
repair. The missing-only replay wrote 150,210 canonical values at their exact raw timestamps;
one post-repair value already existed, and a complete reread found zero remaining decodable
rows. The 28 omitted rows are address-only `0<cr><lf>` service responses, not measurements. Run
`PYTHONPATH=. .venv/bin/python -m dashboard.thingsboard.backfill_apogee_uv` to preview the same
idempotent plan; apply mode requires `--apply --report PATH` and persists per-chunk
checkpoints.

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
`1d075de3-c56c-4ad7-a102-7486bb2224c9` occurred at `00:15:59.276239634Z`; the device returned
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
evidence is retained in
`dashboard/chirpstack/reconciliation/milesight-fleet-history-proof.json`.

On 2026-08-04, all nine active EM500 devices received confirmed enable commands for Data
Storage and Data Retransmission and returned the exact device-side responses `fe6801` and
`fe6901`. They also acknowledged Rejoin Mode with the documented legacy success response
`7e850600007e`. Each command has a correlated gateway transmission, confirmed device ACK, exact
application response, and empty final queue. No fresh ChirpStack join event or frame-counter
reset followed the Rejoin Mode reply, so this proves the device accepted the setting but does
not claim that an immediate OTAA rejoin occurred. This protects future outages; it cannot
retroactively create May/June records. Redacted evidence is retained in
`dashboard/chirpstack/reconciliation/milesight-reliability-rollout.json`.

A separate live status readback tested whether the deployed EM500-CO2 firmware exposes its
current CO2 calibration configuration. All eight confirmed `ff28ff` requests have correlated
gateway transmissions, device acknowledgements, application responses, and empty final queues,
but every response contains only current measurements. None contains the manual calibration or
seven-day automatic background-calibration setting. The current calibration state is therefore
not readable OTA through this deployed protocol. Verify it physically with Milesight ToolBox
over NFC/USB, or deliberately write a known setting OTA after operator approval; writing a new
setting affects subsequent measurements and does not rewrite retained ThingsBoard values. Units
2 and 8 needed approximately 35 and 21 minutes respectively to complete even this small
confirmed exchange, which is additional weak-link evidence. The correlated negative readback is
retained in `dashboard/chirpstack/reconciliation/em500-co2-status-readback.json`.

The retained ThingsBoard measurement audit found 181,113 EM500-CO2 observation timestamps
across all eight devices. At every timestamp, CO2, pressure, temperature, and humidity have
exact timestamp-set parity; there are zero partial bundles and zero duplicate timestamps per
key. All eight also have current `data_history_enable=enable` and
`data_retransmit_enable=enable` echoes. A bounded device-local history query then returned a
recent `20ce` record with identical values for each unit; the embedded device clocks were
approximately 20-24 seconds ahead of ThingsBoard arrival timestamps. These checks prove the
integrity of data ThingsBoard retained and current post-enable device storage. They do not
restore packets lost over RF, the known sitewide gaps, or records from before storage was
enabled. Evidence is retained in
`dashboard/chirpstack/reconciliation/em500-co2-history-integrity.json` and
`dashboard/chirpstack/reconciliation/em500-co2-local-history-verification.json`.

The same future-outage protection was applied where Dragino documents it. SDI-12 units 4–6 and
all four SE01 units received confirmed `SYNCMOD=1`, status activation, and `PNACKMD=1`
commands. Every node returned a status packet, acknowledged all three commands, switched from
unconfirmed to confirmed data uplinks after `PNACKMD=1`, and ended with an empty queue. This is
behavioral readback of the otherwise write-only setting. SDI-12 units 1–3 were not given the
datalog commands because their firmware 1.2.0 is below the documented 1.3.0 minimum. All 14
active Dragino nodes received the documented 1,200-second timer command. Thirteen acknowledged
it at the first natural uplink roughly 20 minutes later. `SE0X-LS-2`'s first slot was lost over
RF; its next uplink arrived after two slots with `f_cnt` advancing by two, proving a missed
20-minute uplink rather than a 40-minute setting. Its timer is therefore verified behaviorally
rather than by a positive device ACK. All 14 queues are empty and ThingsBoard received the
correlated timer-boundary uplinks within 0.190 seconds of ChirpStack. No `0x31` history request
was sent. Correlated evidence is retained in
`dashboard/chirpstack/reconciliation/dragino-datalog-rollout.json`.

## EM500 Radio Reliability

The apparent 20-60 minute arrival gaps are missing ten-minute uplinks, not longer configured
report intervals. In a 12-hour ThingsBoard audit, every gap advanced the LoRaWAN frame counter
by exactly the number of absent ten-minute slots. Units 1 and 4 lost none; units 2, 3, 5, 6, 7,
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
misleading supported-rate override was then removed; that field is inherited unchanged from the
shared profile, leaving the selected ADR algorithm as the sole DR2 constraint. At
`2026-08-04T04:19:07.843Z`, ThingsBoard read back unit 5's frame-counter 3789 uplink at DR2,
correlated with ChirpStack's LinkADRReq acknowledgement. Use that timestamp as the start of the
24-hour comparison window. Its completed matched result improved from 25 missing uplinks out of
a 147-uplink counter span at DR3 (17.01%) to 13 out of 149 at DR2 (8.72%). Across the full
38.4-hour DR2 span it lost 20 of 235 (8.51%). Median RSSI stayed at -111 dBm while SNR moved
from -1.2 to -2.0 dB, so the improvement comes from DR2 link budget rather than a better
physical path. The reproducible result is retained in
`dashboard/chirpstack/reconciliation/em500-co2-rf-pilot-audit.json`.

That completed gate authorized the weak-node extension. Before assigning another device, the
guarded command transactionally synchronized the isolated profile with the current shared
measurement map, adding the five `history_1_*` declarations and generalizing its description.
Exact readback passed and unit 5's assignment did not change. A second clean preflight then
assigned the same profile only to units 6 and 8 at `2026-08-05T18:39:49Z`; every Milesight
queue remained empty. Unit 8's frame 4038 reached ChirpStack at DR2 at `18:50:06.011Z` and
ThingsBoard 59 ms later. Unit 6's frame 4038 reached ChirpStack at DR2 at `18:52:39.036Z` and
ThingsBoard 75 ms later. Their independent 24-hour windows therefore begin at the ThingsBoard
timestamps `18:50:06.070Z` and `18:52:39.112Z`; do not evaluate them before those times on
2026-08-06. A higher region-wide ADR installation margin remains a less surgical option because
it affects every device. A nearer or better-sited second gateway is still the strongest
physical fix.

The plugin is version-coupled by design. On every ChirpStack upgrade, diff it against that
release's upstream default ADR implementation and re-run its execution tests before starting
the upgraded service; the only intentional behavioral difference is the DR2 ceiling.

ChirpStack's tenant gRPC event stream replayed a bounded recent event window, which was enough
to recover correlated range responses after the first concurrent capture saturated. It is not a
durable archive and retained nothing from the May/June outages. Those old gaps can only be
reconstructed from storage enabled on the device before the outage, or from an operator export
of the original ChirpStack/MQTT integration archive. Skipped frame counters alone never contain
the missing payload or its observation timestamp.

## Safe Milesight Workflow

The committed command is dry-run only unless `--enqueue` is explicit. Always begin with one
time point on one idle device:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.probe_milesight_history \
  --dev-eui 24e124126f015410 \
  --family em500-co2 \
  --at 2026-08-01T12:00:00Z
```

After confirming device-side storage support, capture a real response into an ignored report:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.probe_milesight_history \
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
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.probe_milesight_history \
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
when delivery proof is required; the report records matching gateway `txack` and device `ack`
events without treating a gateway transmission as device receipt.

Plan a ThingsBoard replay before applying it:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.reconcile_milesight_history \
  --probe-report tmp/em500-co2-1-history.json \
  --family em500-co2 \
  --device-name EM500-CO2-915M-1 \
  --output tmp/em500-co2-1-reconciliation.json
```

Review the source and planned record counts, then repeat with `--apply`. The reconciler
re-decodes only raw `20ce` payloads, preserves each embedded device timestamp, writes only
missing key/timestamp pairs, rejects conflicting duplicate values, and verifies that the
post-write missing set is empty. This prevents recovered observations from being logged at the
replay time or duplicating existing live data.

The reliability command is also dry-run-first. It operates only on the exact nine-device
allowlist, refuses non-empty queues, and verifies confirmed delivery plus the expected
device-side application reply before reporting success:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.milesight_reliability data-storage
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.milesight_reliability data-storage \
  --apply --report tmp/data-storage-applied.json
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.milesight_reliability dr2-pilot
```

Use `--target` to retry one named device without touching the rest of the fleet. The DR pilot
requires the registered `default_dr2_cap` algorithm, creates or transactionally reconciles a
dedicated profile, and rolls the profile or assignment back if post-update verification fails.
Only the pre-approved weak-link candidates, units 5, 6, and 8, are accepted. Preview selected
targets together before applying them:

```bash
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.milesight_reliability dr2-pilot \
  --target EM500-CO2-915M-6 --target EM500-CO2-915M-8
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.audit_em500_dr2_extension \
  --not-before 2026-08-05T18:39:49.404868Z \
  --report dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-runtime.json
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.audit_em500_rf \
  --extension-proof dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-runtime.json \
  --output dashboard/chirpstack/reconciliation/em500-co2-dr2-extension-rf-audit.json
```

InfluxDB reconciliation remains intentionally disabled until the rotated ChirpStack integration
credential is repaired and a fresh-write contract is verified. All 11 applications use the
InfluxDB v2 integration contract, whose write token is independent of the operator login. Never
copy an operator password into the integrations as a guess.

When the replacement bucket-write token is available, provide it only through the dedicated
environment variable. First run the credential preflight, then apply the same validated change
across all applications:

```bash
export CHIRPSTACK_INFLUXDB_TOKEN='use-the-team-secret-store-value'
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.sync_influxdb_integration_token
PYTHONPATH=. .venv/bin/python -m dashboard.chirpstack.sync_influxdb_integration_token --apply
unset CHIRPSTACK_INFLUXDB_TOKEN
```

The command never prints the token. It requires HTTP 204 from an authenticated empty-body v2
write request on each unique endpoint/organization/bucket contract before mutation, changes
only the token field, rolls back already-updated applications if a later gRPC update fails, and
re-reads and probes every integration after apply.

The current password-backed operator session cannot mint that token. On 2026-08-04 it resolved
the exact `ihv` bucket and listed the authorization surface, but the least-privilege
`POST /api/v2/authorizations` request returned HTTP 401 before creating anything. No ChirpStack
application changed. Token creation requires an operator token or a user session with both
`write-authorizations` and `write-user`; the requested token itself needs only one write
permission scoped to the `ihv` bucket.

## Dragino and SenseCAP Guardrails

Do not send Dragino `0x31` range requests yet. The pure builder in
`dashboard/chirpstack/history_recovery.py` is covered against the vendor byte format, but the
deployed SDI-12 and SE01 codecs do not map FPort 3 records back to their ordinary typed
ThingsBoard keys with their embedded timestamps. Future storage is now enabled and behaviorally
verified on SDI-12 units 4–6 and SE01 units 1–4, but automatic replay after an outage could
still be timestamped as a new arrival. Bulk retransmission before the codec boundary is fixed
could create misdecoded, duplicated, or incorrectly timed data.

Do not prompt SenseCAP S2103 devices for history. The current S210X guide's `0x7f`
offline-packet examples are scoped to S2107, and its LoRaWAN downlink section documents only
interval changes and reboot. The current official S210X decoder also has no `0x7f` branch.
There is therefore no documented S2103 storage setting, readback, or replay contract to enable
or verify.

ChirpStack 4.19 evaluates JavaScript codecs in strict mode. The live SE0X codec previously
assigned `type`, `i`, `j`, and `k` without declarations and failed with `ReferenceError`. The
compatibility command added declarations without changing decoded output on a retained raw
sample, applied the patch, and re-read it from the server. A fresh strict-mode audit now passes
for all seven active profile codecs. This fixes normal SE0X decoding after the upgrade; it does
not add an undocumented SE0X history protocol.

## Code Map

- `dashboard/chirpstack/client.py` owns authenticated tenant, queue, downlink, and bounded live
  event operations.
- `dashboard/chirpstack/device_management.py` owns complete ChirpStack device/profile gRPC
  reads and writes without embedding fleet-specific target or mutation policy.
- `dashboard/chirpstack/device_event_capture.py` owns object-shaped event parsing, fail-closed
  freshness checks, validated base64 decoding, and exact queue-item delivery correlation for
  every maintained live Milesight command.
- `dashboard/chirpstack/history_recovery.py` owns pure vendor query encoding, Milesight history
  decoding, and timestamp-idempotent ThingsBoard planning.
- `dashboard/chirpstack/milesight_history_probe_capture.py` owns retained-uplink rejection,
  history-response decoding, and terminal capture state on top of the shared event boundary.
- `dashboard/chirpstack/probe_milesight_history.py` owns the dry-run command plus guarded
  queue, enqueue, stream-lifecycle, and report-output orchestration for one device.
- `dashboard/chirpstack/reconcile_milesight_history.py` owns dry-run-first ThingsBoard replay
  and verification.
- `dashboard/chirpstack/milesight_status_probe_capture.py` owns the pure, resumable status
  event-to-report state machine and distinguishes measurement-only replies from actual
  calibration-configuration evidence.
- `dashboard/chirpstack/probe_em500_status.py` owns guarded queue mutation, bounded stream
  lifecycle, fleet concurrency, resume orchestration, and report output for status readback.
- `dashboard/chirpstack/audit_em500_rf.py` owns reproducible matched-window and available-span
  frame-counter comparisons around the unit-5 boundary and the independent unit-6/unit-8 DR2
  boundaries.
- `dashboard/chirpstack/audit_em500_dr2_extension.py` correlates each new ChirpStack DR2 frame
  with its exact ThingsBoard timestamp and establishes the per-device 24-hour evaluation gate.
- `dashboard/chirpstack/audit_em500_history_integrity.py` owns full-retention, four-measurement
  timestamp parity and setting-echo verification in ThingsBoard.
- `dashboard/chirpstack/verify_em500_local_history.py` owns bounded recent device-local history
  readback and exact-value comparison with retained ThingsBoard observations.
- `dashboard/chirpstack/milesight_dr2_pilot_planning.py` owns read-only fleet discovery, the
  isolated profile contract, weak-node allowlisting, queue preflight, and the stable report
  plan.
- `dashboard/chirpstack/milesight_dr2_pilot_execution.py` owns profile creation or
  transactional reconciliation, selected-device assignment, complete persisted-state
  verification, and partial-mutation rollback.
- `dashboard/chirpstack/milesight_reliability_features.py` owns the exact active fleet,
  documented setting payloads, concurrent confirmed delivery, and queue-correlated evidence.
- `dashboard/chirpstack/milesight_reliability.py` is the thin package command that selects
  targets and composes the direct manager with one policy owner.
- `dashboard/chirpstack/adr_plugins/default_dr2_cap.js` preserves ChirpStack v4.19 default ADR
  behavior while clamping the selected profile's output to DR2.
- `dashboard/chirpstack/se0x_codec_compatibility.py` owns the strict-JavaScript SE0X codec
  preflight and narrowly scoped declaration patch.
- `dashboard/chirpstack/sync_influxdb_integration_token.py` owns preflighted, all-application
  InfluxDB v2 token synchronization and post-apply authentication checks.
- `dashboard/chirpstack/reconciliation/em500-co2-1-history-proof.json` preserves the redacted,
  correlated original transmission and confirmed no-data repeat evidence.
- `dashboard/chirpstack/reconciliation/milesight-fleet-history-proof.json` preserves all nine
  confirmed point and bounded-range no-data results.
- `dashboard/chirpstack/reconciliation/milesight-reliability-rollout.json` preserves all nine
  correlated setting responses, the isolated unit-5 profile assignment, and effective DR2
  readback.
- `dashboard/chirpstack/reconciliation/em500-co2-status-readback.json` preserves all eight
  correlated status exchanges and the negative calibration-configuration readback.
- `dashboard/chirpstack/reconciliation/em500-co2-rf-pilot-audit.json` preserves the current
  matched-window and available-span frame-counter comparison.
- `dashboard/chirpstack/reconciliation/em500-co2-dr2-profile-reconciliation.json`,
  `em500-co2-dr2-extension-apply.json`, `em500-co2-dr2-extension-runtime.json`, and
  `em500-co2-dr2-extension-rf-audit.json` preserve the reconciled profile, exact assignments,
  correlated DR2 boundaries, and independent 24-hour extension windows.
- `dashboard/chirpstack/reconciliation/em500-co2-history-integrity.json` and
  `dashboard/chirpstack/reconciliation/em500-co2-local-history-verification.json` preserve the
  retained ThingsBoard parity audit and recent exact-value device-storage proof.
- `dashboard/chirpstack/reconciliation/dragino-datalog-rollout.json` preserves the confirmed
  Dragino setting evidence, status responses, `PNACKMD=1` behavior change, empty queues,
  frame-counter-aware 1,200-second cadence, and ThingsBoard delivery boundary.
- `dashboard/chirpstack/reconciliation/sensor-delivery-audit.json` correlates all 27 configured
  devices with current ChirpStack and ThingsBoard timestamps (under one second apart for the 25
  active devices) and records the InfluxDB v2 authorization failure without retaining
  credentials.
- `dashboard/chirpstack/reconciliation/influxdb-token-creation-attempt.json` records the failed
  least-privilege authorization attempt and proves that no token or application mutation
  occurred.
- `dashboard/chirpstack/reconciliation/chirpstack-upgrade.json` preserves the credential-free
  version, runtime-owner, backup, and post-upgrade health result.
- `tests/test_chirpstack_history_recovery.py` protects query byte order, timestamp handling,
  decoding, raw-report authority, deduplication, and settings precedence.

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
