# InfluxDB standby write timeouts at 04:11 UTC

Both Prometheus replicas recorded eight new standby writer timeouts
and four HTTP 500 write responses on November 27. All four responses
took 20.001 to 20.003 seconds. The primary logged four replication
errors between 04:11:08 and 04:12:09 UTC. Both replicas recorded the
same count and response durations.

The running build uses the pinned upstream logging writer. A failed
HTTP data write calls the underlying storage writer again for a
`write_errors` point in the `_monitoring` bucket. The wrapper waits
for that write before returning the HTTP error. The standby has the
system bucket. The coordinator increments its timeout counter once
for each storage writer call that runs out of time. Its default
timeout is ten seconds. The Pod and known configuration paths showed
no override.

An isolated replay ran the pinned wrapper with a scripted storage
writer. A successful write used one call. A failed data write made a
second call to the error bucket. When both calls timed out, the wrapper
returned the second error. This path fits the eight writer timeouts,
four HTTP responses, and 20-second duration. The live counters lack
request identities, so the exact pairing remains unverified.

The standby's unchanged `/dev/rbd0` data device completed one or two
writes during the 04:11 UTC minute while samples showed operations
in flight. The next minute averaged 1.58 to 1.62 seconds per completed
write. Both replicas recorded Ceph slow operations in the fault
window. The exported queued compaction count stayed at zero.
These samples show storage pressure during the failures. The stalled
write operation still needs direct evidence.

Both database Pods stayed Ready with zero restarts. The main replication
stream returned HTTP 204 at recheck, with 234,947 bytes queued. A
read-only observer now watches for an increase above 1,046 and can
collect up to three redacted goroutine samples from the same standby
Pod. The idle profile and parser controls passed.

- [Counter and log correlation](recurrence-correlation.json)
  and [disk comparison](disk-minute-comparison.json)
- [Pinned writer replay](pinned-writer-replay.log)
  and [standby error bucket](standby-monitoring-bucket.json)
- [Current replication result](influx-remote-recheck.json)
  and [next profile observer](writer-profile-watch-status.json)
