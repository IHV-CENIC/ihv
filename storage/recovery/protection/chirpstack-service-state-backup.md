# ChirpStack Redis and MQTT state backup

The Mac Studio runs `com.ihv.chirpstack-service-state-backup` at 01:20 local time each day. Its
maintained source is
[`run-chirpstack-service-state-backup.sh`](../../macos/run-chirpstack-service-state-backup.sh).
The job captures the Redis RDB file and the persistence files of the primary and archive
Mosquitto brokers. It encrypts each stream with the same age recipient as the PostgreSQL
backups. It keeps local encrypted files under
`~/Library/Application Support/IHV/service-state-backups/` and copies them to private West S3
under `ihv-cenic/_backups/chirpstack_state/`.

The script asks Redis to complete a new background save and checks its status before reading
the RDB file. It sends SIGUSR1 to each broker to force a new persistence write, then checks
that the file changed and no `.new` file remains. It compares the source file SHA-256 before
and after encryption. If a save replaces the file during the read, the script removes the
partial file, waits 10 seconds, and reads again, up to three reads. Each run logs its UTC start
time. For each selected encrypted file, it checks a full West S3 byte readback and anonymous
HTTP 403 before it writes the success receipt at
`~/Library/Application Support/IHV/chirpstack-service-state-backup-state.json`. The script
retries completed local files after an upload failure. See the
[Redis persistence guide](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
and [Mosquitto configuration manual](https://mosquitto.org/man/mosquitto-conf-5.html) for the
source snapshot behavior.

The script writes its receipts through the adjacent
[`write-chirpstack-backup-state.py`](../../macos/write-chirpstack-backup-state.py) helper.
After a success, it runs the adjacent
[`prune-chirpstack-local-backups.py`](../../macos/prune-chirpstack-local-backups.py) and
[`prune-chirpstack-west-s3.py`](../../macos/prune-chirpstack-west-s3.py) scripts. Copy all four
files into `~/Library/Scripts/ihv` on the Studio. Without the helper, each run fails and writes
no receipt.

The hourly `chirpstack-archive-backup-east` Job copies the encrypted files to the
`chirpstack-archive-backup-east` CephFS claim. It requires the latest Redis and both broker
files to have the same UTC backup day. It checks the recorded SHA-256 of all three before it
reports success. The independent read-only Job checks every East ciphertext without West
credentials.

## Current recovery gates

The October 10 qualification closes the independent key-copy requirement through the existing
`.env` and namespace Secret convention. The same identity decrypts ChirpStack and alert-audit
backups. Natural core and service-state runs and natural use of the corrected local retention
policy also pass. Natural backup failure and recovery alerts pass SMTP acceptance. The regional
recovery task closes under our October 12 acceptance scope. West-outage drills, complete
original-client continuity proof, and natural aged East/West pruning proof are not required.
These omitted checks are not reported as passed. Existing captures, retention, alerts, recovery
keys, and verification procedures remain in use. See the
[acceptance closeout](../../../tmp/tasks/storage/recovery/regional-acceptance-closeout-2026-10-12.md)
and
[shared-key qualification](../../../tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).

## September 29 manual proof

The first manual capture produced these private encrypted files:

| Component      | File                                        | Encrypted bytes | Ciphertext SHA-256                                                 |
| -------------- | ------------------------------------------- | --------------: | ------------------------------------------------------------------ |
| Redis          | `redis-20260929T113720Z.rdb.age`            |         882,921 | `370c70d7668879051da89b88950f4e9eff542766886cefa167497c85e3dd19ac` |
| Primary broker | `mosquitto-20260929T114230Z.db.age`         |     514,991,082 | `2ebd899b137ff9b28d76205f7341759843f684065511e728b9cbf2ba3bbad636` |
| Archive broker | `mosquitto_archive-20260929T114230Z.db.age` |             471 | `497e9d15425c766a52df3cf160650c96934af5e93f87bc33b7a2c94f7fd6a021` |

Each file passed full West S3 readback and an anonymous HTTP 403 check. A read-only East Job
checked all three hashes. An East-only Pod on `usra-sti-01.uah.edu` served all three files
without West credentials. Their hashes matched the Mac files. The Redis RDB checksum passed and
an isolated, networkless Redis 7.4.5 container loaded 3,281 keys; six had expired by the East
restore. Isolated, networkless Mosquitto 2.0.22 containers loaded both East broker files. The
primary broker reported 641,255 stored messages. These checks prove that the copied snapshot
files can load. They do not test client sessions, live message delivery, or a service failover.

The installed Mac script matches the maintained source SHA-256. Its manual rerun selected these
files and completed West S3 readback with a `status: ok` receipt at 12:02:54 UTC. The
LaunchAgent is loaded in `gui/503`. This rerun used the existing daily files; the first
scheduled capture is still pending. The Mac watchdog now checks this receipt and the core
database receipt with the raw archive receipt. All three checks passed at 12:09 UTC. The shared
backup heartbeat returned HTTP 204. A subsequent Job from the cluster backup deadman template
passed with no failed checks; its terminal Job, Pod, and log are in the evidence directory.
This verifies the health check path. Notification delivery for a new failure remains untested.
The first natural hourly East copy after deployment completed at 12:31:08 UTC and verified the
Redis and two broker files. Its terminal Job, Pod, and log are in the evidence directory.

## East-only client recovery check

On September 29, a separate read-only East Pod supplied the same three encrypted files to a
recovery workstation. Their complete ciphertext hashes matched the table above. A direct
`kubectl exec -- cat` of the 514,991,082-byte primary broker file exited zero after only
262,733,824 bytes. We instead read that file in bounded chunks and verified its full byte count
and SHA-256 before decryption. The maintained
[`stream_k8s_file_verified.py`](../../scripts/chirpstack_readback/stream_k8s_file_verified.py)
helper now performs that check for a named Pod file. Supply the expected size and hash from a
trusted backup receipt:

```sh
.venv/bin/python storage/scripts/chirpstack_readback/stream_k8s_file_verified.py \
  --namespace ihv-cenic --pod EAST_READ_ONLY_POD \
  --source /archive/chirpstack_state/FILE.age \
  --output /private/recovery/FILE.age \
  --size EXPECTED_BYTES --sha256 EXPECTED_SHA256
```

The helper retries a short chunk even if `kubectl` exits zero. It publishes the local file only
after the complete hash matches. A live run against the East Redis file matched 882,921 bytes
and `370c70d7668879051da89b88950f4e9eff542766886cefa167497c85e3dd19ac` with mode `0600`.

The restored Redis 7.4.5 answered a client PING. It reported 3,224 keys after 57 had expired. A
client wrote a probe key and requested a background save. After a Redis restart, the client
read the key back.

Separate MQTT clients published and received messages through each restored Mosquitto 2.0.22
broker on an internal Docker network. Each broker stored a new QoS 1 persistent client session.
After the clients went offline, each broker queued a message. Both clients received their
messages after a broker restart. The primary broker's first reconnect preceded its listener
startup. A retry received the queued message. The primary saved state contained 641,255
messages. The archive saved state contained 51.

The primary broker expired four original saved clients during restore, including
`ihv-chirpstack`. This exercise did not establish continuity of those sessions. It did not test
the real ChirpStack client or simulate a West outage. The temporary East Pod, isolated
containers, volumes, network, and local ciphertext and plaintext copies were removed.

The client check records are under `/tmp/ihv-sections-1-2-20260929/state-client-recovery/`. The
helper's live check is under `/tmp/ihv-sections-1-2-20260929/verified-stream-helper/`.

An
[isolated application check](../../../tmp/tasks/storage/recovery/chirpstack-application-recovery-2026-09-29.md)
combined these East state files with the East core database dump. The matching ChirpStack image
started and served authenticated application and device lists. The primary broker expired the
original saved `ihv-chirpstack` session before the application connected again, so session
continuity remains unproven.

The evidence and temporary probe manifests are under
`/tmp/ihv-sections-1-2-20260929/core-backup/` on the recovery workstation. This directory is an
evidence record, not durable backup storage. The private age identity is on the recovery
workstation and Studio with restricted permissions. The independent namespace Secret copy
passes October 10 core-dump decryption. Use the
[key recovery procedure](chirpstack-archive-backup.md#recovery-key-copies) for the shared
identity. 1Password is optional. Service-state restore and application failover remain separate
checks.

## Recovery limits

The three files are captured in sequence. They are not one atomic snapshot. Restore each
service in isolation first. Verify the Redis RDB checksum and start the matching Redis version.
Start matching Mosquitto versions with the saved persistence files, then test the original
clients, subscriptions, and application behavior before returning traffic. Keep the source
broker and Redis volumes untouched during recovery. Outage exercises and natural aged East/West
deletion observations are not closeout requirements under our October 12 scope. Keep existing
backup and alert checks active. Natural Mac runs and earlier local aged deletion passed the
October 9 qualification.

## October 9 natural capture qualification

The 01:20 local schedule captured Redis and both MQTT persistence files. Its success receipt
completed at 08:25:44 UTC. Independent readers matched all three complete ciphertexts from
private West S3 and the East-only claim. The natural run gate is closed.

Local aged deletion is verified. Both maintained timestamp pruners are now deployed with
private permissions and successful dry runs. At this checkpoint, the next natural use of those
fixes, aged regional deletion, the independent key copy, alert delivery, original client
continuity, and application outage recovery remained open. See the
[qualification record](../../../tmp/tasks/storage/recovery/chirpstack-natural-backups-2026-10-09.md).

## October 10 natural retention qualification

The scheduled service-state run completed at `08:26:29 UTC` with exit zero. It used both
installed full-duration timestamp fixes. Its log records exactly five eligible local removals,
including the October 3 Redis and two MQTT ciphertexts. Fresh absence checks match every logged
path. The other 30 earlier files remain unchanged. All five current backup ciphertexts match
receipt sizes and retain mode `0600`.

West pruning ran with zero eligible versions. The natural retention gate is closed. Later
October 10 checks close the independent key and alert gates through the existing `.env` and
namespace Secret convention. See the
[shared qualification](../../../tmp/tasks/storage/recovery/shared-archive-key-2026-10-10.md).
Aged West and East deletion, original client continuity, and application outage recovery remain
open. This check adds no independent regional ciphertext readback. See the
[retention record](../../../tmp/tasks/storage/recovery/chirpstack-pruner-natural-qualified-2026-10-10.md).
