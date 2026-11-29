# PurpleAir 02:20 UTC delivery check

The scheduled Job completed at 02:20:36 UTC. Its successful Pod reported one accepted record
from each sink. A read at 02:22 UTC matched the source hash in InfluxDB. It found zero fields
at the same timestamp in both ThingsBoard database copies.

The earlier five records still match InfluxDB and remain absent in both ThingsBoard copies.
Keep the replay open until a scheduled observation passes independent readback.

- [Scheduled Job completion](job.json)
- [Exact source and database comparison](comparison.json)
