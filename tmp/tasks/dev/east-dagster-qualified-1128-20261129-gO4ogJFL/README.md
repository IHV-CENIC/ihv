# Scheduled East Dagster backup

The November 28 04:13 UTC CronJob writer finished at 11:55:44 UTC. A separate reader on a
different node finished at 12:28:00 UTC. Both matched 137,268 files with zero differences.

The writer tested the journal's opening JSON brace before it copied the snapshot. The
reader mounted only the East backup claim, read-only. It matched the same receipt, found
one survey journal entry, and checked the opening brace and MD5 checksum.

The [native proof](proof.json) records the CronJob and Job UIDs, Pod placement, and receipt.
