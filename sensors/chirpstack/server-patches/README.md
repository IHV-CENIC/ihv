# ChirpStack server repairs

The live server uses `ihv/chirpstack:4.19.2-ihv.1` with the DevStatus and MQTT session repairs.
Deployment checks pass, including seven fresh stored uplinks. Complete regional recovery
remains open.

The DevStatus patch decodes the signed six-bit margin after masking its two reserved bits.
ChirpStack checks the original frame MIC before decoding MAC commands. The raw gateway archive
retains the original bytes.

The MQTT patch retains MQTT 5 and the configured Clean Start policy. Persistent sessions
request a maximum session expiry of 4,294,967,295 seconds. Clean sessions request zero expiry.
MQTT 5 otherwise defaults to zero expiry, even with Clean Start false. Wire tests inspect
CONNECT packets from the actual integration constructor. They check the protocol, client ID,
credentials, keepalive, and both expiry policies.

Build from a new directory on a Docker host with enough build memory:

```bash
./sensors/chirpstack/server-patches/build.sh /Users/ihv/chirpstack-build-new
```

The script checks upstream commit `9cebc094436f6bb532656c515db15777b3ca8d23`, applies both
patches, and builds the UI and server. Base images and Rust dependencies are pinned. The UI
uses the latest published generated API package, 4.19.0. The protobuf schemas do not change
between upstream 4.19.0 and 4.19.2.

The build runs two DevStatus tests and two MQTT wire tests before the release build. DevStatus
tests cover all 256 margin bytes, the captured packet structure, and MIC acceptance or
rejection with a test key. Fixtures contain no original device key.

The build uses two Cargo jobs and keeps the upstream release profile, including full LTO. An
isolated builder with 12 GiB memory completed the build. The Studio's 8 GiB Docker VM failed
during the release build. The candidate image was imported into the Studio with a complete
archive hash check. Existing upstream dead-code warnings remain outside the patches and are
retained in the build evidence.

Before deployment, preserve the base Compose file and record the candidate image ID. Change
only the ChirpStack image and restart only that service with its archive overlay. Verify the
running image, native uplinks, and stored measurements. Keep the ADR plugin and other
configuration intact. Preserve the old image and Compose file for rollback. Image rollback does
not undo database contents.

The actual candidate retains its MQTT session through an isolated broker restart. All 25
restored core table hashes match on PostgreSQL 18.6. PostgreSQL 18.6 qualification on a
restored fixture does not upgrade the live PostgreSQL 14 database. A production database
upgrade requires fresh source state and a controlled cutover. Full original-client traffic and
regional outage recovery remain separate gates.

See the
[deployment record](../../../tmp/tasks/storage/recovery/chirpstack-4192-deployment-2026-10-11.md),
the
[MQTT qualification record](../../../tmp/tasks/storage/recovery/chirpstack-mqtt-persistence-2026-10-11.md)
and the
[DevStatus incident](../../../tmp/tasks/sensors/chirpstack/packet-processing-defects-2026-09-09.md).
