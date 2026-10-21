# DLOS8N and LA66 repeater work

This guide owns the IHV deployment requirements and current decisions. The
[sensor tracker](../TODO.md#firmware-and-fleet-recovery) owns project requirements. The
component forks own firmware source, binary references and implementation follow-ups.

## Current scope

Keep the [Kona gateway](../kona/README.md) unchanged. Its firmware, configuration, services,
channel plan and forwarding path are outside the current deployment scope. No further Kona
access is planned. Use existing local captures for offline work. Keep the DLOS8N's current
gateway service running too. The repeater radio trial is on hold.

The earlier paired Dragino trial assumed compatible receiver changes could be considered. That
assumption no longer fits the user's Kona constraint. No supported, complete solution has been
qualified for our unchanged Kona and existing sensors. A DLOS8N-only approach or processing
outside Kona remains a design question, not an approved production change or a working
implementation.

## Prepared hardware and firmware

| Component                  | Recorded state                                               | Remaining limit                                                                       |
| -------------------------- | ------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| DLOS8N                     | Board marking DLOS8N-v2.0.0, PG1302, July 2026 generic image | Installed forwarder has SPI relay indicators, not the selected USB implementation     |
| LA66 USB v2                | P2P v1.2.4 installed, bootloader v1.4 preserved              | Console verified before gateway attachment; gateway/radio pairing unqualified         |
| Vendor USB relay candidate | Pinned SX1302 executable and two companion libraries         | Static dependency names resolve; exact source mapping and runtime behavior unverified |
| Kona                       | ARMv7, Tektelic forwarder plus ChirpStack MQTT Forwarder     | Keep unchanged; wrapped relay compatibility unqualified                               |

The [LA66 inventory](../la66/README.md) owns adapter images and recovery details. The
[vendor artifact record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-relay-artifacts.md)
records pinned URLs, lengths and SHA-256 values. The vendor feed executable is a candidate, not
a qualified DLOS8NR conversion package. The inspected public IPKs did not identify a ready USB
relay package.

The
[October 21 release search](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-21-repeater-release-search.md)
found no better new public image or source branch. The closest retained option remains the USB
forwarder candidate above. Its radio behavior and compatibility with unchanged Kona remain
unverified. LBT images provide channel checks, not repeater support.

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
has not been separately identified in the latest USB inventory. The EC25 occupies
`/dev/ttyUSB1` through `/dev/ttyUSB4` in the captured enumeration.

Identify the LA66 through a controlled physical-device comparison before assigning a relay
port. Do not disable GPS or open its serial port from a second program. The `lora_gw` service
manages the forwarder with procd respawn. Startup regenerates configuration, and network events
can trigger a service reload. A candidate and the existing forwarder cannot independently own
the same concentrator.

The recorded standard LoRa entries differ:

| Gateway | Frequency | Bandwidth | Spreading factor |
| ------- | --------- | --------- | ---------------- |
| DLOS8N  | 904.6 MHz | 500 kHz   | SF8              |
| Kona    | 903.0 MHz | 500 kHz   | SF8              |

The Kona also has eight configured multi-SF channels from 902.3 through 903.7 MHz. These values
come from captured configuration. They do not prove actual reception or a qualified relay link.
The present standard-channel mismatch prevents assuming that the DLOS8N defaults fit the
existing Kona receiver.

## Protocol and downlink requirements

The public Dragino serial relay wraps each packet with one direction byte and four timestamp
bytes. Its source assumes compatible border processing. Its public return path also uses a
serial radio at the border. These observations do not establish equivalent behavior in the
candidate binary or compatibility with Kona's current forwarding chain.

The
[forwarder configuration reference](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/docs/la66-usb-relay-configuration.md)
records source-derived roles, services, IF8 channel selection and adapter startup commands.
Starting that path changes the LA66 settings. Successful serial writes do not prove AT replies.

Direct downlinks from the main gateway remain possible when its signal and timing fit the
sensor receive window. Scheduling from a delayed repeated uplink can miss that window. Direct
downlinks do not by themselves remove the wrapped-uplink processing requirement. Dragino's
limited raw repeater example uses fixed radio settings and supports uplinks only. See the
[alternatives analysis](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-relay-artifacts.md#alternatives-with-an-unchanged-upstream-gateway).

## Before a future radio trial

1. Select an architecture that preserves Kona unchanged. Establish receiver and server
   compatibility using offline analysis first.
2. Use another test gateway or obtain a DLOS8N maintenance window. Resolve concentrator
   ownership during that window. Positively identify the LA66 port while preserving GPS.
3. Preserve fresh gateway and adapter state before any authorized candidate launch. Use the
   pinned companion libraries and a separate trial configuration.
4. Test one sensor through a compatible receiver. Distinguish relay reception from direct
   reception. Verify joins, uplinks, acknowledgments, downlinks and recovery separately.

These are prerequisites, not instructions to start a trial now. The full
[bench acceptance plan](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/la66-repeater.md#bench-acceptance)
also covers payload boundaries, timing, duplicate handling, reconnects and restarts. The
[forwarder tracker](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder/-/blob/ihv-planning/TODO.md)
retains imported source frame-handling and HEX encoder defects.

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
