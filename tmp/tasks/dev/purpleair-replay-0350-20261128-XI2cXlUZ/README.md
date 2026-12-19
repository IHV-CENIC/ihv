# PurpleAir replay after the 03:50 UTC recovery

The original 03:50 UTC Job completed at 03:50:12 UTC. The scheduled observation matched its
source hash in InfluxDB and both ThingsBoard database copies. Kafka reported zero
under-replicated partitions and zero below minimum ISR.

A fresh comparison found the 13 known missing records in InfluxDB and zero matching fields in
both ThingsBoard databases. The first replay Pod lacked a Python import in its installed image
and stopped before receiving input. The reviewed replacement used the standard library and
accepted the payload once over stdin. It reported one POST and 13 accepted records.

At 03:55:38 UTC, a separate read verified all 13 original hashes in the ThingsBoard primary and
replica. The InfluxDB hashes still matched. The replay wrote to ThingsBoard only.

- [Original scheduled recovery](scheduled-proof.json)
- [Replay runtime fixture](stdlib-fixture.json)
- [Independent post-replay hashes](post-replay-proof.json)
