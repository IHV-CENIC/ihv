# Full parse of the East Dagster survey journal

A separate native Job read the East backup claim with a read-only mount. It matched the journal
checksum in the November 27 published receipt. The 102,453,699-byte file stayed stable
throughout the hash and full JSON parse.

The journal uses schema version 1 and contains 55 products. It records 54 completed products
and one failure. The Job made zero destination writes and used no API token. The live writer
kept its original CronJob UID and specification.

The November 28 scheduled writer and independent readback both completed. They matched 137,268
files, and the East reader verified the journal against the writer's receipt.

- [Verified journal and native Job and Pod UIDs](verified.json)
- [Original receipt comparison](prior-receipt.json)
- [November 28 backup and readback evidence](../east-dagster-qualified-1128-20261129-gO4ogJFL/README.md)
