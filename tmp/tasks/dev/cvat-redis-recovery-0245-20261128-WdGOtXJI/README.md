# CVAT Redis and autoscaler recovery

Redis lost readiness and restarted repeatedly on `fiona-dtn-1.calit2.uci.edu`.
Both monitoring replicas recorded busy intervals with no completions on its RBD device.
The public API returned HTTP 503 and had zero ready backend endpoints.

A disposable volume failed the bounded write check on the first candidate host.
On `rci-tide-cpu-05.sdsu.edu`, the same volume passed 12 synchronous AOF writes and
replayed all 12 keys. The scratch Jobs and claim were removed.

The live placement change excludes the original host and prefers the tested host.
The original Redis claim attached to the replacement. The first mount timed out,
and CSI reported an outstanding operation. The same attachment later mounted.
Redis replayed the append-only file in 65.380 seconds. Three public samples returned
HTTP 200 with a ready backend endpoint and zero Redis restarts. Scheduled autoscaler
Jobs completed after recovery. The Helm values match the live affinity.

Kafka had 600 under-replicated partitions and 361 below minimum ISR during the
overlap. A later check found zero in both categories and zero unavailable partitions.
Both monitors saw slow writes on the sampled Kafka devices. The storage owner still
needs to establish the cause and check the Redis volume's acting placement groups.

- [Native recovery](verified-cvat.json)
- [Both replicas' storage samples](storage-summary.json)
- [Attachment and CSI readiness](attachment-proof.json)
