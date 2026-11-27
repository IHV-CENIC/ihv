# November 26 Splat GPU fault recurrence

Both Prometheus replicas recorded another Xid 79 interval on GPU 4 of
`ry-gpu-08.sdsc.optiputer.net`. The samples identify
`GPU-c91b3e68-19f8-fc07-2440-f6ab9155f278`. Each replica recorded
27 nonzero samples from 18:03 to 18:10 UTC on November 26. GPU 6
had zero Xid errors during the returned 12-hour sample window.

Both replicas reported GPUFailed and NVRMRPCFailed through 18:15
UTC. Each recorded four minutes with Ready false. At the November 27
04:08 UTC check, all eight GPUs reported Xid zero and the latest
node samples showed Ready true. The later recovery confirms telemetry
returned. The fault still needs the original native GPU and NVLink
checks.

The live registry keeps this host excluded for Splat GPU workers.
Keep that scope and use the retained UUID and timestamps for the
platform review.

- [Both replicas' Xid history](xid-history.json) and
  [node conditions during the fault](fault-window.json)
- [Current GPU metrics](current-held-splat-gpus.json),
  [current node conditions](current-held-splat-gpu-conditions.json),
  and [live placement registry](live-registry.json)
