# DLOS8N and LA66 repeater work

This guide owns the IHV deployment requirements and current decisions. The
[sensor tracker](../TODO.md#firmware-and-fleet-recovery) owns project requirements. The
component forks own firmware source, binary references and implementation follow-ups.

## Current scope

Keep the [Kona gateway](../kona/README.md) unchanged. Its firmware, configuration, services,
channel plan and forwarding path are outside the current deployment scope. No further Kona
access is planned. Use existing local captures for offline work. The DLOS8N is dedicated to
repeating for this deployment. The owner permits gateway-service changes and reboots as needed.
This supersedes the earlier instruction to preserve normal gateway operation.

The current goal is **transparent uplink forwarding only**. The DLOS8N receives a sensor's
LoRaWAN frame and passes it to the LA66 for transmission without added bytes. Kona receives
ordinary LoRaWAN traffic and keeps its current forwarding path. The initial live ATMOS test
passes; continuous deployment and broader limits are tracked below.

Downlinks are deferred under the user's October 21 direction. OTAA completion, network
acknowledgments and relayed downlinks are not acceptance gates for this phase. Use an already
joined sensor with unconfirmed uplinks for the first bench test. Existing direct downlinks may
continue, but this work does not depend on them.

The vendor wrapped relay remains reference code. Its matching receiver processing is not a
requirement imposed by transparent uplink forwarding. Stock P2P v1.2.4 group zero now provides
the verified exact-byte transmit path.

## Prepared hardware and firmware

| Component                  | Recorded state                                               | Remaining limit                                                                       |
| -------------------------- | ------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| DLOS8N                     | Board marking DLOS8N-v2.0.0, PG1302, July 2026 generic image | Existing concentrator driver feeds the IHV localhost relay helper                     |
| LA66 USB v2                | P2P v1.2.4 installed, bootloader v1.4 preserved              | Exact live ATMOS frames pass through unchanged Kona                                   |
| Vendor USB relay candidate | Pinned SX1302 executable and two companion libraries         | Static dependency names resolve; exact source mapping and runtime behavior unverified |
| Kona                       | ARMv7, Tektelic forwarder plus ChirpStack MQTT Forwarder     | Keep unchanged; wrapped relay compatibility unqualified                               |

The [LA66 inventory](../la66/README.md) owns adapter images and recovery details. The
[vendor artifact record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-relay-artifacts.md)
records pinned URLs, lengths and SHA-256 values. The vendor feed executable is a candidate, not
a qualified DLOS8NR conversion package. The inspected public IPKs did not identify a ready USB
relay package.

The
[October 21 release search](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-repeater-release-search.md)
found no better new public image or source branch. The retained USB forwarder candidate above
supplies reference behavior, but its wrapper does not meet our transparent-uplink goal
unchanged. Its source or transmit path needs adaptation. LBT images provide channel checks, not
repeater support.

A private DLOS8N archive preserves configuration, its managed startup script and selected
current binaries. A separate local bundle contains the candidate files and manifest. Both
archives pass their recorded content and hash checks. Neither was uploaded. The
[deployment checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-repeater-deployment-prep.md)
owns the preparation details and recovery limits. It predates the instruction to keep Kona
unchanged. Its potential receiver-change steps are not authorized by the current plan.

## Serial ownership and radio settings

The [GPS investigation](GPS.md) corrects the earlier serial-device attribution. The installed
forwarder reports GPS position using `/dev/ttyUSB0`, with simulated location off. Preserve this
GPS path. Its CP2102 `10c4:ea60` bridge does not uniquely identify the LA66. The external LA66
now appears at physical USB path `1-1.2`, currently `/dev/ttyUSB5`. The EC25 occupies `1-1.1`
and `/dev/ttyUSB1` through `/dev/ttyUSB4` in this capture. GPIO1 output low powers the external
socket on our unit. A verified system GPIO-switch section now applies that setting, with the
boot service already enabled. Boot persistence passed a live reboot on October 21. GPIO1
returned to output low and the LA66, GPS and EC25 all enumerated on their expected USB paths.
See the
[USB control record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-usb-power-control.md#verified-result).

A 9600-baud `AT+CFG` read from the LA66 returned `OK` and its expected P2P settings. This
confirms console access, not relay operation. Tty numbers can change after reconnect or
restart. The GPIO trial and setting application each preserved forwarder PID and GPS ownership
during their bounded checks. No probe restarted the gateway or forwarder.

Identify the LA66 through a controlled physical-device comparison before assigning a relay
port. Do not disable GPS or open its serial port from a second program. The `lora_gw` service
manages the forwarder with procd respawn. Startup regenerates configuration, and network events
can trigger a service reload. A candidate and the existing forwarder cannot independently own
the same concentrator.

The DLOS8N receiver now uses US915 sub-band 1, matching observed ATMOS uplinks. Its
concentrator driver sends Semtech UDP to `127.0.0.1:1701`. The helper repeats selected frames
through LA66 at 903.3 MHz, SF7/BW125 and 0 dBm. These fixed settings have actual Kona radio
receipts. Other radio settings remain unqualified.

The system now uses Manual Detect with Disable Detect to disable the installed script's
Internet-failure reboot path for standalone repeating. Earlier Wi-Fi outages remain
unexplained. This setting does not establish that all management failures are resolved. Exact
original gateway, system and LA66 baselines remain in private recovery evidence.

## Transparent uplink implementation gate

The
[forwarder plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/transparent-uplink.md)
owns the transmit contract and offline acceptance work. Preserve the complete LoRaWAN frame,
including MHDR, MAC fields, encrypted payload and MIC. Do not add the vendor's five-byte relay
wrapper or an extra P2P group byte. Do not decrypt, re-encrypt or re-sign the sensor frame.

On 2026-10-21, stock LA66 P2P v1.2.4 passed a bounded transparent transmit check. With TX group
zero, 32-byte and 59-byte fixtures arrived through the unchanged Kona path with identical
PHYPayload bytes. Binary replay also confirms that group zero skips the prefix. Nonzero groups
add a byte. See the
[LA66 transmit record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-21-transparent-transmit.md)
for the image, independent radio receipts and restored configuration. No custom LA66 firmware
was needed for this framing requirement.

The gateway helper in the forwarder fork uses localhost Semtech UDP from the existing
concentrator driver and selects one DevAddr. The selected sensor is `SDI-12-LS-US915-3` /
ATMOS, EUI ending `5EFB`, current DevAddr `0080BAF9`. Three actual 96-byte unconfirmed frames
now repeat through LA66 with byte-identical Kona receipts. Each produces one application
uplink; its later copy produces the expected frame-counter retransmission warning. The DLOS8N
hears its own repeats and suppresses them. Exact LA66 restoration passes after the bounded run.
See the
[ATMOS checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-atmos-relay.md).

Continuous mode adds procd supervision, boot startup, durable original radio recovery and a RAM
reservation checkpoint. The
[helper guide](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/transparent-uplink.md)
owns installation, private settings and rollback. Native tests cover interrupted lock startup
and cleanup, worker crash, checkpoint recovery and exact clean-stop restoration. Managed ATMOS
traffic also passes. At the last check, boot startup was disabled. The Mac changed networks
before the enable/reboot command connected. The service was running independently then. Startup
after a power cycle remains unqualified. Keep that next gate in the checkpoint above.

The current helper accepts only unconfirmed application uplinks for one selected joined
DevAddr. A rejoin can change that address. Maximum PHYPayload is 230 bytes at the fixed radio
settings. It permits eight reservations per rolling minute, at least five seconds apart, and
caches exact frames for five minutes. It has no send queue or retry. Keep additional-device
selection and fleet capacity outside the current one-sensor qualification.

Direct sensor reception also occurred during the tests. Exact repeated RF bytes are proven;
application delivery with the direct path absent is still open. Qualify physical USB reconnect
and sustained operation before treating this as a field deployment. The retained vendor P2P ZIP
still lacks matching source. Downlinks remain deferred.

## Offline recovery work

Without device access, the forwarder suite now executes the production runner in 24 lifecycle
scenarios. It reproduces and fixes a false `config_restored=true` report when a journal exists
but the LA66 is absent. Host Lua and LuaJIT checks pass. These use isolated I/O substitutes.
They do not prove physical USB reconnect, native service behavior or RF performance.

The source fix still needs installation and native qualification. Keep the last verified device
state and disabled boot startup above. Resume with fresh state capture, exact clean stop,
source installation, native tests and a pending-journal reboot. See the
[offline checkpoint](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-offline-recovery.md).

The helper keeps AT configuration in `radio.lua`, serial ownership in `ownership.lua` and local
UDP envelope rules in `semtech.lua`. The runner coordinates socket lifetime, deadlines, packet
iteration and private persistence. Both host interpreters pass 1,108 direct input checks and 33
lifecycle scenarios. All 30 cases before the UDP input split preserve their operation/event
traces. Install the complete helper set when access returns. These source changes remain
uninstalled. See the
[input-owner record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-semtech-input.md),
the earlier
[ownership record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-serial-ownership.md)
and
[protocol-owner record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-radio-owner.md).

The later
[test ownership split](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-22-runtime-fixture.md)
separates the simulated gateway environment from those 33 lifecycle scenarios. All assertions,
selected I/O traces, events and 48 final simulated run states match the prior suite on each
interpreter. The fixture stays outside device installation. Production files are unchanged.

## Vendor wrapped relay and deferred downlinks

The public Dragino serial relay wraps each packet with one direction byte and four timestamp
bytes. That is a different transport from the current transparent-uplink goal. Its source
assumes compatible border processing. Its public return path also uses a serial radio at the
border. These observations do not establish equivalent behavior in the candidate binary or
compatibility with Kona's current forwarding chain.

The
[forwarder configuration reference](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/la66-usb-relay-configuration.md)
records source-derived roles, services, IF8 channel selection and adapter startup commands.
Starting that path changes the LA66 settings. Successful serial writes do not prove AT replies.

Direct downlinks from the main gateway remain possible when its signal and timing fit the
sensor receive window. Scheduling from a delayed repeated uplink can miss that window. Direct
downlinks do not by themselves remove the wrapped-uplink processing requirement. Dragino's
limited raw repeater example uses fixed radio settings and supports uplinks only. See the
[alternatives analysis](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-relay-artifacts.md#alternatives-with-an-unchanged-upstream-gateway).

## Deployment follow-up

1. Retain the verified helper and exact-byte transmit path above. The vendor wrapped relay
   remains reference material.
2. Use the verified external LA66 physical path while preserving GPS. Qualify USB reconnect.
   Boot power is verified. DLOS8N service changes and reboots are authorized. The owner cannot
   power both gateways at once.
3. Preserve fresh gateway and adapter state. Prepare the selected implementation, separate
   trial configuration and rollback. Keep system binaries and normal boot behavior intact.
4. Use one already joined bench sensor with unconfirmed uplinks. Match supported radio
   settings. Prove relay reception separately from direct reception and compare exact frame
   bytes at the receiver. Verify ChirpStack receipt, duplicate handling, reconnects and
   rollback.

The current trial is authorized on the original DLOS8N. Verify saved state before each run. The
broader vendor
[bench acceptance reference](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/la66-repeater.md#bench-acceptance)
contains future bidirectional checks. Its join, acknowledgment and downlink requirements are
deferred for this uplink phase. The
[forwarder tracker](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/TODO.md)
tracks matching SDK and device qualification. The fork now shares one
[capacity-checked frame codec](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/relay-frame.md)
across the vendor senders and receivers. Offline checks reject invalid receive lengths before
header reads and reject oversized USB copies. Valid wire bytes and received packet state are
preserved. These source repairs are unbuilt for the gateway and uninstalled. They do not change
the selected transparent helper or establish wrapped relay or downlink support.

A managed DLOS8N forwarder process replacement occurred during read-only preparation. The later
service was running with the same executable hash. Its cause is unverified. The gateway tracker
retains that investigation. No preparation command intentionally stopped or reloaded either
gateway. Do not infer uninterrupted service from point-in-time checks.

## Documentation and evidence

Keep access details and verified Kona configuration in [the Kona guide](../kona/README.md).
Keep current requirements in [the sensor tracker](../TODO.md#firmware-and-fleet-recovery) and
implementation requirements in the component trackers linked above. The
[development index](../DRAGINO_DEVELOPMENT.md#dlos8n-and-la66-repeater-work) links the
published component records.

Raw logs, selected private configuration copies and recovery archives stay under
`tmp/tasks/sensors/`, outside Git. These local captures are not included in a fresh checkout.
Maintained instructions and scope constraints belong here under `sensors/`.
