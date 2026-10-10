# ChirpStack natural backups and retention: October 9

The October 10 [key qualification](chirpstack-key-convention-2026-10-10.md) supersedes the
pending 1Password step below. The existing `.env` and namespace Secret convention closes the
independent key-copy requirement. The original October 9 proposal remains as historical
execution evidence.

The natural core and service-state backup gates pass. Both Studio LaunchAgents report ten runs
and last exit code zero. Their logs list daily captures at the configured local times. The
latest core receipt completed at 08:10:12 UTC. The state receipt completed at 08:25:44 UTC.
Both installed backup wrappers match the maintained source byte for byte.

| File                                        | Encrypted bytes | SHA-256                                                          |
| ------------------------------------------- | --------------- | ---------------------------------------------------------------- |
| `chirpstack-20261009T081005Z.dump.age`      | 4241503         | 9a8ec09b1adb3f5febaebb75701ed9b96af1d1075b4a7927d21dd827d99a38c5 |
| `mosquitto-20261009T082005Z.db.age`         | 647189223       | c7d8b56690fb92585a0df43f6f250c1db7969f5f135241d199f99cb88ecf40dc |
| `mosquitto_archive-20261009T082012Z.db.age` | 471             | 24bc4cc62f60fe1da6ca7a6426a1dd68cab758d26747c5023a0de1f8d1e88eb4 |
| `redis-20261009T082004Z.rdb.age`            | 891761          | 3aee709307b60db267313726de1b0d61a8fd756325c13105ae9b6730ef0b3f7b |

An independent West reader downloaded all four complete S3 objects and matched each receipt's
length and SHA-256. It verified each selected object's owner-only ACL and anonymous HTTP 403.
The reader guarded its requests against another regional endpoint. It completed at 23:54:31
UTC.

A separate East-only reader mounted the existing East backup claim read-only. It had no West
credentials or service account token. All four complete file hashes and stored checksum records
matched. It completed at 23:56:12 UTC on `55m-ps.sox.net`. The files have owner UID 0 and
mode 0600. This required the existing root reader identity with all capabilities dropped. The
probe had read-only mounts and filesystem. It changed no stored files.

Natural East Job `chirpstack-archive-backup-east-29859810` completed at 23:33:24 UTC. Its owner
UID and scheduled-time annotation match the unchanged CronJob's 23:30 UTC schedule. It checked
the same core and state files. It removed zero aged East files. The claim remains Bound with
its original UID and complete specification. Both temporary readers use the qualified immutable
native image. Only those two completed Jobs received guarded cleanup. The natural Job,
schedule, claim, backup objects, and versions remain.

## Local retention and deployed cutoffs

Studio logs show local aged-file deletion. A fresh read-only check confirmed all 21 logged file
paths absent. The retained directories contain seven core files, seven archive files, seven
Redis files, and fourteen broker files. Each component retains October 3 through 9. These
deletions used the previously deployed calendar-day policy.

The installed local and West pruners differed from maintained source. They used calendar-day
cutoffs rather than full seven-day and ninety-day timestamp cutoffs. Five existing tests passed
full-duration boundaries, incomplete-set rejection, delete-marker rejection, and the known
privacy-canary exception. Both reviews cleared deployment of the maintained fixes.

The first guarded deployment attempt stopped before mutation because the existing mode was
0700, rather than the assumed 0755. Fresh metadata confirmed the original source hashes and
owner UID 503. The corrected reviewed operation preserved owner and mode 0700. It saved both
prior sources and replaced each script atomically after exact prior-hash checks.

| Installed script                    | Verified SHA-256                                                 |
| ----------------------------------- | ---------------------------------------------------------------- |
| `prune-chirpstack-local-backups.py` | 77f727f1a492059e3f74fa1fbb257556a352e919ac657f6ff56b2ab55a590efa |
| `prune-chirpstack-west-s3.py`       | db44a7f4321d68500526f5fd1ae85a5affa1367cfffca1fbcd83182527dcec78 |

Both deployed scripts passed a live dry run with zero candidates. This operation invoked
neither backups nor deletion. The next scheduled wrapper must verify the new pruners in use.
Previous sources remain at
`/Users/ihv/Library/Application Support/IHV/qualification-20261009-natural`.

## Remaining recovery gates

Independent 1Password escrow remains pending. The existing private recovery identity has mode
0600 and matches the qualified public recipient. The proposed item is
`IHV ChirpStack backup recovery` in the personal Private vault. The app is locked. Specific
approval to save the secret and an unlock are required before that step. No private identity
value was printed, saved in these records, or sent to a third party.

Aged East thirty-day and West ninety-day deletion remain untested. Live backup-alert delivery,
original broker client continuity, and East application recovery during a West outage remain
open. The captures are sequential, rather than one atomic snapshot. These ciphertext checks do
not prove a new archive restore, database consistency, application recovery, or a regional
outage. Preserve the earlier isolated restore results and every source claim.

See the [core backup runbook](../../../../storage/recovery/chirpstack-core-backup.md),
[state backup runbook](../../../../storage/recovery/chirpstack-service-state-backup.md), and
[archive runbook](../../../../storage/recovery/chirpstack-archive-backup.md).

Evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-09-chirpstack-natural-backups`.
