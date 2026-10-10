# ChirpStack archive restore probe, September 28

## Scope

The Mac Studio stores the live `chirpstack_integration` database in the local `postgresqldata`
Docker volume. This database holds the raw application MQTT envelopes, gateway frames, and
delivery ledger. The archive service still receives new uplinks.

The database measured 2,042,266,403 bytes before the probe. We streamed a consistent PostgreSQL
14 custom-format dump into `pg_restore` in a disposable PostgreSQL 14 container. The restore
container had no Docker network attachment, a separate Docker volume, one CPU, and a 2 GiB
memory limit. The probe wrote no dump file to the Mac or its unencrypted external disk. The
live database and archive services stayed available.

## Readback

`pg_dump` and `pg_restore` both exited successfully. The restored database contained:

| Table                             | Rows at dump snapshot |
| --------------------------------- | --------------------: |
| `ihv_archive.application_events`  |               295,331 |
| `ihv_archive.gateway_frames`      |               333,864 |
| `ihv_archive.deliveries`          |               886,032 |
| `ihv_archive.delivery_attempts`   |               999,233 |
| `ihv_archive.sink_configurations` |                    27 |
| `public.event_up`                 |               295,344 |

The live database continued to accept uplinks during the restore. A live query limited to the
restored maximum application `captured_at` and gateway frame ID returned exactly 295,331 and
333,864 rows. We compared every row in those raw archive ranges. The ordered fingerprints
include identity, source timestamp, MQTT metadata, the stored SHA-256, and a fresh MD5 of each
raw payload. They matched between the live and restored databases:

| Raw table          | Live and restored SHA-256 fingerprint                              |
| ------------------ | ------------------------------------------------------------------ |
| Application events | `d30302627533904100fbd3440b4bb97c545b873dc51f4500fe45f58e0b585254` |
| Gateway frames     | `947a195fc7c122a3ad40bd3f270eaa9c39f6d7c536e478f95663310b011da009` |

We removed the disposable restore container and volume and verified their absence. The live
PostgreSQL, archive, and replay containers kept their original IDs and remained running. The
two pre-existing local `rclone` processes remained present.

## Encrypted copy and off-host restore

A second consistent dump was encrypted on the Studio with `age` before it reached the external
disk. The public recipient is in
[`chirpstack-archive-backup-recipient.txt`](../../../../storage/recovery/chirpstack-archive-backup-recipient.txt),
SHA-256 `ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6`. The private
identity stays on a separate workstation at `~/.config/ihv/archive-backup/identity.agekey`,
mode 0600. We did not copy it to the Studio or S3. We checked the Studio external volume UUID
before writing ciphertext outside `IHV-UPLOAD`.

The encrypted file is `chirpstack_integration-20260928T182152Z.dump.age`. It has 281,906,352
bytes and SHA-256 `c3d02fbba8f26342b8ae1133e5c823e37b2f8db521e944997eb77c7ca4fba85a`. A
matching copy is in the versioned West S3 bucket at
`ihv-cenic/_backups/chirpstack_integration/`. We overrode the `public-read` remote default with
a private object ACL. The stored ACL grants only its owner access, and an anonymous HEAD
request returned 403. A full S3 byte readback matched the SHA-256 of the external file.

We copied the stored ciphertext to a separate workstation through UniFi Teleport. Its SHA-256
matched before decryption. PostgreSQL 18 there rejected the source database locale
`en_US.utf8`. We created an empty local database and restored into it. The restore finished
with 295,391 application events, 333,930 gateway frames, and 295,404 native `event_up` rows.
The live source, bounded to the restored maximum capture time and gateway frame ID, had the
same two raw-table counts. After rendering timestamps in UTC on both servers, the full
raw-table fingerprints matched:

| Raw table          | Live and off-host restored SHA-256 fingerprint                     |
| ------------------ | ------------------------------------------------------------------ |
| Application events | `f174ceb5f5b919c40d02c03d8a8568011e55d4959517198039aa213eae211bb8` |
| Gateway frames     | `2a9b482bc1c982b7ebd4e790a8468a50ac8bd851f3e4202de23bac57bf4b7b95` |

We removed the local restore instance and temporary ciphertext after verification. The archive
database on the Studio and the Tailscale file move continued running.

The daily LaunchAgent later completed a fresh encrypted dump from internal staging to S3 after
a manual kickstart. Its stored file is `chirpstack_integration-20260928T184632Z.dump.age`,
282,050,126 bytes, SHA-256 `effb61aced299209660654773e4186374bb76a5ec746a642a70febbd08de955f`.
Full S3 byte readback passed, the agent exited 0, and the production containers stayed running.
This later file has byte-readback proof. The off-host PostgreSQL restore above used the first
stored copy.

## Remaining protection work

The East CephFS copy of `chirpstack_integration-20260928T182152Z.dump.age` was streamed from a
temporary Pod that mounted only the East claim read-only. The Pod had no West S3 credentials or
Kubernetes API token. The local ciphertext had 281,906,352 bytes and SHA-256
`c3d02fbba8f26342b8ae1133e5c823e37b2f8db521e944997eb77c7ca4fba85a`. We decrypted and restored
it into a separate PostgreSQL 18 instance that listened only on a Unix socket. `age` and
`pg_restore --exit-on-error` both exited successfully. The restored database held 295,391
application events, 333,930 gateway frames, 886,212 deliveries, and 295,404 native `event_up`
rows. Full application and gateway fingerprints matched the earlier off-host restore:
`f174ceb5f5b919c40d02c03d8a8568011e55d4959517198039aa213eae211bb8` and
`2a9b482bc1c982b7ebd4e790a8468a50ac8bd851f3e4202de23bac57bf4b7b95`. We stopped and removed the
local instance and ciphertext, and deleted the temporary Pod. This is an East-origin restore
without West credentials on the source Pod. It does not simulate a West outage.

The encrypted external, versioned S3, and East CephFS copies passed byte readback. The external
and East copies passed off-host restores. Verify a natural daily run. Retain the recovery
identity outside this single workstation. Set retention and alert limits. Test West
unavailability and cover the ChirpStack core database and broker volumes in the broader
recovery plan. These probes restored only `chirpstack_integration`.
