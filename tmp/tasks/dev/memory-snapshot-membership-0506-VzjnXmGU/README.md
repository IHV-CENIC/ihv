# Memory warning snapshot membership

The deployed rule could keep an old sidecar in its two-minute cache after a later healthy
evaluation confirmed that the sidecar stopped. A brief exporter outage then reset the pending
timer, even with fresh memory from every container in the newer snapshot.

The candidate keeps containers from the last complete evaluation for each Pod UID. The fallback
still requires fresh memory from that entire set. It still rejects a missing container when the
last healthy sample shows that container running. Legacy samples can fill the cache during
rollout until a timestamped snapshot exists for the same UID.

The focused replay reproduced the timer reset and passed both sidecar cases with the candidate.
A separate migration replay verified the fallback with only legacy data during an active scrape
gap. It then verified replacement of the old set and its normal expiry. Both code reviews found
no blockers. The server dry run admitted the exact rule.

An isolated Prometheus process loaded the candidate at its 30-second interval. The pending
timer stayed at 05:09:54.573 UTC through reload, the confirmed sidecar stop, the exporter gap
and the return of the ordinary memory ratio.

The full repository gate passed. The main Python suite passed 7,293 tests and skipped nine. The
isolated Dagster suite passed 172 tests.

Kubernetes accepted the guarded patch at 05:22:02 UTC. Both Prometheus replicas evaluated the
34-rule group by 05:23:07 UTC. Both loaded the expected expressions. All four pending timers
kept their original 03:48:07.417 UTC start. A natural exporter gap under this revision still
needs verification.

- [Failing replay](red.log), [passing replay](green.log), and [migration replay](migration.log)
- [Native Prometheus samples](native-replay.log) and [server dry run](admitted.json)
- [Full verification log](full.log)
- [Native resource readback](native-after-rollout.json) and
  [both live replicas](verified-live.json)
