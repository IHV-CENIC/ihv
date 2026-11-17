# Kona gateway

The Kona is the existing vineyard LoRaWAN gateway. The authorized 2026-11-17 diagnostic change
enables CRC-invalid reception forwarding at both packet and MQTT filters. Firmware, channels,
radio power and forwarding destinations remain unchanged. Repeater work still uses the existing
channel plan and forwarding path.

## CRC-invalid reception retention

Both installed filters now retain CRC-invalid receptions:

| Configuration                                                   | Setting                               | Value   |
| --------------------------------------------------------------- | ------------------------------------- | ------- |
| `/etc/default/config.json`                                      | `gateway_conf.forward_crc_valid`      | `true`  |
| `/etc/default/config.json`                                      | `gateway_conf.forward_crc_error`      | `true`  |
| `/etc/default/config.json`                                      | `gateway_conf.forward_crc_disabled`   | `false` |
| `/etc/chirpstack-mqtt-forwarder/chirpstack-mqtt-forwarder.toml` | `backend.filters.forward_crc_ok`      | `true`  |
| Same MQTT configuration                                         | `backend.filters.forward_crc_invalid` | `true`  |
| Same MQTT configuration                                         | `backend.filters.forward_crc_missing` | `false` |

The independent PostgreSQL gateway archive retains the original Protobuf and its CRC flag.
ChirpStack image `ihv/chirpstack:4.19.2-ihv.3` excludes explicit BAD_CRC receptions before
application processing. MIC and frame-counter validation remain active for application traffic.
Corrupt headers, addresses and counters are untrusted diagnostic bytes.

Back up both configurations privately before a change. Stop the packet forwarder and wait for
its process to exit. Stage and verify both files. Stop the MQTT forwarder, wait for its process
to exit, then start it. Start the packet forwarder. Verify both processes, saved hashes and
fresh archived traffic. The shipped MQTT init script's `restart` does not wait for process
exit.

The [diagnostic record](../../tmp/tasks/sensors/atmos-gap-fix-20261117/README.md) contains
activation, rollback and native CRC controls. Capture begins with this change. It cannot
recover receptions discarded by the earlier filters.

## Recorded access

Authenticated read-only access succeeded on 2026-10-20. These details identify the endpoint for
authorized diagnostic work. Keep each later operation within its requested scope.

| Field                          | Recorded value                                       |
| ------------------------------ | ---------------------------------------------------- |
| Hostname                       | `kona-enterprise-01A382`                             |
| LAN address                    | `192.168.1.201`, SSH port 22                         |
| Gateway ID                     | `647fdafffe01a382` in the fleet record               |
| LAN MAC                        | `64:7f:da:01:a3:82`, observed from the Studio        |
| Username source                | `KONA_SSH_USERNAME` in the private root `.env`       |
| Password source                | `KONA_SSH_PASSWORD` in the private root `.env`       |
| Saved RSA host-key fingerprint | `SHA256:hTSTNqcWjOV7egFoZnrcV79uv8xNLxa8HuQX3WMfgss` |

The saved host keys on this workstation and the Mac Studio agree. Use the vineyard LAN or the
existing IHV Teleport route for future authorized access. Read the current Teleport source
address before connecting. The last successful source was `192.168.2.6`.

Read the [local Studio access guide](../../STUDIO.md) before you use the Teleport route. Keep
the guide outside Git. Copy it to each workstation before access. Preserve other active VPN
connections. The successful Kona session used source binding and `HostKeyAlgorithms=+ssh-rsa`
for this host. It retained strict saved-host-key checking.

Keep passwords out of commands, Git, screenshots and shared captures. The inspection used a
temporary SSH askpass helper with an in-memory environment value. The account has UID 1000.
Some process links and the opkg signing configuration were unreadable. The October inspection
used no privilege escalation. The November filter change used the existing passwordless sudo
policy. Version claims below use readable package control records.

## Verified software and configured radio path

The 2026-10-20 inspection records an ARMv7 system with AM33XX hardware identification. The
captured packet-forwarder executable is ELF32, little-endian ARM, machine number 40. The DLOS8N
vendor candidate is big-endian MIPS and cannot run on this Kona unchanged. The kernel name
alone does not establish the physical gateway model or every installed radio.

| Item                              | Captured value                                          |
| --------------------------------- | ------------------------------------------------------- |
| Kernel                            | `3.12.17-tektelic-1.1.3-kona-micro-outdoor-ge5b4319b04` |
| Vendor version file               | `20220620181900`                                        |
| Tektelic packet forwarder         | `6.0.3-r142`                                            |
| Tektelic LoRa HAL baseline file   | `5.1.2-r2`                                              |
| ChirpStack MQTT Forwarder package | `4.4.0-r1`                                              |
| Startup configuration             | `CONFIG="-c /etc/default/config.json"`                  |
| Packet-forwarder destination      | `127.0.0.1`, UDP port 1700 for uplinks and downlinks    |
| MQTT Forwarder backend            | `semtech_udp`, bound to `0.0.0.0:1700`                  |

The configured path is Tektelic packet forwarder, local Semtech UDP, then ChirpStack MQTT
Forwarder. The existing [ChirpStack guide](../CHIRPSTACK.md#durable-local-archive-live)
describes its server-side archive and telemetry path. Captured configuration is not a live
packet trace.

The selected configuration has one enabled SX1301 chip entry. It defines eight multi-SF
channels at 902.3, 902.5, 902.7, 902.9, 903.1, 903.3, 903.5 and 903.7 MHz. Their configured
spreading-factor range is 7 through 10. The `chan_LoRa_std` entry specifies 903.0 MHz, 500 kHz
bandwidth and SF8. These are configured values, not a fresh RF reception measurement or
physical radio count.

The current DLOS8N standard-channel record is 904.6 MHz, 500 kHz and SF8. The two recorded
standard channels do not match. Any future repeater design must fit the unchanged Kona channel
plan. Do not change the Kona to match the DLOS8N defaults.

## Repeater integration boundary

The [DLOS8N and LA66 guide](../dragino-gateway/REPEATER.md) owns the cross-gateway plan. The
current Kona setup has not been qualified to handle Dragino's five-byte relay wrapper. The
inspected setup does not establish TS011 or ChirpStack Gateway Mesh support either. Ordinary
packet forwarding alone does not prove compatibility with those transports.

Changing Kona software, adding a relay service, redirecting its forwarding path or changing its
channels is outside the current scope. Evaluate a DLOS8N-only approach or processing outside
Kona using existing captures. Neither option is implemented or qualified. Preserve normal
sensor traffic and the existing server integration.

## Retained local evidence

The read-only inspection saved a private ten-file reference archive under
`tmp/tasks/sensors/kona-relay-inspection-2026-10-20/`, relative to the repository root. It
contains selected configuration, startup/package records and the packet-forwarder binary. It is
not a complete gateway backup. Raw configuration and credentials remain outside Git.

The 91228-byte packet-forwarder copy has SHA-256
`6051efee3f8e0aa96022d461ee542bdfaae895bc6fb080cef9c1df5cfc497910`. The private reference
archive has SHA-256 `e7eebc1f6f03ac26cce0b5a76fdd8bcf7ea448a30d316c8b3bad285da1b6a4dd`. The
October inspection made no radio command, file upload, service restart or configuration change.
The separately authorized November filter change is recorded above.
