# Mac archive delivery backlog (December 14)

The Mac reinstall approval on December 13 let us read the Mac watchdog log and the archive
delivery ledger over SSH. All reads were read-only. Earlier evidence for this backlog is in
`tmp/tasks/sensors/chirpstack-deadman-1210/` in the main checkout (not tracked).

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

The replay worker claims one row at a time, up to 100 rows each cycle
(`sensors/chirpstack/local_archive/replay.py`). The claims rotate among the three sinks, and
within a sink the oldest due event comes first
(`sensors/chirpstack/local_archive/delivery_repository.py`). The new InfluxDB and Postgres HTTP
rows take about 38 claims. The other claims go to ThingsBoard. The 62 failed ThingsBoard rows
that are due again are older than every untried row, so they take the remaining claims and fail
again. The 13,300 untried ThingsBoard rows never get a claim, and the backlog grows by about 20
rows each minute.

## Fix options

1. Mark the 145 failed rows `blocked`. This changes archive data on the Mac, so it needs our
   explicit approval for each change.
2. Claim untried rows before retried rows, or limit the retried rows in each cycle. This needs a
   code change, a new replay image on the Mac, and a restart of the replay service.
