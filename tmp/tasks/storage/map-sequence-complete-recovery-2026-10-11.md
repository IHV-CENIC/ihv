# Map recovery with complete sequence state

Complete logical recovery is qualified for the retained Map snapshot. The encrypted backup
contains all 107 stored tables and all 42 sequence states. Full private East readback and
decryption pass. The final native restore passes every data and application check, exits zero
in all four containers, and stops cleanly. All temporary fixtures are absent. Production,
claims, and source Services remain unchanged. Regional failover keeps its separate task.

## Confirmed gap and correction

The earlier native dump contains 26 sequence values while the source catalog contains 42
sequences. The missing 16 belong to Tiger. The original count checker reproduces this gap from
the retained archive. Table capture and catalog parity were already qualified.

The changed capture reads every sequence's `last_value` and `is_called` with quoted schema and
sequence identifiers. It records strict value types, the source identity, catalog snapshot, and
capture time. Sequence state is not controlled by the row snapshot. Values are captured late,
after table verification, as PostgreSQL logical recovery requires. Source reads do not advance
sequences. The identifier-name map now comes directly from the catalog snapshot.

The isolated sequence test reads all 42 source states and verifies all 42 destination values
and flags. Negative values, false flags, and quoted identifiers pass. Five negative controls
reject missing, duplicate, wrong-identity, and invalid-type state. The original test Job
completes with both containers at exit zero and a clean database stop. Both fixtures are
absent. Both review axes clear the changed method.

## Retained capture

One changed-method Job captures and verifies all 107 tables, including 24 PgSTAC tables. Its
original Job UID is `cdfc9515-51e2-43e5-ba2b-8441c43e8333`. Its original Pod UID is
`f7797dc7-7d44-485b-91bd-039969de1298`. The native Job completes with exit zero. Its full
private East ciphertext readback and local decryption pass.

| Field                    | Retained value                                                     |
| ------------------------ | ------------------------------------------------------------------ |
| Bytes                    | 988,217,080                                                        |
| SHA-256                  | `a91dff0790df7e0a33dab0088116682f461695991d7665849c6b25492a02ad09` |
| East version             | `TNNbxGjvyjaxSj6ScQPnWZef4uIZCze`                                  |
| Receipt version          | `ee4pKbkIkeZoqsOiSTrFFohY6bD8ixC`                                  |
| Source snapshot          | `00000052-00008B17-1`                                              |
| Explicit sequence states | 42                                                                 |

The private bucket is `ihv-cenic`. The key is:

```text
_backups/map-complete-logical/v1/20261011/sequence-complete-1/aefa89ec-591a-48e3-98e0-8c30e4daf07a/complete-map-logical.tar.age
```

The source remains Ready and writable on PostgreSQL 18.6, PostGIS 3.6.4, and PgSTAC 0.10.0. Its
system identity, all 56 namespace claims, and both source Services remain unchanged. The
capture leaves no owned database session. Existing namespace Secrets supply credentials.

## Complete destination data and application checks

The fourth restore uses the new exact backup version on an isolated PostgreSQL 18.6 database.
It separately decrypts all 126 artifacts. All 107 table row counts and complete digests match,
including the 24 PgSTAC tables. All 42 sequence values and flags match. Catalog owners, grants,
settings, role passwords, and large objects match. The original application password, Map
boundaries and vector tile, authentication join, archived ChirpStack data, native STAC
collections and items, and native Dagster run and event stores pass.

The private terminal evidence has 71,900 encrypted bytes and SHA-256
`1bee7b1339d3f365671648eeb2939a06dceff6a5d0ccebef60f6c42d615444a4`. Its East version is
`oiEjjiWBwUYvVlFuDCQAunES9YISTrd`. Host-independent exact-version readback, private ACL,
decryption, and every one of its 12 evidence artifacts pass. The evidence key is:

```text
_backups/map-complete-logical/v1/20261011/sequence-complete-1/restore4-evidence/restore-evidence.tar.gz.age
```

The restore, Dagster client, and database containers exit zero. The database stops cleanly. The
STAC application logs graceful shutdown, then its wrapper exits 143 after the intentional
SIGTERM. The original native Job fails. Preserve that failure; do not call it native terminal
success. Production, all 56 claims, and both source Services remain unchanged. No owned source
session remains.

Two concurrent complete JSON events share one log line. A strict JSON stream decoder recovers
all 115 complete records, including every table result. It changes no log bytes or data proof.
The new event writer serializes concurrent records. Its actual function passes a 400-record
concurrency check.

## Bounded shutdown correction

The corrected wrapper requires a completed rehearsal and a live API process before its
intentional stop. Only that normal-stop branch accepts exit 0 or 143. Unexpected child status,
premature exit, failed rehearsal, and external signals remain failures. Cleanup preserves the
failure result.

One native test uses the pinned STAC 7.1.0 image and its real Uvicorn launcher with a minimal
ASGI fixture. It reproduces the old wrapper's exit 143 and verifies the corrected wrapper's
exit zero after graceful shutdown. Negative controls reject child exit 17, premature exit zero,
and a failed rehearsal. The original test Job completes with exit zero. Shell syntax and
ShellCheck pass. Both review axes clear the change. Application data check comes from the full
fourth restore, not the minimal launcher fixture.

The fifth restore is `map-complete-restore5-20261011`, UID
`ed32d6ee-5b31-493e-b300-0f136386a67f`. It uses the same retained backup, image versions,
topology, resource budget, namespace Secrets, deadline, and zero retries. Only the shutdown
wrapper, event serialization, and unique private evidence key change. Every data, application,
and source-preservation gate remains required. The original fifth Job now completes with all
four containers at exit zero. Independent evidence readback and clean shutdown pass.

The completed capture, fourth restore, and shutdown-test Jobs, Pods, and ConfigMaps are absent.
Normal deletion uses exact UID and resourceVersion preconditions. No claim is removed. The
fifth original restore is also absent after its completed check. Regional promotion and writer
fencing remain in their separate task. No unchanged retry follows a terminal failure.

Private data and failure evidence has 24 files under:

```text
/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-map-sequence-complete-recovery/restore4-data-and-terminal/
```

Its inventory SHA-256 is `7de935243cfecadd52e98ed9f7d9311379691f968de760c560065348cd7a1ffb`.
The shutdown-method inventory is
`03abc9b69eca22fcb3a84acdd3a505d6b09b2dc6721b4d663a3e2d9c5901cd0e`. The settled-fixture
inventory is `f7858fce39b17830133489d8781e2ed7bc5382dfc33474732f0d9e1e8235109c`.

Private capture evidence is retained under:

```text
/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-map-sequence-complete-recovery/capture/
```

All 20 files pass byte and hash readback. Files use mode `0600`; directories use `0700`. The
inventory SHA-256 is `890e3aab4dc0af3ba7a4dae48fa02c2219e7e226f62ec90bfba1d77dafbdc943`. The
[earlier recovery record](map-complete-parallel-recovery-2026-10-11.md) retains prior failed
outcomes and completed table checks.

## Final native completion

The original fifth restore Job completes with all four containers at exit zero. It repeats
every 107-table, 42-sequence, catalog, role, setting, large-object, and native application
gate. Its database and STAC process stop cleanly. The STAC log contains the guarded stopped
marker. The source remains Ready and writable with its original identity, all 56 claims, both
Services, and zero owned source sessions.

Its private terminal evidence has 71,909 encrypted bytes and SHA-256
`f7545f92d1ec21e93d12138750bd2ffc36f9a0bce134c77b124d64b97fda08e8`. The East version is
`sAemakpGy2DCgR.MWh-6wGVpaYhGxd-`. Host-independent full exact-version readback, private ACL,
decryption, and all 12 evidence artifacts pass. The key is:

```text
_backups/map-complete-logical/v1/20261011/sequence-complete-1/restore5-evidence/restore-evidence.tar.gz.age
```

The full native result is retained in 23 private files. Its inventory SHA-256 is
`30cb14aec55c1a564933e03a80f8468f04313d6bacaab7faa127de65f77032dc`. The final cleanup inventory
is `2fb53ce471fac796737f063c27ba1c43bfb3fe2bdc61b6d7a638c5569e9f78dc`. The original fifth Job,
Pod, and ConfigMap are absent after normal guarded deletion. Fresh source preservation checks
pass after cleanup.

Complete logical recovery is qualified for this retained snapshot. The parent task is complete.
Regional promotion, writer fencing, production routing, and later-data reconciliation keep
their separate task. Earlier failed Jobs retain their original outcomes.
