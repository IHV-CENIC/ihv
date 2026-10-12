# Complete frozen East report readback

## Qualified scope

The retained East selection contains 70,221 current report versions and 194,249,053,121 bytes.
The continuation reads the remaining bodies and exits zero. Its final checkpoint covers every
selected name, exact version, length, ETag, SHA-256, and MD5. Independent destination-only
readback downloads and verifies the full checkpoint, compressed inventory, and all proof rows.
All 22,113 seed rows and 158,202,072,527 seed bytes match their retained proofs.

All 14 captured older versions now pass complete body reads, totaling 871,103,092 bytes. The
original reader covered ten small versions. One bounded East Job reads the four remaining
versions, totaling 870,502,895 bytes. It uses the existing pinned image and reviewed reader, 4
MiB/s, one CPU, 512 MiB memory, a ten-minute Job limit, and zero retries. It publishes no
object, mounts no persistent claim, and sends requests only to East. Its container exits zero.
No image build runs on the Mac or Studio.

| Reader               | Job UID                                | Pod UID                                |
| -------------------- | -------------------------------------- | -------------------------------------- |
| Full continuation    | `76d602ce-7f3b-483d-b80a-eace502002b3` | `d844f92d-2ac4-4033-8460-634755196b02` |
| Historical remainder | `3c011bfa-479e-49cf-8223-4c5a4907403c` | `1d966740-88d7-4fe7-824a-f3fed88c9c74` |

The full continuation exits zero at 04:29:45 UTC on October 12. The historical reader exits
zero at 04:26:53 UTC. Both readers complete without a container restart. The immutable
ConfigMaps match the qualified scripts. Reader SHA-256:
`049e7c2c8e56580f88cd276a04501263f24fd8d9ada3341a06d11725c8e13d04`.

## Preservation and cleanup

The earlier range reader's deadline failure and exit one remain recorded. No producer is
restarted after an observation timeout. Independent checks preserve all 56 original namespace
claim identities and specifications. Source objects, report versions, production routes,
Secrets, and schedules receive no changes.

Private evidence retains both terminal Jobs and Pods, complete logs, exact proof rows,
compressed inventory, historical hashes, original failure, and unchanged claims. Every copied
file and the copied inventory match their original bytes, lengths, and hashes before cleanup.
Normal UID and resource-version guards remove only the two completed Jobs and their Pods, the
historical ConfigMap, and the unused reader ConfigMap. All owned reader resources are absent.
No force deletion or persistent-claim deletion runs.

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-east-report-complete-readback/`.
Operational baseline: `6bb15c12644df36fe77ce7213873c539980a1efc`. The documentation baseline
advances to `1dd89f20a635dbe3925b7570d28b707de2bc34ad` after the independent notebook slice and
a separate formatting correction. Notebook code, saved output, and changelog entries remain
outside the readback slice.

## Validation and limits

All 71 focused report-reader tests pass. The first documentation lint fails on 13 notebook task
documents from the concurrent notebook commit. Separate commits correct prose formatting,
Python example formatting, and missing standalone headings. They preserve the existing prose,
table alignment, notebook code, and saved output. All 45 Python example blocks retain their
parsed syntax trees. Final documentation lint and prose checks pass. Independent Standards and
Intent reviews clear the frozen operational method and final records. The Standards review
first identifies mutable module loading and insufficient evidence-copy comparison. The final
verifier executes the same cached bytes that it hashes. The final cleanup checks copies against
their source files before deletion. Both original findings and corrected reviews remain
retained.

This closes complete body readback for the frozen East selection and all its captured older
versions. It does not prove current West parity or an atomic source snapshot. Central
completion and a sustainable update schedule remain open under the original migration task.
