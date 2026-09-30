# SE01 FPort 3 archive audit, September 29

The Mac Studio raw archive retained 1,077 SE01 FPort 3 uplinks from August 21 through September
29, 2026. A read-only PostgreSQL query selected each device name, archive event time, and
original base64 data field. The query found no SDI-12 FPort 3 uplinks.

The repository's pure `decode_se01_history` function decoded every retained SE01 frame. Those
frames contain 1,235 observations at embedded device timestamps. Two observations repeat the
same device, timestamp, and values. No repeated device and timestamp has conflicting values.
The decoder reported no malformed frame or skipped all-zero entry. This check did not write to
ThingsBoard or InfluxDB and did not send a history request.

| Device    | Frames | Observations | Embedded time after archive arrival |  Median offset |
| --------- | -----: | -----------: | ----------------------------------: | -------------: |
| SE01-LS-1 |    259 |          358 |                                 258 |         +196 s |
| SE01-LS-2 |    222 |          243 |                                 223 |         +301 s |
| SE01-LS-3 |    426 |          445 |                                 434 |         +529 s |
| SE01-LS-4 |    170 |          189 |                                 171 |         +386 s |
| Total     |  1,077 |        1,235 |                               1,086 | +353 s overall |

The device time minus archive arrival spans -8,211 to +944 seconds. Archive `captured_at`
follows ChirpStack event time by 0.006 to 1.608 seconds. Six of the 1,077 frames have a gap of
at least one second. The larger device-time offset may include device clock error, delayed
history delivery, or both. This audit does not identify its cause.

A paired SE01-LS-4 FPort 2 frame at 06:01:51 UTC carried water, temperature, and conductivity
bytes `05a7 0860 0022`. Its deployed codec reported 14.47, 21.44, and 34. The FPort 3 frame at
06:06:52 UTC carried the same six measurement bytes, but its deployed history codec reported
14.47, 21.44, and 3.4. The history codec divides conductivity by ten while the normal codec
does not. The pure replay decoder now returns 34 for these bytes to match the normal telemetry
key. The deployed history codec still emits its original `DATALOG` text.

A second read-only query supplied 44,144 normal FPort 2 frames from the same four devices and
time range. A local comparison found 413 history entries with one exact six-byte measurement
match in a normal frame received within three seconds before the history frame. Of those 413
entries, 400 have an embedded time after the normal frame. Repeated measurements can match
across different samples, so this comparison does not prove that each pair is one observation.
It does show that an unqualified embedded timestamp is unsafe as a canonical time.

Compare embedded times with canonical source readings before replay. Preserve each original
payload and timestamp for the comparison. Keep bulk `0x31` requests blocked until both
telemetry sinks have idempotent, conflict-aware replay at the selected observation time.

## Canonical ThingsBoard sample and replay-time rule

A follow-up read selected the first and latest unique, near-simultaneous FPort 2/FPort 3
measurement match for each device. The two frames in each pair arrived within three seconds and
had identical six-byte soil values. For each normal frame, a read-only ThingsBoard query
checked all three canonical `data_*_SOIL` keys within 30 seconds of its archive event time. All
24 values in the eight samples matched one ThingsBoard row per key at the normal frame's
millisecond timestamp. The history timestamp was later by the amounts below.

| Device    | First sample offset | Latest sample offset | Matched values |
| --------- | ------------------: | -------------------: | -------------: |
| SE01-LS-1 |           +29.472 s |           +716.423 s |              6 |
| SE01-LS-2 |           +25.612 s |           +768.793 s |              6 |
| SE01-LS-3 |           +90.220 s |           +936.246 s |              6 |
| SE01-LS-4 |           +61.095 s |           +880.418 s |              6 |

The [credential-free sample](se01-fport3-canonical-sample-2026-09-29.json) records each
ThingsBoard timestamp and value, plus hashes of the source TSV files. The query used the
existing bounded ThingsBoard read helper and returned one row per key in each sample window.
This confirms the normal frame's canonical timestamp for these eight samples. It does not
establish a clock correction for the other history observations or prove their source time.

For SE01 replay, retain the raw payload and embedded timestamp as provenance. Do not use an
embedded timestamp as a sink write time unless independent source evidence validates that
timestamp. An exact six-byte FPort 2 value match and a canonical sink row are candidate
evidence only. Repeated values can represent distinct observations. Require independent event
identity before treating a history entry as already stored; require source-time proof before
writing a missing entry. Hold unmatched or ambiguous history observations for review. Do not
shift them by a device-wide offset inferred from these samples. Keep `0x31` requests disabled
until both sinks can reject duplicates and conflicts at an admitted time.
