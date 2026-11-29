# PurpleAir replay after the 02:30 UTC recovery

The 02:30 UTC scheduled Job completed at 02:30:28 UTC. The observation matched its source hash
in InfluxDB and both ThingsBoard database copies. Kafka reported zero partitions below minimum
ISR at the recovery check.

A separate read before attach matched the five older source hashes in InfluxDB. Both
ThingsBoard database copies had zero fields at those timestamps. The replay used one
digest-pinned payload and made one ThingsBoard POST. It reported five accepted records.

The independent readback matched all five original hashes in both ThingsBoard database copies.
The existing InfluxDB hashes still matched. The earlier 02:20 acknowledgement remains a
separate delivery check.

- [Exact replay proof](replay-proof.json)
- [Independent database comparison](after-attach/comparison.json)
