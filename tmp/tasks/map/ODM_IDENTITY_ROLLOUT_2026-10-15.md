# Shared Dagster identity-fix rollout

The approved rollout is complete. Both shared services and their run launchers use the verified
Job UID, metadata-retry, and canonical-source fixes. Both services have one ready replica and
zero restarts. Application queries, native contracts, source hashes, and preservation checks
pass. RGB and spectral quality holds remain.

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:c97901dd37fc88cd5b0d15f30bf28a07c5c55b868c2b7e3091afb43f19104b61
```

## Approved scope and actual sequence

The user explicitly approved the reviewed shared-service rollout and its brief UI and
scheduling outage. Both Deployments use `Recreate`. The previous image was `1d57a5f9`. Eight
server dry-run checks and both independent reviews passed before execution. The frozen review
packet SHA-256 is:

```text
486a4afd8c33166e114b13735e4cc2d3c83a3ecc9cc47f247092bd40081e39f4
```

Fresh checks confirmed exact Deployment specifications, mounted launcher data, source hashes,
and original object UIDs. No active Dagster run or live worker record existed. The daemon
paused at zero replicas. Its Pods stopped before the launcher ConfigMap changed. A second
active-run check passed through the webserver. The webserver then changed image and became
ready. Its mounted and loaded launchers matched the candidate before the daemon changed image
and resumed.

The final Deployment specifications differ only by container image. The daemon replica count is
restored to one. ConfigMap data differs only by launcher image. UID, complete-specification,
resource-version, and exact prior-value tests guarded the patches. Original rollback patches
and snapshots remain available.

| Service   | Pod UID                                | Container started UTC  |
| --------- | -------------------------------------- | ---------------------- |
| Webserver | `7b9b0466-6e76-47b7-86a1-0499f77eb230` | `2026-10-15T14:44:12Z` |
| Daemon    | `088d9a45-faa2-42eb-9b75-e7618174856d` | `2026-10-15T14:45:52Z` |

Both actual container image IDs match the complete candidate digest. Deployment and ConfigMap
UIDs remain unchanged. No standalone processor, controller, source record, or claim was
patched.

## Live qualification

All 553 executable Python source hashes match the frozen candidate. Exactly four modules differ
from the prior runtime. The image also contains 535 AppleDouble metadata files with Python-like
names. Every metadata file has the expected AppleDouble header and exact frozen-context hash.
They are archive metadata, not executable Python modules.

Six reviewed native probes pass with empty stderr. Both services exercise the UID contract,
canonical-source binding, and a TLS-validating read of the retained namespace probe Job. The
UID and catalog controls use isolated adapters and temporary local catalogs. They make no real
source or catalog writes. The SDK probe performs a real tenant Job read and preserves its UID.

The webserver returns HTTP 200 for the UI and server-info routes. Its GraphQL query reports
Dagster 1.13.18 and the configured `map_ingestion` repository. All seven required daemon
heartbeats are fresh and have zero errors. They share the replacement daemon's identity. Both
loaded and mounted run launchers use the candidate digest.

## Preservation

All 60 original claims retain their UIDs and complete specifications. All 16 protected RGB,
metadata, and controller Jobs retain their UIDs and specifications. Namespace-wide Job
retention is not claimed because unrelated Jobs have their own lifecycle.

Both 20-run snapshots remain exact, covering 40 unique prior run records. All five schedule and
sensor origins, types, and enabled statuses remain exact. Normal cursor and tick updates are
allowed. Shared batch approval and metadata files remain absent. The rollout admitted no ODM
batch or new processor.

All 1,774 RGB source inventory entries remain exact. Both prior RGB-related catalog records and
their related assets and products remain exact. Both spectral source inventories remain exact,
with 3,379 and 474 objects. All three spectral catalog records and their related records
remain. The retained spectral COG keeps its exact byte size, ETag, and version ID.

Both durable quality-hold manifests retain their original SHA-256 values. RGB remains at
`source_position_review_required`, with all three retry histories. Spectral output remains at
`odm_reconstruction_incomplete`. No held product was registered. The northeast RGB texture
artifact, spectral shot loss, and absolute-accuracy work remain separate open tasks.

## Diagnostic corrections and checks

The first immediate guard command returned nonzero before any patch. Its original stderr was
not captured, so its cause remains unproved. A separate read-only probe then confirmed idle
runs and workers. Automatic approval review rejected a proposed combined diagnostic-and-pause
retry as a possible guard bypass. That command did not run. The actual pause retained both
original idle assertions and passed before mutation.

The initial source audit counted AppleDouble metadata as Python modules. The corrected audit
validates each metadata header and hash before excluding it. The first state comparison also
used the wrong serialized cursor-field name. Dagster stores that field as `job_specific_data`.
The corrected comparison retains exact checks for every other serialized field. Failed check
outputs remain beside the final passing evidence. No runtime repair or guard relaxation was
needed for these diagnostic corrections.

The unchanged candidate already passed 5,316 main tests and 148 Dagster tests, with eight
expected main skips. Its native build, import verifier, and both code review axes passed. This
rollout adds actual service, contract, application, heartbeat, and preservation evidence. No
source code changed, so another build or full test run was unnecessary. Record changes pass
Markdown, local-link, whitespace, prose, and unrelated-file preservation checks.

Results: [release evidence](odm-identity-rollout-2026-10-15.json). Raw evidence:
`/tmp/ihv-odm-identity-rollout-1792056280033189000/execution-20261015T1438Z/`. The release does
not qualify raster quality or repair the local Mac SDK certificate chain.
