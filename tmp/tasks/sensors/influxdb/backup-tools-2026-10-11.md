# InfluxDB backup tool upgrade

Date: 2026-10-11. Parent: prevent recurrence of the InfluxDB idle-shard queue gauge defect.

## Scope

Update the backup CLI and metadata restore-drill images before the production engine upgrade.
Use the pinned official 2.9.1 base and the existing namespace operator and registry Secrets.
Keep schedules, suspension flags, storage, retention, source data, and production database
images unchanged.

The full-backup CLI must back up both stock 2.7.12 and 2.9.1. The real restore-drill image must
read plaintext-token and hashed-token metadata snapshots. It must preserve the original
operator-token access and reject an invalid token. Require unchanged snapshot hashes and
complete scratch cleanup. These metadata checks do not replace complete retained-data recovery.

## Native build

The standard repository component builder prepares the archive and uploads it through the
existing S3 credential convention. A single native Kaniko Job builds the owner Dockerfile. Its
global deadline is 900 seconds, with no retries. Publication has a 300-second limit. The Job
mounts no production claim or service-account token.

Build Job UID: `1393a81f-b020-4667-971e-387f90db1ac4`. Pod UID:
`5961b7cd-8b38-4714-b29f-20db7ea32873`. Every init container and publisher exits zero. The
original Job reports `Complete`. Authenticated registry readback verifies the published digest:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-restore@sha256:6fc369004014e9e2b7261f439cac2a167e7aba5945961f1a9544d6da0c43da86
```

## Native acceptance and deployment

Acceptance uses a read-only retained full backup and temporary local copies. The fixture
creates one plaintext-token snapshot and one default hashed-token snapshot. Both use the same
original metadata and operator token. A deny-all external network policy contains the fixture.
All database servers use Pod loopback. No production data writes occur.

The first acceptance Job restores both pools but fails its scratch cleanup assertion. Its UID
is `0338eb5e-5594-4d11-be82-342a14781600`. The Pod UID is
`b19acd16-c029-4e40-9942-202ef56ae9a0`. The original Job remains failed. Its initial acceptance
script exits before exporting the file evidence. Terminal logs retain the two-pool pass and the
subsequent failed exit. No complete acceptance result is claimed for that run.

A smaller metadata-only fixture reproduces the cleanup failure in four seconds. Its Job UID is
`8a41c3a1-200a-4d46-8bbd-8b2410c75ac9`. It exports the failed result and file names before
exit. Two empty `gosnowflake-cgo` directories remain outside the owned work directory. A
separate native probe confirms server startup creates this directory. CLI and server version
commands create none. The directory remains after a clean `SIGINT` server exit. Its Job UID is
`d9b8d229-ac71-43b0-9507-6b6f379478a4`.

The existing regression now creates this real temporary-file pattern at server startup. It
fails before the fix. The fix scopes the server's `TMPDIR` to the owned per-pool work
directory. Existing cleanup then removes every child file. All 22 focused runtime tests pass.
No alert, credential, production storage, or scheduler change follows this cleanup failure.

The corrected native build Job UID is `d77c02d0-19c6-4eb2-9dcf-20c68e622d23`. Its Pod UID is
`f37f26c7-03ef-4d7b-9dee-ba9877d59a0a`. Every init container and publisher exits zero. The
original Job reports `Complete`. The corrected published image is:

```text
gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-influx-restore@sha256:32a27e1d26f96a54aa7fb863a38ebbefadc45fb62ebbeb818e88e1def9c4b56d
```

The corrected acceptance reruns the original full-copy fixture. Its Job UID is
`cf177a41-1c34-4454-8cde-b6a71fbf1d23`. The Pod UID is `c89e3cc2-55eb-4c02-85dd-7da54567e3dc`.
CLI 2.8.0 backs up both stock 2.7.12 and 2.9.1. Its binary SHA-256 matches the qualified stable
artifact. The image's script bytes match the final maintained script. Stock server version
readback reports 2.9.1.

The real drill restores both snapshot pools. Each contains one organization, three users, six
authorizations, and four buckets. The existing operator token authenticates. Both previously
usable tokens remain usable. Four previously denied tokens retain their denied responses after
hashing. An invalid operator token produces the expected failed drill. Positive and negative
checks both leave the scratch directory empty. Every snapshot hash stays unchanged. The 92
source backup files retain all original hashes before and after the fixture.

All acceptance init containers and the final container exit zero. The original Job reports
`Complete`. The host verifies all 11 exported files by size and SHA-256 before handoff release.
The private publication retains the expected negative-token failure separately from the
successful overall acceptance result. Earlier failed runs remain separate.

Both independent predeployment reviews pass. Guarded activation completes at
`2026-10-11T11:48:23Z`. All four CronJob UIDs and complete specifications match the captured
baseline before mutation. Each patch tests UID, current resource version, container name, and
previous image. Readback matches the exact expected specification after each patch.

The only changes are four tool image references and two existing registry pull-Secret
references. Both daily backup schedules and both weekly drill schedules retain their original
values. All four suspension flags remain false. Storage, retention, resources, placement,
credentials, and existing Jobs remain unchanged. This readback confirms activation. It does not
claim a future scheduled Job outcome. The production database upgrade remains open in the
parent task.

## Validation and evidence

Final `make all` passes 5,077 general tests and 148 Dagster tests. The 38 documented general
skips retain their exemptions. The source gate passes after the temporary-file fix. The final
image-reference change receives separate focused and lint checks. An initial test-fixture
string exceeded the lint limit. Splitting that string changes no fixture bytes, and the gate
passes afterward.

Private build controls, native results, terminal identities, and review receipts are retained
under `/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-backup-tools/`. The
native acceptance publication is under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-influx-backup-tools-native-v3/`.
These checks qualify backup tools and metadata recovery. The prior captured-copy qualification
retains the complete data comparisons. Current production recovery and engine rollout remain
open.
