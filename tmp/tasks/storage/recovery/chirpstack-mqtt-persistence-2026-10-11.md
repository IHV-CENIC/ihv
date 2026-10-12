# ChirpStack MQTT persistence repair

The 4.19.2 candidate builds and retains its actual MQTT 5 integration session through an
isolated broker restart. All 25 restored core table hashes match before and after the
application run on PostgreSQL 18.6. Production still uses 4.19.0 and PostgreSQL 14. This slice
does not qualify complete regional recovery.

## Change and regression

The build pins upstream commit `9cebc094436f6bb532656c515db15777b3ca8d23` and retains the
DevStatus repair. The MQTT patch adds explicit session expiry to the existing MQTT 5
integration. Persistent sessions request 4,294,967,295 seconds. Clean sessions request zero.
Credentials, topics, QoS, and protocol remain unchanged.

Two tests inspect actual integration CONNECT packets with the locked rumqttc decoder. The
unpatched integration fails the persistent test with zero expiry. The clean-session control and
both DevStatus tests pass. The patched build passes all four tests and produces
`chirpstack 4.19.2` with the unchanged full-LTO profile.

The Studio's 8 GiB Docker VM fails both release build attempts from resource exhaustion. Two
Cargo jobs alone do not solve the final link failure. An isolated 12 GiB builder on Joseph's
Mac completes in 510.6 seconds under the fixed build limit. The resulting image is
`sha256:f874a3de9723efac50093d67572a8512bfca8a033930d4495528277f18dcfd66`. Its 47,223,050-byte
transfer archive passes a complete SHA-256 check before import. The tag is
`ihv/chirpstack:4.19.2-ihv.1`.

The latest published generated UI API package remains 4.19.0. Upstream SQL migrations and
protobuf schemas do not change between 4.19.0 and 4.19.2. Existing upstream Rust dead-code
warnings remain outside the patches. The full build logs retain those warnings without
suppression.

## Actual runtime check

The private East core backup decrypts with the existing recovery identity. The first restore
fails because the original `chirpstack` owner role is absent. The corrected fixture preserves
the source role attributes, owners, and ACLs. It uses a fixture-only password and restores the
complete dump on PostgreSQL 18.6.

Initial application starts fail because the cloned config lacks its environment bindings and
integration database. Corrected fixture endpoints use only the owned internal network. The
PostgreSQL integration stays enabled and applies its normal schema migrations to a separate
fixture database. Production data and endpoints remain unchanged.

The actual candidate subscribes with `ihv-chirpstack`. After application shutdown, a separate
MQTT 5 client finds that same persisted session without subscribing or publishing. The broker
then stops cleanly and restarts. The same presence check finds the session again. The candidate
restarts and all 25 core table hashes match. All fixture containers use one internal network
and publish no ports.

All four fixture containers stop with exit zero and are removed with their owned volumes. The
owned network is absent. Plaintext dump and cloned private configs are removed. All five
production source services retain their image IDs and start times. The isolated local builder
is also removed. The local Mantras preservation gate fails: its worker exits 1 at 02:40:41 UTC.
Docker reports no OOM kill. The other three local services retain their running state and start
times. This slice does not establish the worker exit cause. This observation is outside the IHV
task scope. It is not an IHV recovery gate or follow-up.

## Remaining work

Deploy only the qualified ChirpStack image with a preserved Compose rollback file. Verify its
actual running image, subscriptions, native uplinks, and measurements. The PostgreSQL 18.6
fixture does not perform a production database cutover. Original-client traffic, East recovery
during a West outage, and natural aged East/West pruning remain open. Do not repeat the
unchanged broker session scan.

Private build, runtime, failure, cleanup, and preservation evidence lives in
`../ihv-health-evidence/2026-10-11-chirpstack-mqtt-persistence` beside the repository. Report
continuation evidence lives in `../ihv-health-evidence/2026-10-11-report-remaining-readback`.
