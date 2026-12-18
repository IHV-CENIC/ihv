# ChirpStack server repairs

The ChirpStack 4.19.2 repair image includes DevStatus and MQTT session repairs for application
and gateway connections. See [Running image](#running-image) for the active Studio build.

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

Each build gets a new image tag, `ihv/chirpstack:4.19.2-ihv.3-<suffix>`. The suffix holds the
UTC start time, the first eight characters of a hash of the files in this directory, and six
random hex characters, for example `20261210T053000Z-1a2b3c4d-9f8e7d`. Builds of the same files
share the middle part. The script stops before the clone if that tag, the archive or the
receipt already exists. It saves the image to `/Users/ihv/chirpstack-build-new.tar`. It writes
`/Users/ihv/chirpstack-build-new.receipt` with the tag, image ID, platform, archive SHA-256,
upstream commit and that hash.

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

Before deployment, copy the receipt values into [Running image](#running-image) and preserve
the base Compose file. On the Studio, load the archive only when its SHA-256 matches the
receipt. Then check that the loaded image ID matches the receipt. Set the Compose image to the
new tag. Change only the ChirpStack image and restart only that service with its archive
overlay. Verify the running image, native uplinks, and stored measurements. Keep the ADR plugin
and other configuration intact. Preserve the old image and Compose file for rollback. Image
rollback does not undo database contents.

The actual candidate retains its MQTT session through an isolated broker restart. All 25
restored core table hashes match on PostgreSQL 18.6. PostgreSQL 18.6 qualification on a
restored fixture does not upgrade the live PostgreSQL 14 database. A production database
upgrade requires fresh source state and a controlled cutover. Full original-client traffic and
regional outage recovery remain separate gates.

See the
[deployment record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/chirpstack-4192-deployment-2026-10-11.md),
the
[MQTT qualification record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/chirpstack-mqtt-persistence-2026-10-11.md)
and the
[DevStatus incident](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/chirpstack/packet-processing-defects-2026-09-09.md).

## Running image

The Studio `chirpstack` service started this build at `2026-12-10T06:44:11Z`.

| Build field          | Value                                                                     |
| -------------------- | ------------------------------------------------------------------------- |
| Tag                  | `ihv/chirpstack:4.19.2-ihv.3-20261210T063237Z-5e086a83-dab679`            |
| Image ID             | `sha256:aa38eb3d29ad434bd7bece46e327663269d39b4925eadfba99c37fcc6585e88d` |
| Platform             | `linux/arm64`                                                             |
| Archive SHA-256      | `2746611a82a698cfc00f502bf0a0f795302fd6aad0007c986de7388aac2e41e6`        |
| Upstream commit      | `9cebc094436f6bb532656c515db15777b3ca8d23`                                |
| Patch inputs SHA-256 | `5e086a837f31f3c3a6925aeddd71a0197f8bfb7cf336c83eae6a585623798804`        |
| Build completed      | `2026-12-10T06:43:27Z`                                                    |

The isolated broker restart test delivered all seven queued uplinks once. On Studio, the UI
returned HTTP 200 and new uplinks reached InfluxDB, PostgreSQL, and ThingsBoard. The previous
tag `ihv/chirpstack:4.19.2-ihv.3` and image ID
`sha256:e98ba6491674bda47e18b401e7695f048f64d82c8562099cef44525e46fb5464` provide rollback with
the saved Compose file. See the
[rollout record](../../../tmp/tasks/sensors/chirpstack-fresh-build-20261209/README.md).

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
