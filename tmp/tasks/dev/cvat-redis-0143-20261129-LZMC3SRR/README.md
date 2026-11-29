# CVAT Redis liveness restart

The original Redis Pod on Tide-05 restarted its container at 01:39:47 UTC. Kubernetes logged a
liveness-triggered restart at 01:39:24 UTC after 186 readiness timeouts. Redis logged delayed
AOF syncs before shutdown and again after it replayed the AOF.

The Redis claim mounted on `/dev/rbd7`. It has the same Ceph image ID as the November 26
incident. In one sample before the restart, 12 writes completed with 22.229 seconds of combined
write time. The prior Redis container's CPU throttling counter stayed flat.

The public server and auth routes alternated between HTTP 500 and 200 after the restarts. The
original backend Pod stayed in place. Nginx restarted twice during the interval. The project
account still cannot read the storage logs needed to identify the acting Ceph groups.

- [Kubernetes Redis events](redis-events.json)
- [RBD counter differences](rbd-deltas.json)
