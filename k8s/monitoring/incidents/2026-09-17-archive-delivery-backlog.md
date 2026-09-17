# Archive delivery backlog review

## Finding

The September 17 06:19–06:21 UTC deadman failures correctly reported an old delivery backlog.
The retained Mac Studio samples establish the failed threshold and recovery. They do not
establish the underlying transport cause. No runtime or threshold change was needed.

At 06:20:42 UTC, two deliveries remained outstanding. The oldest was 998.5 seconds old,
exceeding the 300-second limit. The count remained below its 300-record limit, with no blocked
records. The deadman read a fresh heartbeat that explicitly reported `delivery-backlog`.

## Timeline

All times are UTC on September 17. These are retained observations, not inferred transition
times.

| Observation | Evidence                                                                      |
| ----------- | ----------------------------------------------------------------------------- |
| 06:03:26    | Watchdog healthy. Four outstanding deliveries, oldest 11.3 seconds.           |
| 06:04:44    | External heartbeat timed out. Five outstanding deliveries, oldest 34 seconds. |
| 06:09:55    | Backlog age exceeded its limit: 80 outstanding, oldest 345.7 seconds.         |
| 06:11:13    | Captured peak: 95 outstanding. Heartbeat still timed out.                     |
| 06:20:42    | Two outstanding, oldest 998.5 seconds. No blocked records.                    |
| 06:21:45    | All watchdog checks passed. 13 outstanding, oldest 39.3 seconds.              |
| 06:23:51    | No outstanding deliveries.                                                    |
| 07:08:00    | All watchdog checks passed. Three outstanding, oldest six seconds.            |

The first healthy cluster readback captured during this review shows a scheduled success at
07:00:08 UTC. This is independent recovery evidence from the cluster, not the first recovery
time.

## Delivery ledger

A read-only query covered records created from 06:00:00 inclusive to 06:22:00 exclusive. All
357 records were delivered: 119 each for InfluxDB, PostgreSQL HTTP, and ThingsBoard. Maximum
recorded delivery delays were 433.9, 511.6, and 1,024.6 seconds, respectively. The maximum
attempt counts were seven, seven, and ten. These ledger results establish delivery completion
for that window. They are not an independent comparison of every stored value.

At query time, one new record per destination was pending, each about 1.6 seconds old. There
were no blocked records. Replay logs retain batch failure counts, but no individual transport
errors. Successful delivery clears each record's `last_error`. Consequently, the retained
evidence cannot distinguish DNS, routing, ingress, or destination-service failures. Do not
attribute the incident to a concurrent rollout without additional evidence.

## Validation and follow-up

The current backlog checker reproduced all 19 retained window/latest verdicts, including
failure and recovery. Namespace logs, Mac watchdog samples, replay logs, and read-only ledger
results are captured in `/tmp/ihv-archive-backlog-review-20260917/`.

On natural recurrence, capture outstanding rows by destination, attempt count, HTTP status, and
sanitized transport error before successful replay clears the error. Capture the same-time
watchdog samples and destination health. Keep tokens, payloads, and credential-bearing URLs out
of incident artifacts. Preserve queued records and the existing retry policy.

The default SSH names did not resolve. The documented existing UniFi Teleport connection gave
access through `192.168.1.200`, bound to its assigned `192.168.2.6` address. No persistent DNS
or VPN configuration changed.
