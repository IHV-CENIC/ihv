# Dragino history disposition: October 11

## Result

The bounded history check closes with candidate-only data. No independent sample-time and
event-identity proof admits canonical replay. The four configured SE01 devices have natural
post-rollout frames that pass current-codec readback. No SDI-12 FPort 3 frame is retained for
units 4 through 6. Their natural-history validation remains unqualified until a real frame
exists. Do not poll for that frame or issue `0x31` requests.

All 40 existing candidate records match every field in ThingsBoard and InfluxDB. Both stores
retain `sample_time_proven=false`. Their 18 original source envelopes remain in the archive.
Every envelope hash, raw-entry hash, device, port, and arrival time matches the candidate plan.
The original plan and its 1,240 held entries remain unchanged. This check writes neither new
candidates nor canonical telemetry.

## Natural frame readback

One read-only archive snapshot finds 1,482 SE01 FPort 3 frames. The device counts are 339, 300,
628, and 215 for units 1 through 4. The same query finds zero frames for the three configured
SDI-12 nodes. The capture records its observation time and source snapshot.

The latest natural frame from each SE01 device and one separate multi-entry frame pass.
Together they contain six history entries. Raw MQTT envelope hashes match the archive. The
current live codec matches both the pure decoder and each archived decoded object. The codec
preserves each embedded timestamp and emits no top-level sensor values.

All six embedded times follow archive arrival by 659,594 through 1,211,584 milliseconds. These
device timestamps cannot establish the physical sample time. Matching decoded values also
cannot establish event identity. The clock-based estimates remain provenance within candidate
records.

Seven live device assignments match their expected profiles. All three profile scripts remain
unchanged across the check. The deployed replay renderer matches its maintained source hash.
Inside that running container, both sink renderers withhold sensor values from all five frames.
ThingsBoard output contains only uplink metadata. Influx output contains only `device_uplink`.
The check invokes neither sink writes nor device commands.

## Separate delivery limit

The five sampled events have fifteen delivery-ledger rows. InfluxDB and PostgreSQL HTTP each
show five delivered rows. ThingsBoard shows five pending rows with zero attempts, no last
attempt, and no HTTP error. Pending state does not prove delivery or identify an outage cause.
The initial observer incorrectly requires every row to be delivered. The corrected observer
preserves actual ledger state without changing the renderer acceptance conditions.

This history check does not qualify complete ingestion health. The existing Map and ThingsBoard
production-recovery task retains the requirement to verify these deliveries. Candidate
retention passes independently through direct reads of both stores. No service, worker,
database permission, route, codec, or credential changes.

## Validation and evidence

The first core-profile read uses a restricted replay credential and fails before archive
capture with `InsufficientPrivilege`. The corrected read uses the existing local database
administrator through a read-only PostgreSQL session. It changes no grants or passwords. Studio
access uses the connected saved Teleport VPN and its current source IPv4 address. All four
existing database, archive, replay, and ChirpStack containers remain running.

All 46 focused history, codec, candidate-sink, and replay-planner tests pass without warnings.
The live qualification also checks every retained candidate field, source entry, native
renderer result, and unchanged profile. No runtime source changes in this slice.

The [credential-free report](evidence/dragino-history-disposition-2026-10-11.json) retains
counts, frame identities and hashes, clock offsets, candidate parity, and the delivery limit.
Private raw envelopes, profile sources, read controls, and native results are retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-dragino-history/`. All 23
published files pass byte-length, SHA-256, and exact source-byte comparison. The publication is
private and contains no plaintext credential export.

## Reopening conditions

Reopen natural SDI validation when the first real FPort 3 frame is retained. Reopen canonical
replay when independent sample-time and event-identity proof changes. Repeat this bounded check
after a codec, firmware, or replay-owner upgrade. Preserve the raw sources and candidate
records. Keep `0x31` requests and canonical history writes disabled until the admission proof
passes. Regional recovery keeps its separate acceptance gates.
