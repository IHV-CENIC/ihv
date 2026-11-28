# Published mirror reader qualification

GitLab job 199708 published the mirror image. The build context contains byte-for-byte matches
for the two current worker modules. These modules include the bounded inventory, proof merge,
one-round reader, and readback memory changes. All 33 focused tests passed.

The first native fixture reached its reader deadline during the initial copy. The retry used
the same digest with 500 millicores and longer fixture timeouts. It completed at 01:41:06 UTC.
The first readers exited while the writer was active. Two fresh processes validated the earlier
reports and produced the second-round proofs. The writer copied only the changed path and
preserved the unrelated destination file.

The readback verified both fixture files after the test removed its source. The fixture also
rejected a wrong claim and a malformed earlier report. Full-size readback and native indexed
Job reservation release remain open. Both production seeds continue on their existing images.

- [Published image receipt](image-receipt.json)
- [Native two-round receipt](native-verified.json)
