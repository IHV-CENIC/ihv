# PurpleAir 02:00 UTC ThingsBoard delivery gap

The scheduled Job failed after three attempts. Each fetched a distinct observation, wrote it to
InfluxDB, and reported a ThingsBoard upload failure.

A separate read matched all three source hashes in InfluxDB. Neither ThingsBoard database copy
had any fields at those timestamps. The missing target payload is ready for a guarded replay
after ThingsBoard delivery recovers.

- [Original Job](job.json)
- [Three-way hash comparison](comparison.json)
