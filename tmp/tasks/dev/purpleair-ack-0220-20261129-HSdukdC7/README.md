# PurpleAir 02:20 UTC acknowledgement recovery

The scheduled Job reported one accepted ThingsBoard record. Both ThingsBoard database copies
still had zero fields for its timestamp at 02:35 UTC. InfluxDB held the original source hash.
The newer 02:30 scheduled observation matched both stores.

A fresh comparison before attach confirmed the missing fields. One replay sent the original
observation to ThingsBoard. A separate read matched all 25 fields to the original hash in both
ThingsBoard database copies. The InfluxDB hash also matched.

- [Original acknowledgement and first readback](../purpleair-recovery-0220-20261129-LVCFjb3y/README.md)
- [Replay and independent readback](recovery-proof.json)
