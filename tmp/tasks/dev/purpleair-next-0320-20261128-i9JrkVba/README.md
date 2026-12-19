# PurpleAir recovery check after the 03:20 UTC retry

The 03:20 UTC Job also reached its retry limit on November 28. Its three attempts accepted the
InfluxDB writes. ThingsBoard returned HTTP errors or timed out.

The three attempts added three distinct observations to the
[previous six-record check](../purpleair-kafka-0315-20261128-rkQLMU7C/README.md). InfluxDB
matched all nine original source hashes. The ThingsBoard primary and replica had zero fields at
each of the nine timestamps. The 02:30 control matched on both stores.

The offline writer check prepared one request with all nine records. It sent no production
requests. The protected local payload is ready for a fresh destination check after scheduled
ThingsBoard delivery resumes.

- [Expanded store comparison](comparison.json)
- [Exact replay proof](replay-proof.json)
