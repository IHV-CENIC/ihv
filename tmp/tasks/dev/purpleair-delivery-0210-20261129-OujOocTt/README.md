# PurpleAir 02:10 UTC ThingsBoard delivery gap

Three failed attempts saw two distinct timestamps. Two attempts fetched the same source hash.
The independent comparison matched both hashes in InfluxDB. Neither ThingsBoard database copy
had a field at either timestamp. These two records extend the earlier three-record recovery
set.

- [Original Job](job.json)
- [Two-record comparison](comparison.json)
- [Earlier three-record wait](../purpleair-delivery-0200-20261129-maUuhOUB/README.md)
