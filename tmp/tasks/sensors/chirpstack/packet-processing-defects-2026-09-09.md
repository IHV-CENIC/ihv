# Packet processing defects, September 9, 2026

The deployed quad parser includes the repair. The archive now verifies ThingsBoard source
values before it settles delivery, with independent retries when storage is not yet complete.
ThingsBoard now retains the restored ATMOS packet. These changes address both observed loss
paths.

## Quad: malformed device status response

SE0X-LS-4 (`a84041d8ec5dcd94`), frame `44323`, reached the gateway at
`2026-09-07T01:59:13.493840Z` with valid CRC, RSSI -109 dBm, and SNR 1.0 dB. Its MAC bytes
`06 fe fd` contain a DevStatusAns with battery 254 and margin byte `fd`. The two reserved bits
in that margin byte are set. The signed six-bit margin would be -3.

ChirpStack 4.19.0 decodes this byte as -67. A later serialization rejects values below -32, so
the uplink fails before its application event is saved. The server log identifies the same
packet with `min margin value is -32`. A Rust regression case against the actual 4.19.0 parser
reproduces this failure. See the
[upstream parser](https://github.com/chirpstack/chirpstack/blob/v4.19.0/lrwn/src/maccommand.rs).

The initial SE0X-LS mitigation set `device_status_req_interval=0`, previously 1 per day. The
change was guarded by the exact four device EUIs and verified by a full profile readback. This
stopped new status requests. The normal payload battery voltage and uplink RSSI/SNR remain
available. No other profile field changed. The server applies this profile through its API. No
restart was needed.

That initial change was only a mitigation. The parser repair below replaces it. Normal daily
status polling is restored on all four quads. The historical quad packet remains excluded from
the RF rate and has not been replayed. Preserve its encrypted bytes until recovery can
independently verify its integrity and keys.

## ATMOS: processing timeout after HTTP acceptance

ATMOS (`a8404166ab5c5efb`), frame `133150`, has source timestamp `2026-09-09T02:30:10.797214Z`.
The archive and PostgreSQL retain its full payload. The original broad-window ThingsBoard
comparison found no matching counter.

The delivery ledger recorded HTTP 200 at `02:30:39.726916Z`. At `02:30:42.200877935Z`, the
ThingsBoard rule engine logged a timeout for this exact counter and source timestamp at the
`ATMOS 41 raw payload filter` node. Kafka coordinator and JavaScript response delays occurred
in the same window. The packet-specific timeout establishes an internal processing failure. It
does not identify the sole cause of the shared service delay.

The Main queue uses `SKIP_ALL_FAILURES`, so failed processing does not get a durable retry.
HTTP 200 confirms acceptance, not final telemetry storage. The archive ledger also sets
`verified_at` after HTTP acceptance without reading storage. See the
[ThingsBoard queue behavior](https://thingsboard.io/docs/user-guide/rule-engine/queues/).

The original archive packet was replayed once through the existing delivery path with its
original millisecond timestamp, `1788921010797`. A subsequent storage read verified all 28
source and decoded values, including the counter, raw payload, and weather measurements. No
second replay was sent. The original ledger was left intact. The separate recovery record
contains the HTTP result and actual storage verification.

The first preflight and verification used equal start and end timestamps. ThingsBoard returned
an empty result for that zero-width query. Thus the preflight did not prove that every key was
absent before replay. The earlier broad-window comparison did prove counter absence. The
corrected verification used a two-millisecond window and matched the exact source timestamp. It
confirms the final values but cannot prove that no other pre-existing key was overwritten with
the same archived value.

## Frequency in retained logs

| Path                           | Retained window, UTC                           | Finding                                                                           |
| ------------------------------ | ---------------------------------------------- | --------------------------------------------------------------------------------- |
| ChirpStack margin rejection    | September 4, 18:34 to September 9, 19:47       | Two rejected uplinks, both from SE0X-LS-4                                         |
| ThingsBoard processing timeout | September 8, about 02:15 to September 9, 21:01 | 224 timeout log entries. 164 carried sensor counters, including 123 ATMOS packets |

The quad frames were `44034` on September 6 at `01:54:30Z` and `44323` on September 7 at
`01:59:13Z`. Their raw MAC bytes were `06 fe fe` and `06 fe fd`. This was an occasional packet
rejection, not a service crash or the main cause of the quad's much larger gap rate.

All 164 sensor counters were present when checked, including the ATMOS packet restored earlier.
Thus timeout logs do not count lost packets. The earlier audit proved one ATMOS loss. This
check found no additional missing counter among those timeout entries. The log retention window
does not establish a lifetime failure rate or exclude losses outside these entries.

## Deployed repairs

### ChirpStack

At `2026-09-09T21:19:56Z`, the Mac Studio server switched to
`ihv/chirpstack:4.19.0-devstatus-1`. Its running image matches the tested build. The
[versioned patch and build procedure](../../../../sensors/chirpstack/server-patches/README.md)
preserve the 4.19.0 release, UI, configuration, and original MIC validation. Only margin
decoding changes. Tests cover all 256 possible margin bytes and a valid or tampered frame with
a test key.

We restored daily status polling and verified the profile. We check fresh uplinks after the
restart. The new live server has not received a malformed status response yet. Regression tests
cover the captured malformed bytes. Device firmware is unchanged.

### ThingsBoard delivery

At `2026-09-09T21:23:03Z`, the replay worker switched to the tested storage-verification image.
It checks every expected source value at the exact original timestamp. It also checks the
current device credential before each verification. It accepts an optional stable device ID for
renamed devices. The renamed Apogee device has a token-verified mapping.

A missing write stays in the archive's independent retry ledger. A later attempt checks storage
before sending data again. If the values are present, it settles delivery without another POST.
Each item is leased just before use, so slow checks do not expire a batch of waiting leases.
Other deliveries continue while one item waits. No shared ThingsBoard queue was changed.

The worker now refreshes current device variables even after direct integrations were removed
by the archive cutover. It retains archived sink configuration but replaces stale variables.
The live preflight verified all 25 active devices after this repair.

Verification uses a dedicated tenant API credential in the owner-only archive environment. The
installer preserves it on reinstall. Missing credentials block ThingsBoard delivery rather than
silently reverting to HTTP-only success. This key has the tenant user's permissions. The
verifier uses it for reads. The existing HTTP service route is unchanged.

The guarantee covers archived source values, not every derived rule-chain measurement or
non-archive producers. Historical `verified_at` values written before this deployment are not
retroactive proof of storage. The original ThingsBoard service delay is not claimed repaired;
the archive now prevents that delay from silently settling a missing sensor delivery.

## Evidence and validation

The
[incident evidence](../../../../sensors/chirpstack/reconciliation/2026-09-09-packet-processing-defects.json)
contains the captured quad bytes, regression output, exact profile change, packet-specific
timeout, and ATMOS storage readback. The [RF report](sensor-rf-summary-2026-09-09.md) retains
the historical loss findings and links to this recovery. The wider RF attribution remains open.

The
[repair evidence](../../../../sensors/chirpstack/reconciliation/2026-09-09-packet-processing-repairs.json)
records the retained log windows, all checked counters, running image IDs, profile readback,
and live retry outcomes. The first live sample contains 24 successful ThingsBoard rechecks with
no additional telemetry POST. At that snapshot, four deliveries were pending and none were
blocked. Recent writes can remain pending until the next storage check.

Validation passed: both Rust regressions, the full IHV aggregate, and the source-verification
tests. The upstream build retains its existing dead-code warnings outside the patch.

The final live sample shows 41 verified ThingsBoard deliveries. Of these, 39 passed a later
storage check without another POST. One recent delivery remained pending, with none blocked.
Fresh measurements from SE0X-LS-4 reached storage through the patched server. The full Python
runs passed 3,273 tests with two skips. Both Rust regressions and final lint passed.
