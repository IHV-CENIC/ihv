# IHV ChirpStack Forwarder for Sage

This Sage edge app subscribes H02A to the existing IHV ChirpStack MQTT application-uplink topic
and republishes every decoded scalar through PyWaggle. It does not change device codecs,
ChirpStack integrations, or the existing ThingsBoard, InfluxDB, and PostgreSQL delivery paths.

The stock Sage `lorawan-listener` is not a safe drop-in for this fleet. It requires decoded
payloads shaped as `object.measurements[]`; IHV's established codecs emit canonical named
fields directly under `object`. Adding a second representation to every live codec would also
flow into the existing sinks. This forwarder instead flattens the established object only at
the Sage boundary.

## Verified topology

Read-only checks from H02A on 2026-09-01 established:

- H02A is `sgt-thor-1423325056867-H02A` (`linux/arm64`) and reaches the IHV Mac Studio at
  `192.168.1.200` through its site LAN.
- DNS on H02A resolves `ihv-mac-studio.localdomain` to that address, ICMP succeeds, and TCP
  port `1883` accepts connections.
- A bounded MQTT subscription received a current
  `application/<application-id>/device/<dev-eui>/event/up` envelope with the original
  nanosecond timestamp, device name, frame counter, and canonical decoded object.
- The Sage portal and Data API report current H02A system data, but the job inventory contains
  no existing H02A edge job.

Recheck the address and port from H02A before deployment; they are observed runtime facts, not
configuration discovery:

```bash
getent ahostsv4 ihv-mac-studio.localdomain
timeout 5 bash -c '</dev/tcp/192.168.1.200/1883'
```

## Data contract

The app subscribes to `application/+/device/+/event/up` at QoS 1 using the stable persistent
client ID `ihv-sage-h02a`. It manually acknowledges an MQTT delivery only after every decoded
scalar has been accepted by PyWaggle. A transient Sage publication failure therefore leaves the
MQTT delivery unacknowledged and exits the app so the scheduler can restart it. The source
broker's existing persistent storage and QoS-1 queue then provide forward-only restart coverage
after this subscriber has connected for the first time.

Nested objects and arrays become underscore-separated names. Names are lowercased and
non-alphanumeric characters become underscores, matching Sage's LoRaWAN Listener convention.
For example:

| ChirpStack object path      | Sage measurement           |
| --------------------------- | -------------------------- |
| `BatV`                      | `batv`                     |
| `location.latitude`         | `location_latitude`        |
| `messages[0].measurementId` | `messages_0_measurementid` |

Every record preserves the ChirpStack nanosecond timestamp. Metadata includes `deviceName`,
lowercase `devEui`, tenant/application/profile identity, tags with a `_tag` suffix,
deduplication ID, frame counter, FPort, data rate, and the best receiver RSSI/SNR. Device
variables and raw payload bytes are never published.

Malformed JSON, missing identity/timestamp/object fields, non-finite values, unsupported value
types, and normalized-name collisions are rejected as permanent payload errors. They are logged
and acknowledged so one poison message cannot block the persistent session.

## Validate locally

From the IHV repository root:

```bash
./.venv/bin/python -m pytest -W error tests/test_sage_chirpstack_forwarder.py
./.venv/bin/python -m ruff check sage tests/test_sage_chirpstack_forwarder.py
./.venv/bin/python -m ruff format --check sage tests/test_sage_chirpstack_forwarder.py
docker build -t ihv-chirpstack-forwarder:0.1.0 sage/ihv_chirpstack_forwarder
```

For a no-publication MQTT canary, run the built image on an authorized Sage development path
with `--dry-run` and a separate client ID such as `ihv-sage-h02a-canary`. Do not run or install
packages directly on the node host.

## Publish and schedule

Sage ECR builds a plugin from the root of a dedicated source repository. Export
`sage/ihv_chirpstack_forwarder/` to a standalone repository before registering it; do not
register the full IHV monorepo. The directory already contains the required `Dockerfile`,
`requirements.txt`, and `sage.yaml`. Add the ECR description and image assets, publish version
`0.1.0`, replace the image in `job.yaml` if ECR assigns a different owner/name, and submit the
job through the Sage portal or `sesctl`.

The first job should use `--dry-run --mqtt-client-id ihv-sage-h02a-canary`. After its logs show
valid decoded measurements, suspend that canary before starting the production job with the
fixed `ihv-sage-h02a` client ID. Only one running subscriber may use a given client ID.

Verify the production path through both the Sage Data API and the H02A Latest Records page:

```bash
curl -fsS -H 'Content-Type: application/json' \
  https://data.sagecontinuum.org/api/v1/query \
  -d '{"start":"-10m","filter":{"vsn":"H02A","task":"ihv-chirpstack-forwarder"}}'
```

The result must contain at least one decoded measurement with the source ChirpStack timestamp
and matching `deviceName`, `devEui`, and `fCnt`. A running job or broker connection alone is
not delivery proof.
