# SAM3 exclusion review, October 10

The bounded review is complete. All three exclusions remain. The next review is October 17. The
dates reflect original-workload attempts and recorded results. Ready status alone did not
change a date or qualify a node. The original incident causes remain unknown.

## Workload results

Five zero-retry Jobs used the maintained images and resources. Each had a 480-second native
deadline. The GPU Jobs retained the A10 selector, including on each excluded target. Neither
target nor the healthy control obtained a GPU. All three reached `DeadlineExceeded` without GPU
inference. The c5809 target lacks the current GPU product label. The c6017 scheduler event
reports insufficient GPU capacity. The control reports unavailable GPU capacity and memory.
These results do not prove that either node is faulty. Model load, GPU memory, and GPU output
parity remain unqualified. No broader node investigation or repeated attempt follows.

The dirt Job runs a CPU calculation, despite the target node's A100 hardware. The excluded SDSC
node and a healthy control both completed with exit zero. Each recomputed the complete
900-frame segment 0 for stream 0 with the original maintained script. Source-mask downloads,
checksums, dimensions, calculation, compression, and completion markers passed. Both output
arrays contain 5,109,590 bytes and have SHA-256
`a1bb524b2a761e3ea0cc9941fb37d0f6afd095a6a3df1a22eb5015af0a740084`.

The harness permitted only two derived output keys per Job. It redirected them to separate test
prefixes and prevented the existing completion marker from bypassing recomputation. Source
reads and marker input identities stayed unchanged. Native full-byte readback passed. An
independent reader verified all four exact object versions. Both markers match after
normalizing only the test output prefix. This qualifies one bounded CPU dirt segment. It does
not qualify GPU inference, every segment, annotation quality, or exclusion removal.

## Source and placement

The live pilot ConfigMap differs from the maintained script and prompts. Disposable immutable
inputs used the maintained versions. The existing live inputs remain unchanged. The original
incident and both source versions remain in retained evidence. No production mask, CVAT task,
workload controller, credential, or claim changes.

The registry retains every profile membership. Only these three reasons, evidence references,
and review dates change. Generated placement must remain identical. The weekly review input
must match those records. Its natural schedule and existing historical failed Jobs remain.

## Evidence and validation

The [result summary](sam3-exclusion-review-2026-10-10.json) records native Job identities and
exact output versions. Both CPU containers terminated with exit zero. The GPU Pod deletion
events retain no node assignment or container start. Normal UID and resource-version guards
removed all five terminal Jobs and their temporary immutable ConfigMap. Their Pods are absent.

A sixth temporary Job ran the weekly report with mounted-file hashes. Both hashes and the
complete report match the maintained inputs. The report has no overdue records on October 10.
The container exited zero. Guarded cleanup removed that Job, and its Pod is absent. The live
review ConfigMap retains its UID and unrelated data. The weekly CronJob UID and complete
specification remain unchanged.

All 14 focused registry tests pass with warnings as errors. Regeneration changes no workload
placement. Both operation and record review axes pass. Repository lint, type checks, prose, and
build pass.

The aggregate tests stop on a 120-second Mypy timeout in the Influx negative type contract. One
isolated retry passes in 101.90 seconds. The remaining main tests pass separately. Across these
runs, all 5,099 main cases finish: 5,061 pass and 38 skip. All 148 Dagster tests pass. This is
cumulative coverage, not a clean aggregate pass. The timeout cause remains unknown. No timeout,
assertion, or warning threshold changes. Reopen if a fresh focused run fails. No exhaustive
investigation or full-suite retry follows.

Private evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-sam3-exclusion-review/`.

See the [registry guide](../../../../k8s/config/README.md),
[original incident](../../../../k8s/monitoring/incidents/2026-09-30-sam3-node-exclusions.md),
and [earlier input synchronization](node-review-config-closeout-2026-10-10.md).
