# Mac archive delivery backlog (December 14)

The Mac reinstall approval on December 13 let us read the Mac watchdog log and the archive
delivery ledger over SSH. All reads were read-only. Earlier evidence for this backlog is in
`tmp/tasks/sensors/chirpstack-deadman-1210/` in the main checkout (not tracked).

## Result

ThingsBoard stored no LoRaWAN reading newer than 11:17 UTC on December 12 until 03:46 UTC on
December 14. The sensor API and InfluxDB got every reading, and the Mac archive kept every
uplink. A faulty ThingsBoard rule-engine Pod caused the gap. We saved an extra archive backup
and restarted the Pod at 03:40 UTC on December 14. All 145 failed deliveries then succeeded.

## Watchdog log

At 03:00:54 UTC on December 14, only `delivery-backlog` failed: 13,416 pending, 1 in
progress, 0 blocked, and the oldest 150,121 seconds old. The other checks passed: the
mosquitto, mosquitto-archive, chirpstack-local-archive, and chirpstack-local-replay services
ran, the bridge state was 1, and the newest receipts were 3 seconds old. The watchdog
suppresses the alert because the check already fails.

## Replay worker log

Each cycle claims 100 deliveries. About 38 succeed and about 62 fail. For example:

```text
"batch": {"blocked": 0, "claimed": 100, "delivered": 37, "failed": 63}
"ledger": {"pending": 13426, "in_progress": 0, "blocked": 0, "delivered": 2648531}
```

## Ledger, 03:06 UTC on December 14

Deliveries that are not delivered, by sink, status, and error:

```text
    sink     |   status    | last_http_status |   n   |            oldest             | max_attempts |                                     error
-------------+-------------+------------------+-------+-------------------------------+--------------+-------------------------------------------------------------------------------
 thingsboard | pending     |                  | 13298 | 2026-12-12 10:18:48.026125+00 |            0 |
 thingsboard | pending     |                  |    72 | 2026-12-12 09:18:51.606925+00 |          494 | RuntimeError: ThingsBoard accepted telemetry but source values are not stored
 thingsboard | pending     |              500 |    47 | 2026-12-12 10:09:20.781762+00 |            8 | HTTPError: HTTP Error 500: Internal Server Error
 thingsboard | pending     |                  |    22 | 2026-12-12 09:21:05.074983+00 |          492 | TimeoutError: The read operation timed out
 thingsboard | pending     |                  |     3 | 2026-12-12 09:23:17.771304+00 |          488 | URLError: <urlopen error timed out>
 thingsboard | in_progress |                  |     1 | 2026-12-12 09:27:22.833559+00 |          485 | RuntimeError: ThingsBoard accepted telemetry but source values are not stored
(6 rows)
```

ThingsBoard deliveries that are not delivered, by retry state:

```text
 retried |   n   | due_now |           first_due           |           last_due
---------+-------+---------+-------------------------------+-------------------------------
 f       | 13300 |   13300 | 2026-12-12 10:18:48.026125+00 | 2026-12-14 03:06:23.401993+00
 t       |   145 |      62 | 2026-12-13 03:54:24.750502+00 | 2026-12-14 03:11:02.771799+00
(2 rows)
```

## Cause

1. Rule-engine Pod `thingsboard-native-rule-engine-76c664f5dc-pxz9d` started at 09:19:15 UTC
   on December 12 on `k8s-gen4-05.calit2.optiputer.net`. Its tenant actor rejected the LoRaWAN
   messages of its queue partitions with `RECEIVED INVALID MESSAGE`. It logged 518 in the 15
   minutes before the restart, and the other Pod, `h52n8`, logged none.
   [Log excerpt](rule-engine-invalid-sample.log) Kafka lag stayed near 0, so ThingsBoard read
   each message and then dropped it. The replay post succeeded, but the read-back found no
   stored value, or the post got HTTP 500.
2. Within a sink, the replay claims the oldest due row first
   (`sensors/chirpstack/local_archive/delivery_repository.py`). The 145 failed rows were the
   oldest ThingsBoard rows, and at least 62 of them were due again at each cycle. So they took
   every ThingsBoard claim, and the 13,300 later rows got no attempt. This stopped ThingsBoard
   delivery for every LoRaWAN device, also for the devices of the healthy Pod.

The PurpleAir devices (profile `air-quality`) kept their ThingsBoard data, because they do not
use the Mac replay.

## Fix on December 14

1. At 03:40:43 UTC we started an extra run of the Mac archive backup. It finished at 03:56:35
   UTC with `chirpstack_integration-20261214T034043Z.dump.age` (903,047,321 bytes), and the
   runner verified the remote SHA-256. The file holds every uplink through 03:40 UTC and the
   delivery ledger.
2. At 03:40:52 UTC we deleted Pod `pxz9d`. Its replacement, `zjglj`, was ready at 03:46:36 UTC.
   It logged no invalid message, and its timeouts stopped after the startup minute 03:47.
3. By 03:56 UTC all 145 failed rows were delivered. 13,254 rows waited, the oldest from 11:16
   UTC on December 12. The replay delivers about 40 rows each minute: 1.2 seconds for each
   row, and a 30-second pause after each 100-row batch. So it should finish near 09:30 UTC on
   December 14.

## Drain end

The replay finished about two hours after the estimate. Prometheus range queries on December 14
show the last firing samples of both alerts:

- `IHVThingsBoardLoRaWANStale`: 11:29:30 UTC.
- `IHVLoRaWANDeliveryFailing{check="delivery-backlog"}`: 11:34:30 UTC.

At 11:50 UTC the ChirpStack archive dead-man passed. The `chirpstack-archive` heartbeat from
11:49:49 UTC had no failed check, and both Prometheus replicas had no active LoRaWAN or
ThingsBoard alert. [Query](drain-range.txt)

## Follow-ups

- The claim order still lets failed rows block all later rows of a sink. The fix claims untried
  rows first, or limits the retried rows in each cycle. It needs a new replay image on the Mac.
- The `delivery-backlog` alert named only counts. The ThingsBoard error stayed in the replay
  log on the Mac.
