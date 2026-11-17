# ChirpStack server repairs

The repair image is `ihv/chirpstack:4.19.2-ihv.3`, with DevStatus and MQTT session repairs for
application and gateway connections. The task record distinguishes image qualification from
production activation. Complete regional recovery remains separate.

The DevStatus patch decodes the signed six-bit margin after masking its two reserved bits.
ChirpStack checks the original frame MIC before decoding MAC commands. The raw gateway archive
retains the original bytes.

The MQTT patch retains MQTT 5 and the configured Clean Start policy. Persistent sessions
request a maximum session expiry of 4,294,967,295 seconds. Clean sessions request zero expiry.
MQTT 5 otherwise defaults to zero expiry, even with Clean Start false. Wire tests inspect
CONNECT packets from the actual integration and gateway-backend constructors. They check the
protocol, client ID, credentials, keepalive, and both expiry policies. Gateway-region settings
also need QoS 1, a fixed client ID and a persistent subscription group. The existing primary
broker queues QoS-0 source messages and upgrades outgoing delivery to the subscriber QoS.

Build from a new directory on a Docker host with enough build memory:

```bash
./sensors/chirpstack/server-patches/build.sh /Users/ihv/chirpstack-build-new
```

The script checks upstream commit `9cebc094436f6bb532656c515db15777b3ca8d23`, applies all three
patches, and builds the UI and server. Base images and Rust dependencies are pinned. The UI
uses the latest published generated API package, 4.19.0. The protobuf schemas do not change
between upstream 4.19.0 and 4.19.2.

The build runs two DevStatus tests, four MQTT wire tests and four FIFO tests before release.
DevStatus tests cover all 256 margin bytes, the captured packet structure, and MIC acceptance
or rejection with a test key. Fixtures contain no original device key.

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

## Gateway receipt continuity

`patch_gateway_backend_config` in `local_archive/config_edit.py` edits one region file. It
preserves radio settings, endpoints and credentials, and rejects ambiguous multi-region files
or unsafe identities. It sets QoS 1, Clean Start false and explicit client and shared-group
identities. A nonzero MQTT 5 session expiry in the server is also required. These settings
protect messages already accepted by the primary broker; they do not prove RF delivery.

For a controlled handoff, use a separate shared group from the running server. Establish the
candidate's fixed persistent subscription before stopping the old server. The temporary
subscriber must use manual acknowledgements so that no source packet is acknowledged and lost
during the handoff. With the broker's outgoing QoS upgrade, pending messages remain for the
candidate. The original server continues receiving its own group until its guarded stop. Never
put a temporary subscriber in the active server's shared group: it could consume a packet that
the running server then misses.

Qualify the actual image on an isolated broker, including subscriber disconnection and broker
restart, before activation. Record the image and configuration hashes, preserve rollback, and
restart only ChirpStack. Verify neighboring native uplinks, raw-to-application continuity and
unrelated container identities. Preserve the original raw frames and canonical timestamps; a
gateway-received historical packet is not automatically authorized for a backfill.

The [ATMOS investigation](../../../tmp/tasks/sensors/atmos-gap-fix-20261117/README.md) records
the timing analysis, constructor regression, broker controls and activation status. The seven
observed application omissions and the 706 unobserved gateway positions remain separate
cohorts. A durability repair does not assign every historical missing position to MQTT.

## Queued uplinks and CRC diagnostics

The ordering patch reserves FIFO positions by DevAddr before starting concurrent deduplication.
Duplicate copies share the earliest reservation, including when a later copy wins collection.
Deduplication still collects reception metadata concurrently. It reads the Redis collection
before its expiry, then processes each address in reception order. Other addresses remain
independent. MIC validation and frame-counter replay checks are unchanged.

Four focused tests cover reverse collector readiness, duplicate election, independent
addresses, cancelled reservations and non-data packets. The native server test must accept all
queued synthetic uplinks after disconnection and broker restart; receiving MQTT messages alone
is insufficient.

An explicit BAD_CRC gateway reception is excluded before application processing. It remains
available to the independent raw gateway archive. The Kona packet forwarder and MQTT forwarder
each have a CRC filter; both must permit invalid receptions for raw retention. Qualify the
application exclusion before opening those filters. Keep no-CRC forwarding off, preserve source
bytes and quality flags, and never treat a corrupted header as a verified device identity.
