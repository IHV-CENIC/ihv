# ChirpStack saved-session recovery

Five fixed MQTT client sessions recover from today's East broker backup. The ChirpStack MQTT 5
session does not. Original application traffic and full West-outage recovery remain open.
Production services, images, start times, backup files, and the East claim remain preserved.

## Fresh East state

The October 11 natural receipts select the core dump, Redis RDB, primary broker database, and
archive broker database. Independent East reads match all four complete ciphertext lengths and
SHA-256 values. Native age decryption uses only the existing namespace recovery-key Secret. The
public recipient matches. No key rotation or 1Password operation occurs.

The first workstation transfer reaches its fixed seven-minute limit before the large broker
file completes. Its incomplete file is removed by the maintained transfer helper. No session
qualification follows that transfer. The changed method restores beside the East claim and
returns only protocol results. It requires no bulk workstation transfer or West credential.

Both disposable brokers use Mosquitto 2.0.22 and listen only on Pod loopback. The source claim
is read-only. Recovery scratch space is limited to 2 GiB. Containers drop all capabilities and
have no namespace API token. Only the decrypting container mounts the recovery-key Secret.
Fresh source metadata retains owner/group `0:0` and mode `0600`.

## Protocol correction and exact result

The first probe uses MQTT 3.1.1 for every identity. It confirms four sessions but uses the
wrong protocol for ChirpStack. Its failed result remains retained. The corrected probe uses
MQTT 5 for ChirpStack and MQTT 3.1.1 for the other fixed identities. It also checks the primary
bridge's local identity. Neither probe subscribes or publishes application messages.

| Broker  | Original identity    | Protocol   | Session present |
| ------- | -------------------- | ---------- | --------------- |
| Primary | `ihv-chirpstack`     | MQTT 5     | No              |
| Primary | `ihv-gateway-udp`    | MQTT 3.1.1 | Yes             |
| Primary | `ihv-gateway-basic`  | MQTT 3.1.1 | Yes             |
| Primary | `ihv-archive-local`  | MQTT 3.1.1 | Yes             |
| Archive | `ihv-local-archive`  | MQTT 3.1.1 | Yes             |
| Archive | `ihv-archive-bridge` | MQTT 3.1.1 | Yes             |

Both protocol controls require an absent session, a retained session, and a clean reset. Their
results are `false, true, false`. A separate native MQTT 5 control keeps Clean Start false. An
omitted expiry produces `false, false` across two connections. Explicit persistent expiry
produces `false, true`. All local control resources are stopped normally and absent.

The
[pinned ChirpStack source](https://github.com/chirpstack/chirpstack/blob/eacda534a5bf2ddca64899750c578e4806894fe0/chirpstack/src/integration/mqtt.rs)
uses MQTT 5 and maps `clean_session` to Clean Start without setting Session Expiry. The
[MQTT 5 standard](https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.html) assigns zero
when Session Expiry is omitted. Source inspection and the controls identify the specific
persistence correction to qualify. They do not prove complete application recovery or
queued-message delivery. Keep MQTT 5 and the existing DevStatus repair when preparing that
correction. Qualify the actual candidate and a fresh original-client capture before deployment.

## Native outcomes and cleanup

The corrected Job UID is `8632f37c-0d51-4060-b459-aa17e30498d4`. Its Pod UID is
`1aa4c3ef-8885-440b-a2e8-09baee4fd0c7`. The continuity guard exits 1. Native decryption and
both broker containers exit zero. The Job is Failed. Successful file reads and five retained
sessions do not change that outcome.

All three cluster Jobs, their Pods, and both ConfigMaps are removed through normal UID-guarded
deletion after private evidence retention. Recovered plaintext is removed with disposable
scratch space. The source claim UID and complete specification match. All five Studio source
services still run with their original image IDs and start times. No production restart occurs.

Private evidence is retained at
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-chirpstack-client-continuity/`.
The first inventory SHA-256 is
`cb4ea7a6209226de06b8a289a2a3b399548afa87d8843d7ac90a1d81087d1407`. The corrected-protocol
inventory SHA-256 is `5340af69026881301b1efa2b77abf2be8515f5957fcb8f459063bf5d74a4eb8a`.

Hold another unchanged session scan. The next action is the MQTT 5 persistence correction and
candidate qualification. Aged regional pruning and actual West-outage recovery remain open.
