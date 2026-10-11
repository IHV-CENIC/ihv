# Map recovery with complete sequence state

The new encrypted backup passes complete East retention and exact-version readback. It contains
all 107 stored tables and explicit values for all 42 catalog sequences. The previous backup
remains retained. Complete isolated restore and application qualification remain open.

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

## Remaining qualification

The original isolated restore Job is `map-complete-restore4-20261011`, UID
`6b598433-d14e-4978-b446-96ead6a8e539`. It uses the new exact backup version, PostgreSQL 18.6,
temporary storage, no claim or Service, zero retries, and the original bounded deadline. Its
topology matches the reviewed earlier restore. Its source bytes match the method review. Server
admission passes without warnings. Launch is not recovery proof.

The restore must verify every retained artifact, all 42 sequence values and flags, all 107
table digests, catalogs, roles, settings, large objects, and real Map, STAC, and Dagster reads.
Private terminal evidence, native completion, clean backend stop, and source-preservation
checks must also pass. Regional promotion and writer fencing remain in their separate task. No
unchanged capture or restore retry is authorized by this record.

Private capture evidence is retained under:

```text
/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-map-sequence-complete-recovery/capture/
```

All 20 files pass byte and hash readback. Files use mode `0600`; directories use `0700`. The
inventory SHA-256 is `890e3aab4dc0af3ba7a4dae48fa02c2219e7e226f62ec90bfba1d77dafbdc943`. The
[earlier recovery record](map-complete-parallel-recovery-2026-10-11.md) retains prior failed
outcomes and completed table checks.
