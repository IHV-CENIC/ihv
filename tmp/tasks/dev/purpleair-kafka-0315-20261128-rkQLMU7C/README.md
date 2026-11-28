# PurpleAir delivery during the Kafka incident

The 02:50, 03:00, and 03:10 UTC Jobs each reached the retry limit on November 28.
All nine attempts accepted a write in InfluxDB. ThingsBoard returned an HTTP
error or timed out on each attempt. All three ThingsBoard core Pods logged
Kafka timeouts. One core Pod logged a produce failure with
`NOT_ENOUGH_REPLICAS`. The 03:19 UTC native Kafka check found 653
under-replicated partitions, 624 below minimum ISR, and zero unavailable.

The nine attempts represent six unique observation timestamps. An independent
InfluxDB query matched all six source hashes. For each timestamp, read-only
SQL on the ThingsBoard primary and one streaming replica found no telemetry
fields for the device. Both stores matched the healthy 02:30 control. See
the [storage comparison](comparison.json).

The maintained ThingsBoard writer prepared one POST for the six exact records
in an offline check. It sent no production request. The staged records are in
a private local file. Its batch and record hashes are in the
[replay proof](replay-proof.json). Confirm the next scheduled delivery and
repeat the destination check before replay. Verify the stored record hashes
on the primary and replica after replay.

The 02:40 UTC Job and its Pods aged out of the native retention window before
this comparison. The prior snapshot preserves the three Pod UIDs. West S3
timed out while listing the scoped archive prefixes. The exact recovery for
that slot remains open.
