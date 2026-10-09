# Isolated ChirpStack application recovery from East backups

On September 29, a Pod on `usra-sti-01.uah.edu` mounted the East CephFS backup claim read-only.
It had no West S3 credentials. A bounded transfer checked the byte count and SHA-256 of the
encrypted core PostgreSQL dump, Redis RDB file, and both Mosquitto persistence files against
the backup receipts. The four file names, sizes, and hashes are in
`/tmp/ihv-sections-1-2-20260929/chirpstack-app-restore/summary.json`.

An off-host Docker network with `internal: true` and no published ports held the restore. The
images came from the Mac Studio and matched its image IDs. PostgreSQL 14 accepted the core dump
without an error. Its restored database held 27 devices, one gateway, 11 applications, and 12
device profiles. Redis 7 loaded the RDB and answered `PING`; it held 3,198 keys at the first
check. Both Mosquitto 2.0.22 brokers loaded their saved files. The primary broker connected its
bridge to the archive broker.

The matching ChirpStack 4.19.0 image started with the restored PostgreSQL, Redis, and MQTT
services. The test used new local database credentials and an API secret. Its two US915 region
files and ADR plugin came from the Mac Studio, with broker addresses changed to the isolated
network. The test disabled the PostgreSQL integration because the archive database was outside
this application check. The restored broker expired four original saved clients before the
application started, including `ihv-chirpstack`. ChirpStack then connected with that client ID
and two region gateway client IDs. This establishes a new connection, not recovery of the
original saved session.

The web endpoint returned HTTP 200. A test API key created **only** in the restored database
let the matching REST API read 11 applications. A device-list request returned eight devices
for one application, matching the restored PostgreSQL count of eight. These API reads show that
the restored application can serve saved data through its normal interface.

This isolated check did not interrupt West or test an actual West outage, gateway traffic,
uplinks, downlinks, the PostgreSQL integration, or continuity of the expired MQTT session. The
database, Redis, and broker files were captured in sequence, so they are not one atomic cut. Do
not use this test as proof of full service failover.

The East reader Pod, local containers, volumes, and network were removed. Local ciphertext,
plaintext, configuration, and test API key files were removed. The evidence directory retains
the checked hashes, terminal states, logs, HTTP status headers, and a credential-free summary.

## PostgreSQL integration and gateway-frame check

A second isolated check used the same East claim through a new read-only Pod on `us-east`
compute. The Pod had no West S3 credentials or Kubernetes API token. Bounded transfers checked
the complete ciphertext hashes of the core database, raw archive database, Redis, and archive
broker files against their receipts. The test restored the core and archive databases into a
local PostgreSQL 14 instance. The core held 27 devices, one gateway, and 11 applications. The
archive held 299,740 application events, 338,922 gateway frames, and 299,753 native `event_up`
rows. Redis loaded 3,172 unexpired keys.

The matching ChirpStack 4.19.0 image ran with the restored databases and Redis. Its sanitized
test configuration enabled both MQTT and PostgreSQL integrations. An empty Mosquitto 2 broker
served the test, so this check did not restore the saved primary broker session. The Docker
network was internal and had no published ports. ChirpStack started, applied the PostgreSQL
integration schema migrations, and subscribed to the gateway MQTT topics.

Two gateway frames captured after the core and Redis snapshots were read from the live Mac
archive without changing it. Their payloads were each 99 bytes. Fresh SHA-256 values matched
the stored archive hashes before the frames were published **only** to the isolated broker.
ChirpStack accepted both as confirmed uplinks. It published the corresponding application
events and inserted two rows through its PostgreSQL integration: native `event_up` rose from
299,753 to 299,755. For the second frame, a separate subscriber on the test broker received a
143-byte downlink command from ChirpStack.

This proves the restored application can decode two retained gateway frames and write through
its PostgreSQL integration with West service endpoints unavailable to the test network. The
frames came from the live Mac, so the check still used West for test input. It did not test a
production West outage, live radio delivery, client-session continuity from the saved broker,
or replay behavior over a wider frame range. The core, Redis, and archive dumps were captured
at different times.

The temporary East Pod, Docker containers, volumes, network, and all local ciphertext,
plaintext, configuration, and frame files were removed. The live ChirpStack and archive
containers remained running, and the Mac checksum audit continued. A credential-free summary
and selected application log lines are under
`/tmp/ihv-sections-1-2-20260929/chirpstack-integration-restore/`.
