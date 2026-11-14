# IHV-CENIC ChirpStack Forwarder for Sage

> **Canonical source:**
> [`ihv-cenic1/sage-lorawan`](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan). This
> directory keeps integration guidance. The superseded staging application has been retired.

The production Sage app subscribes H02A to the existing IHV-CENIC ChirpStack MQTT uplink topic
and republishes decoded measurements through PyWaggle. ECR version `0.2.7` runs as job `5871`,
with physical units, canonical field metadata, and the documented sensor sentinel policy. The
November 13 readback confirms fresh cloud delivery. The separate inventory-only Tracker
deployment also runs `0.2.7` after its separate native qualification on November 13.

The patched local loader is now active with one consumer and prefetch 250. Independent
ChirpStack source checks verify all 142 fresh local observations exactly. The waiting queue
clears, and the configured rule query succeeds. All 431,205 captured backlog messages have a
verified durable archive. Eligible-history backfill is running with unchanged two-day retention
and strict capacity stops. Older originals remain archived. Seven cloud-returned text values
omit source carriage returns, while the local database preserves them exactly. The central
query stage remains unverified. See the [local recovery guide](H02A_INFLUX_RECOVERY.md) and
[fresh delivery record](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/fresh-delivery.md).

## Current design

The two deployed modes have distinct responsibilities:

- **Forward mode** reads `application/+/device/+/event/up` from the IHV-CENIC MQTT broker and
  publishes each decoded scalar as a Sage measurement. It preserves the source timestamp and
  LoRa identity metadata and acknowledges MQTT only after publication succeeds.

- **Tracker mode** reads the existing IHV-CENIC ChirpStack v4 inventory and live MQTT uplinks.
  It then creates or refreshes Sage sensor-hardware, LoRaWAN-device, and H02A connection
  records. It does not publish measurements.

Tracker mode does not install another ChirpStack server or copy device root or session keys. It
does not alter device codecs or change gateway packet forwarding. IHV-CENIC ChirpStack remains
the sole owner of the current device configuration and sessions. A future standalone Sage
ChirpStack could receive the same gateway packets independently.

A complete authenticated inventory read on 2026-09-01 found 27 configured, enabled IHV-CENIC
devices. Tracker runs that full inventory sweep at startup. Sage registration therefore does
not wait for the next reporting interval of every device.

## Portal behavior

Tracker registration appears under the H02A **LoRaWAN Devices** inventory, not the conventional
**Sensors** list. In **Latest Records**, the **Sensor** column reads optional `meta.sensor`,
while **LoRa Device Name** reads `meta.deviceName`. The official Sage LoRaWAN Listener does not
publish `meta.sensor`, and neither does this forwarder. A blank Sensor cell beside a populated
LoRa Device Name is therefore expected. Tracker adds inventory records and does not rewrite
existing measurement metadata.

## Tracker credentials

H02A holds both Tracker credentials:

- Dedicated ChirpStack API key `ihv-cenic-sage-h02a-tracker` is non-admin, read-only, and
  scoped only to the IHV-CENIC tenant. H02A mounts its value from Secret
  `ihv-cenic-chirpstack-api`, key `api-key`. The canonical project also keeps that value in its
  ignored mode-`0600` `.env` for operator recovery.

- Secret `django-token`, key `token`, holds the separately supplied Sage node-auth credential.
  Tracker needs it because the Sage Auth LoRaWAN device endpoint uses `NodeAuthMixin`. The
  LoRaWAN connection endpoint uses the node-owned variant, and the official Tracker
  authenticates those writes with `Authorization: node_auth <token>`. A normal Sage user token
  cannot replace it.

The rollout did not copy the existing development API key to H02A. The name `django-token` is
only a shared convention between the Sage official Tracker deployment and the IHV-CENIC
deployment. The authentication requirement is the node-auth token itself.

The deployed manifest is
[`deploy/tracker-deployment.yaml`](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan/-/blob/main/deploy/tracker-deployment.yaml).

## Validation and operations

Run development and release checks from the canonical repository:

```bash
cd sage-lorawan
make all
```

The canonical Dockerfile uses the digest-pinned IHV Python 3.14.7 Alpine base. Jenkins build
`9` publishes version `0.2.6` from reviewed source `df193ac`. Its manifest-list digest is
`sha256:5b6844902e7d5c552e6b07d8cee2e39a1a4f36eb4da79b88eb2bdb7172fa4a42`. Both published
images pass CLI checks and retain exact source hashes. ARM64 runs natively. AMD64 uses local
Docker emulation. Hosted pipeline `92751` and all 36 source tests pass.

The accepted `0.2.5` image remains unchanged. On November 12, the published `0.2.6` ARM64 image
passes a native H02A dry-run canary. It runs for 664.5 uninterrupted seconds, with 62 decoded
uplinks, 478 measurements and zero warnings, errors, invalid sentinels or restarts. The owned
Pod and MQTT session are cleaned up. This qualifies forward mode, MQTT and filtering. It does
not qualify cloud admission, production delivery or Tracker mode.

At the November 12 check, activation remains blocked. The node InfluxDB repairs restore health,
queries and scheduling. Job `5792` runs again in namespace `ses`, with zero restarts at the
bounded readback. The public H02A query returns no recent records. Separately, the local loader
fails on expired batches. Preserve all queues and require independent destination proof. No
`0.2.6` production job is submitted. Build and publication belong to the canonical repository.
See the [canary record](../tmp/tasks/dev/sage-canary-2026-11-12/README.md).

On November 13, fresh cloud readback passes on `0.2.5`: 46 measurements retain the required
source identity. A one-minute window from the earlier empty period now returns 36 records. The
historical cause remains unknown. This clears the cloud delivery blocker. The local loader's
retention failure remains a separate issue.

A separate November 13 check reproduces unsafe acknowledgements in the exact local loader image
after rejected database writes. The loader is paused at zero replicas. Its queue retains
408,716 records at the bounded readback. The database, production writer and Tracker keep their
original containers. Follow the [local recovery gates](H02A_INFLUX_RECOVERY.md) before
restoring a consumer. This containment does not block independent Sage cloud qualification.

The fresh November 13 canary fails its zero-error gate. It processes 73 uplinks and 536 dry-run
measurements, but logs two rejections for decoded objects without scalar measurements. It has
zero restarts, invalid sentinels or warnings. The owned Pod and MQTT session are cleaned up.
Keep activation blocked pending source-correlated evidence and a passing canary. Do not rerun
the canary to seek a quiet interval. Production and Tracker remain on `0.2.5`.

The archive identifies both canary rejections as deliberately empty SDI-12 device 4 FPort 6
events. Canonical commit `ecbb0d2` fixes their filter ordering in candidate `0.2.7`. Both exact
events now filter normally. Nearby FPort 2 outputs retain exact hashes. All 40 tests, lint,
native image build and CLI smoke pass. Other empty objects remain invalid.

Candidate `0.2.7` requires publication and a passing live canary before cutover. The canary
must also exercise at least two known unsupported-port events without errors. Preserve the
published `0.2.6` artifact, accepted `0.2.5` rollback and separate Tracker qualification. See
the [repair record](../tmp/tasks/dev/sage-empty-uplinks-2026-11-13/README.md).

Jenkins build `10` now publishes candidate `0.2.7` from reviewed source `ecbb0d2`. Hosted
pipeline `92826` passes. Both published images pass CLI and unsupported-port checks. All six
application files match the reviewed source. The manifest-list digest is
`sha256:cd955af23fb6cc0f414341387a40e4f73be152e23fae153ba96e78823ea0ef25`. The earlier `0.2.5`
and `0.2.6` digests remain unchanged. Live canary and cutover stay required. See the
[publication record](../tmp/tasks/dev/sage-publication-2026-11-13/README.md).

The user explicitly accepts the clean 3,019-second 0.2.7 live run and directs cutover. Its 266
uplinks and 1,963 measurements have zero warnings, errors, invalid sentinels or restarts. It
sees one source-correlated empty SDI-12 FPort 6 event. Preserve the original unmet two-event
result. The acceptance applies to this exact run and does not change other runtime gates.

Job 5792 is suspended. Native acknowledgement, goal withdrawal and old-writer absence are
verified across 149 seconds and again before submission. New job 5871 is the sole API and
runtime writer on the published 0.2.7 digest. Its Pod and container stay stable with zero
restarts. At that cutover, Tracker retains its original 0.2.5 container. Fresh destination
readback verifies 112 records from 12 events across nine devices, with complete identity,
expected physical units and no invalid sentinels. The stable MQTT session and queued deliveries
are preserved. See the
[activation record](../tmp/tasks/dev/sage-027-live-2026-11-13/README.md).

Run the maintained destination check from the IHV repository root:

```bash
.venv/bin/python -m dev.check_sage_delivery \
  --plugin registry.sagecontinuum.org/ordingj/ihv-cenic-chirpstack-devices:0.2.7
```

The command returns a value-free JSON summary and exits nonzero when delivery is unqualified.
It uses the
[official Sage query format](https://github.com/waggle-sensor/waggle-beehive-v2/blob/main/docs/querying-measurements.md).
It checks a fixed two-minute window, source identity and the requested image reference. It
keeps native canary, previous-writer shutdown and post-cutover delivery as separate gates. No
monitoring schedule is added.

The deployed versions have separate qualification:

- Production job `5871` is the sole forwarder on `0.2.7`. Exact-version destination delivery
  and physical-unit checks pass on November 13. Retain suspended job `5792` and its 0.2.5 spec
  for rollback. Verify the new writer stops before restoring it.

- Tracker now runs `0.2.7`. Its native canary reconciles all 27 devices at startup and 14 live
  updates across ten devices in 171 seconds. Production reconciles all 27 at startup, then 45
  live updates across 21 devices at the final check. Both have zero warnings, errors or
  restarts. Three inventory audits retain every connection ID and hardware link, with no extra
  registrations. The old Pod stops before the canary, which stops before production. The
  existing credentials, settings and stable MQTT session are preserved. Both owned helpers are
  removed. The forwarder keeps its original Pod and container, and 86 fresh cloud records pass
  the destination check. Retain the
  [immutable 0.2.5 manifest](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan/-/blob/e5f7d307aee4823a2b67ed48515fb05dd4e9b363/deploy/tracker-deployment.yaml)
  for rollback. See the
  [Tracker rollout record](../tmp/tasks/dev/sage-tracker-027-2026-11-13/README.md).

[sensors/CHIRPSTACK.md](../sensors/CHIRPSTACK.md) records the digests, canary results, and
cross-system audit behind that state.

## References

- [Canonical IHV-CENIC Sage LoRaWAN project](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan)
- [Canonical app README](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan/-/blob/main/README.md)
- [IHV-CENIC project overview](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/main/README.md)
- [IHV-CENIC ChirpStack architecture](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/main/sensors/CHIRPSTACK.md)
- [Sage LoRaWAN reference](https://sagecontinuum.org/docs/reference-guides/lorawan)
- [Official Sage ChirpStack Tracker](https://github.com/waggle-sensor/wes-chirpstack-tracker)
- [Sage external-ChirpStack deployment reference](https://github.com/waggle-sensor/waggle-edge-stack/tree/main/kubernetes/wes-chirpstack-external)
