# ThingsBoard delivery timeouts

The 00:15 UTC Weather.gov sync reached the ThingsBoard upload and received HTTP 500. The 01:15
UTC sync timed out at the same upload. Both HTTP transport replicas also logged queue request
timeouts.

The Studio watchdog sent a fresh heartbeat and reported a delivery backlog. A read-only
database query found 87 pending ThingsBoard deliveries. The oldest was 1,127 seconds old.
InfluxDB and PostGIS each had pending deliveries younger than the 300-second threshold.

All Kafka Pods were Ready. The first native sample found 343 under-replicated partitions. None
were below minimum ISR or unavailable in that sample. At 01:49 UTC, 441 partitions lacked
broker 0 in their in-sync replica sets. Its RBD device reached 48 requests in flight. One
sample counted 162 write completions with 602.166 seconds of combined write time.

Broker 1's memory warning matched a 74.3% working-set ratio on its current container. Broker
0's replica lag and disk counters were a separate symptom. Verify replica recovery and delivery
drain before changing broker placement or memory.

## Follow-up

The next native sample reached 654 under-replicated partitions and 12 below minimum ISR. There
were zero unavailable partitions. A separate minimum-ISR check then returned zero. All three
sampled HTTP and core consumer groups previously had zero queue lag.

Broker 0 recorded 89.90% full I/O pressure over ten seconds, zero memory pressure, and zero
cgroup OOM events. Its original claim uses RBD image ID `ba5c507ff7e673` in pool `rbd`. The
project account cannot read the storage logs needed to match its acting groups.

At 01:54 UTC the portal formula gave 164.96% for broker 0. The query for its active container
ID gave 40.69% RSS against its request. The portal still includes three retired containers.

- [Kafka replication summary](replication-summary.json)
- [Broker 0 RBD samples](broker0-rbd-summary.json)
- [Broker identities](broker-identities.json) and [cgroup pressure](broker0-pressure.txt)
- [Portal query comparison](kafka-portal-summary.json)
