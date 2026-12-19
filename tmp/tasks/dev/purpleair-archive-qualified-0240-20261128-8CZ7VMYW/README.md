# Recovery of the 02:40 UTC PurpleAir observations

West S3 supplied the command output for all three failed attempts. The output matched the three
original Pod UIDs. The three source reports identified two distinct observations. InfluxDB
matched both original hashes. The ThingsBoard primary and replica had zero fields at both
timestamps.

The scheduled 04:00 UTC Job delivered to both stores. A reviewed standalone Pod then sent one
request with the two archived observations. Separate read-only queries verified both hashes in
the ThingsBoard primary and replica. InfluxDB retained the same hashes.

- [Archived Pod and timestamp summary](archives.json)
- [Independent exact readback](post-replay-proof.json)
