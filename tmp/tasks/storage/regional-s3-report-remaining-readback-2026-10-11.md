# East report readback continuation

The original range reader reached its fixed data-read deadline on October 12 at 02:01:47 UTC.
Its container exited 1. The failure remains retained. Independent exact-version checkpoint
readback verifies 22,113 complete reports and 158,202,072,527 bytes. The frozen selection
contains 70,221 reports and 194,249,053,121 bytes. Full coverage remains open.

One continuation targets only the remaining 48,108 reports and 36,046,980,594 bytes. It skips
the verified complete bodies. The reviewed range reader and frozen inventory remain unchanged.
The Job retains a three-hour limit and zero retries. No deadline was extended on the original
Job.

The continuation Job is `regional-s3-report-remaining-east-20261011`, UID
`76d602ce-7f3b-483d-b80a-eace502002b3`. Its Pod UID is `d844f92d-2ac4-4033-8460-634755196b02`.
Native startup checks show one running container with no restart. Independent host readback
loads the same complete 22,113-row checkpoint and the unchanged inventory. All 56 recorded
claim identities and specifications match the earlier baseline.

The reader hash is `049e7c2c8e56580f88cd276a04501263f24fd8d9ada3341a06d11725c8e13d04`. Private
evidence retains the original exit, complete checkpoint proof, immutable manifest, created Job,
Pod, and independent startup gate.

Inspect this same Job after other work. Do not launch another reader because an observation
command times out. Full body coverage, remaining historical versions, Central multipart
completion, and the update schedule remain open.
