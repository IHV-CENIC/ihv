# DLOS8N GPS and serial device identity

The built-in GPS is reporting position through the installed gateway forwarder. Preserve it.
The earlier identification of `/dev/ttyUSB0` as the external LA66 was wrong. Do not disable GPS
or reuse that port for the repeater based on the earlier inference.

## Evidence checked on 2026-10-20

The
[Dragino DLOS8N manual](https://wiki.dragino.com/docs/LoRaWAN-Gateway/outdoor-gateways/dlos8n/)
specifies built-in GPS for location and timing. Our saved board photos show its antenna
assembly. The photos alone do not establish the receiver chip or UART wiring.

Read-only inspection of the running DLOS8N confirms:

- `gateway.general.fake_gps` is `0`. The generated local configuration has no `fake_gps`
  override.
- The forwarder opens `/dev/ttyUSB0` for GPS synchronization and starts its GPS thread.
- Existing status reports include position and altitude, with a small coordinate change between
  reports.
- The selected USB inventory contains one CP2102 bridge, `10c4:ea60`, serial `0001`, at
  `/dev/ttyUSB0`.
- The EC25 exposes `/dev/ttyUSB1` through `/dev/ttyUSB4` in the captured enumeration.

Together, these observations support working GPS position reporting through the configured GPS
path. A successful port open alone would not establish that. They do not qualify PPS timing,
every timing feature or cold-start performance. No serial node was opened by the inspection. No
setting or service changed. Kona was not accessed or changed.

## Correction to the LA66 attribution

A CP2102 VID:PID identifies a USB-to-serial bridge type, not the equipment behind it. The same
bridge identity appeared in an earlier gateway capture before the later LA66 attachment
discussion. We treated that identity as proof of the LA66 and inferred a GPS port collision.
That inference was unsupported. Current GPS reports contradict the proposal to disable this
input as unused.

Treat `/dev/ttyUSB0` as the working GPS path and leave it alone. The external LA66 has not been
separately identified in the latest gateway USB inventory. Its earlier P2P installation and
console verification on the Mac remain separate evidence. A physical attachment report does not
establish a distinct enumerated serial device.

## External USB comparison on 2026-10-20

Unplugging and reconnecting the external LA66 left the gateway USB inventory unchanged. The
CP2102 at `/dev/ttyUSB0` stayed present and held by the forwarder. No new USB attachment,
detachment or error appeared in the selected kernel log. USB authorization is enabled.

Moving that LA66 to the Mac exposed its CP2102 bridge and `/dev/cu.usbserial-0001`. This proves
USB detection on the Mac, not radio operation. The gateway connection remains unresolved. The
reported gateway label ends `B48`, matching the inspected hostname `dragino-2ffb48`. Test its
external port with a known working USB device. Do not change GPS or radio settings to resolve
an unobserved USB connection.

The
[component USB record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06/-/blob/dlos8-download-reference/docs/validation/2026-10-20-usb-enumeration.md)
records the comparison and remaining checks. Gateway service was running at each later capture,
but its process ID changed. The existing service-stability investigation remains open. These
checks do not establish uninterrupted service.

## Before any repeater trial

Positively identify the external LA66 through a controlled device-identity comparison. Record
its physical USB path and actual tty assignment separately from the built-in GPS. A shared
VID:PID or generic serial number is not enough. Do not open either serial port from a second
program while its current owner holds it.

Keep the existing GPS configuration intact while preparing a separate LA66 relay configuration.
Confirm enumeration and service ownership again after hardware changes. A persistent alias can
help only after the physical device mapping is verified. Renaming a path does not change the
device that owns the data stream.

The [repeater guide](REPEATER.md) owns current deployment constraints. The trial remains on
hold. Keep DLOS8N gateway service running and Kona unchanged. No GPS reassignment or firmware
operation is authorized by this investigation.

## Local evidence

Raw logs and snapshots remain under `tmp/tasks/sensors/dlos8n-gps-2026-10-20/` relative to the
repository root. Keep exact position values private. The maintained record reports the
functional result without publishing those coordinates. The downloaded configuration generator
hardcodes `/dev/ttyUSB0` for DLOS8N when simulated location is off. That explains the default
path. It does not identify the external LA66.
