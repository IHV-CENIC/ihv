# IHV-CENIC ChirpStack Forwarder for Sage

> **Canonical source:**
> [`ihv-cenic1/sage-lorawan`](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan). This
> in-tree directory is the original staging copy and must not be published to Sage ECR.

The production Sage app subscribes H02A to the existing IHV-CENIC ChirpStack MQTT uplink topic
and republishes decoded measurements through PyWaggle. ECR version `0.2.0` is active as job
`5787`, with live physical units and canonical device label, block, slope, and coordinate
metadata. Catalog-only version `0.2.1` refreshes the Sage Science Overview without changing the
deployed runtime. The optional Tracker mode remains deliberately undeployed because Sage
LoRaWAN inventory registration is not required for measurement forwarding.

## Current design

The two modes have distinct responsibilities; only forward mode is deployed:

- **Forward mode** reads `application/+/device/+/event/up` from the IHV-CENIC MQTT broker and
  publishes each decoded scalar as a Sage measurement. It preserves the source timestamp and
  LoRa identity metadata and acknowledges MQTT only after publication succeeds.
- **Tracker mode** reads the existing IHV-CENIC ChirpStack v4 inventory and live MQTT uplinks,
  then creates or refreshes Sage sensor-hardware, LoRaWAN-device, and H02A connection records.
  It does not publish measurements.

Tracker mode does not install another ChirpStack server, copy device root or session keys,
alter device codecs, or change gateway packet forwarding. IHV-CENIC ChirpStack remains the sole
owner of the current device configuration and sessions. A future standalone Sage ChirpStack
could receive the same gateway packets independently.

A complete authenticated inventory read on 2026-09-01 found 27 configured, enabled IHV-CENIC
devices. Tracker performs that full inventory sweep at startup, so Sage registration does not
wait for every device's next reporting interval.

## Portal behavior

Tracker registration appears under the H02A **LoRaWAN Devices** inventory, not the conventional
**Sensors** list. In **Latest Records**, the **Sensor** column reads optional `meta.sensor`,
while **LoRa Device Name** reads `meta.deviceName`. The official Sage LoRaWAN Listener does not
publish `meta.sensor`, and neither does this forwarder. A blank Sensor cell beside a populated
LoRa Device Name is therefore expected; Tracker adds inventory records and does not rewrite
existing measurement metadata.

## Tracker credentials

The ChirpStack side is ready:

- Dedicated API key `ihv-cenic-sage-h02a-tracker` is non-admin, read-only, and scoped only to
  the IHV-CENIC tenant.
- Its value is installed on H02A as Secret `ihv-cenic-chirpstack-api`, key `api-key`, and is
  also retained in the canonical project's ignored mode-`0600` `.env` for operator recovery.
- The existing development API key was not copied to H02A.

The Sage side still needs H02A's node-auth token. That token is necessary: Sage Auth's LoRaWAN
device endpoint uses `NodeAuthMixin`, its LoRaWAN connection endpoint uses the node-owned
variant, and the official Tracker authenticates those writes with
`Authorization: node_auth <token>`. A normal Sage user token cannot replace it.

`django-token` is only the conventional Kubernetes Secret name used by Sage's official Tracker
deployment and by the prepared IHV-CENIC deployment; the authentication requirement is the
node-auth token itself. H02A currently has no node-auth Secret, and the `ordingj` account
cannot access Sage's node-token administration page, so a Sage administrator must generate or
provide H02A's token. The prepared deployment expects Secret `django-token`, key `token`.

Do not apply the Tracker deployment unless the separate Sage LoRaWAN inventory is requested and
the node-auth token has been installed. The prepared manifest is
[`deploy/tracker-deployment.yaml`](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan/-/blob/main/deploy/tracker-deployment.yaml).

## Validation and operations

Run development and release checks from the canonical repository:

```bash
cd sage-lorawan
make all
```

The in-tree staging Dockerfile follows the IHV repository's reviewed, digest-pinned Python
3.14.7 Alpine baseline. Sync and validate that dependency update in the canonical repository
before its next release; do not publish the in-tree staging copy.

The production forwarder rollout is complete:

- ECR `0.2.0` is published for AMD64 and ARM64;
- canary job `5786` passed and is suspended; and
- production job `5787` continues publishing current `0.2.0` measurements with units and field
  metadata.

If Tracker is later requested, completion additionally requires H02A **LoRaWAN Devices** to
match a fresh enabled-device ChirpStack inventory and the Tracker deployment to remain healthy
with zero restarts and current connection timestamps.

## References

- [Canonical IHV-CENIC Sage LoRaWAN project](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan)
- [Canonical app README](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan/-/blob/main/README.md)
- [IHV-CENIC project overview](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/main/README.md)
- [IHV-CENIC ChirpStack architecture](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/main/CHIRPSTACK.md)
- [Sage LoRaWAN reference](https://sagecontinuum.org/docs/reference-guides/lorawan)
- [Official Sage ChirpStack Tracker](https://github.com/waggle-sensor/wes-chirpstack-tracker)
- [Sage external-ChirpStack deployment reference](https://github.com/waggle-sensor/waggle-edge-stack/tree/main/kubernetes/wes-chirpstack-external)
