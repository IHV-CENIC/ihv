# PurpleAir delivery at 03:30 UTC

The 03:30 UTC Job reached its retry limit on November 28. All three attempts returned HTTP
errors from ThingsBoard. The attempts include two distinct source timestamps. The InfluxDB
writer reported an error for two attempts and accepted one. A separate InfluxDB query found
both distinct records and matched their original source hashes, including the record with no
writer acknowledgment.

The read-only ThingsBoard primary and replica found zero fields at both timestamps. The healthy
02:30 UTC control matched in both stores. The combined recovery now covers 11 exact records
from the 02:50 through 03:30 UTC Jobs. The offline check prepared one request with all 11
records and made no production writes.

- [Exact records and sink comparison](comparison.json)
- [Prepared request proof](replay-proof.json)
- [Previous nine-record check](../purpleair-next-0320-20261128-i9JrkVba/README.md)
