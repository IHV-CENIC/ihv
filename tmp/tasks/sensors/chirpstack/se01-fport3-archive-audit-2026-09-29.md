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

The [credential-free sample](evidence/se01-fport3-canonical-sample-2026-09-29.json) records
each ThingsBoard timestamp and value, plus hashes of the source TSV files. The query used the
existing bounded ThingsBoard read helper and returned one row per key in each sample window.
This confirms the normal frame's canonical timestamp for these eight samples. It does not
establish a clock correction for the other history observations or prove their source time. An
offline call to the current `missing_thingsboard_records` planner, using each sample's embedded
time and stored rows, planned all eight samples for new writes at the unverified embedded
times. Do not pass unadmitted Dragino records to that generic planner.

## September 30 live archive readback

After connecting UniFi Teleport, a read-only query of the Mac Studio archive found 1,121 SE01
FPort 3 frames across the same four devices. The three configured SDI-12 nodes still had no
FPort 3 frames. A retained SE01 FPort 3 envelope has a unique uplink ID, frame counter,
ChirpStack receive time, and gateway receive time. It has no field that identifies the original
normal uplink or independently states the sample time. Those uplink IDs and counters identify
the history transmission, not the stored observation. This readback does not admit any history
entry for replay.

For the 24 single-observation SE01 FPort 3 frames received since September 30 at 00:00 UTC,
every embedded time was 665 to 985 seconds after archive arrival. The query compared the last
four payload bytes as a big-endian Unix timestamp with the archive event time.
Multi-observation frames were outside this bounded check. The result confirms that the unsafe
time offset persists in current traffic; it does not establish why the device reports a future
time.

For SE01 replay, retain the raw payload and embedded timestamp as provenance. Do not use an
embedded timestamp as a sink write time unless independent source evidence validates that
timestamp. An exact six-byte FPort 2 value match and a canonical sink row are candidate
evidence only. Repeated values can represent distinct observations. Require independent event
identity before treating a history entry as already stored; require source-time proof before
writing a missing entry. Hold unmatched or ambiguous history observations for review. Do not
shift them by a device-wide offset inferred from these samples. Keep `0x31` requests disabled
until both sinks can reject duplicates and conflicts at an admitted time.

## September 30 archive-based candidate triage

A new read-only export selected 47,454 SE01 FPort 2 and FPort 3 archive rows through October 1
UTC. The export SHA-256 is in the [candidate plan](evidence/se01-replay-plan-2026-09-30.json).
It holds 1,280 decoded history entries. The planner matched single-entry history frames with
identical six-byte normal values received within three seconds. It rejected inconsistent pairs
and fit a separate clock trend for each device. Accepted anchor counts were 67, 69, 165, and 86
for SE01-LS-1 through -4. Five-fold held-out maximum errors were 1.111, 1.167, 1.107, and 0.876
seconds. These are errors against matched normal receive times, not bounds on physical sample
time.

The planner found 40 candidate observations in normal-uplink gaps: 11 on SE01-LS-1, 17 on
SE01-LS-2, and 12 on SE01-LS-3. It held the other 1,240 entries. Each candidate has accepted
clock anchors within 12 hours on both sides, a normal-packet gap of at most one hour, and a
five-minute cadence match within three seconds. A read-only query found no normal soil value
within 30 seconds of any candidate in ThingsBoard or InfluxDB. No SDI-12 FPort 3 frame was in
the archive.

The clock trend estimates a normal receive time. It cannot prove that a candidate history entry
is the missing normal event. The plan therefore does not authorize canonical telemetry writes.
The candidate store uses `history_recovery_candidate` in ThingsBoard and
`device_history_recovery_candidate` in InfluxDB. Each JSON record carries the exact history
uplink ID, entry index, raw-entry hash, archive arrival time, decoded values, embedded time,
estimated time, and `sample_time_proven=false`. The sink timestamp is based on known archive
arrival, plus the entry index to keep entries from one frame separate. It is not the estimated
sample time. The dual-sink writer checks nearby canonical rows and existing candidate identity
before each write. It never writes canonical soil keys or measurements.

The live candidate run wrote and read back all 40 records in ThingsBoard and InfluxDB. It
reported zero canonical writes and zero conflicts. A second read-only run found zero missing
candidate records in either sink. An independent InfluxDB count found 40 rows in the candidate
measurement. The [write report](evidence/se01-candidate-write-2026-09-30.json) records those
counts. The archive guard was then deployed with the replay worker enabled. Both archive
workers were healthy after restart, and delivery counters advanced. A guarded update changed
the three SDI/SE01 profiles; a later ChirpStack read found all profiles current and all
downlink queues empty. No `0x31` request was sent. A natural post-update FPort 3 frame remains
to be checked. The current live SE01 profile script also decoded eight retained real FPort 3
frames from all four devices, including four multi-entry frames. Its 18 timestamped history
entries matched the pure decoder, and it emitted no top-level soil values. The
[retained-frame readback](evidence/se01-live-profile-retained-frame-readback-2026-09-30.json)
records the source event IDs and payload hashes. A check inside the running replay container
confirmed that all three affected Dragino profiles withhold FPort 3 values from receive-time
sink payloads.
