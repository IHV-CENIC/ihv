# Dragino LA66 USB LoRaWAN Adapter v2

## Our adapter

IHV has a **Dragino LA66 USB LoRaWAN Adapter v2 running P2P Firmware v1.2.4**, prepared for the
USB serial relay candidate on 2026-10-20. The console runs at 9600 baud. Both frequencies are
923.100 MHz. Receive mode is `0,0`, so the adapter remains idle until the gateway supplies
relay settings. The running gateway still needs a compatible USB relay implementation. This
adapter update does not qualify repeater operation. See the
[installation record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-20-p2p-install.md).

We confirmed the case sticker marked `v2` on 2026-10-17. The internal PCB revision remains
unverified. Firmware version numbers do not identify the hardware revision.

The historical OTA table combines the case-label report and Samsung SM-X110 tablet checks from
2026-10-17:

| Item                                             | Observed value                       |
| ------------------------------------------------ | ------------------------------------ |
| Case sticker                                     | `v2`, reported by owner              |
| USB manufacturer                                 | Silicon Labs                         |
| USB product                                      | CP2102 USB to UART Bridge Controller |
| USB VID:PID                                      | `10c4:ea60`                          |
| USB device version descriptor                    | `1.00`                               |
| USB serial descriptor                            | `0001`                               |
| Application startup banner                       | `Dragino OTA dongle v1.1`            |
| Working application console                      | 921600 baud, 8N1                     |
| Radio settings readback                          | `923100000,5,2,10`                   |
| Bootloader startup check before OTA installation | `Dragino OTA bootloader US915 v1.4`  |
| PCB marking and hardware revision                | Unverified inside case               |

The USB version and serial descriptors identify the bridge. They do not establish the LA66
board revision or provide a unique project asset identity. The earlier LoRaWAN firmware reply
identified the US915 region, but did not establish the original order suffix or RF board
revision.

Dragino's adapter manual describes a CP2101 bridge. Our unit enumerates as CP2102. Record the
observed descriptor without using this difference to infer a board revision.
[Source: adapter manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/).

## Transparent uplink transmit check

On 2026-10-21, stock P2P v1.2.4 with TX group zero sent complete 32-byte and 59-byte frames
through the existing Kona receive path. Both raw gateway receipts matched byte for byte. The
[transmit record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-21-transparent-transmit.md)
covers binary replay, radio settings and exact configuration restoration. The documented P2P
group prefix is omitted by this binary when the TX group is zero.

No custom LA66 firmware was needed for that framing check. The DLOS8N forwarding path, USB
ownership, other lengths and an authenticated repeated sensor uplink still need qualification.
Use the [repeater plan](../dragino-gateway/REPEATER.md) for deployment constraints.

## Hardware specifications

These are vendor specifications for the LA66 USB adapter family, not measurements of our unit.

| Item                       | Vendor specification                                      |
| -------------------------- | --------------------------------------------------------- |
| Radio module               | Dragino LA66                                              |
| CPU                        | 32-bit, 48 MHz                                            |
| Memory                     | 256 KB flash, 64 KB RAM                                   |
| Adapter power input        | 5 V USB                                                   |
| Radio frequency capability | 150–960 MHz                                               |
| Maximum transmit power     | +22 dBm                                                   |
| Receiver sensitivity       | Down to −148 dBm                                          |
| LoRa transmit current      | Below 90 mA at +17 dBm, 108 mA at +22 dBm                 |
| LoRa receive current       | Below 9 mA                                                |
| Operating temperature      | −40 to +85 °C                                             |
| Storage temperature        | −55 to +125 °C                                            |
| Humidity, noncondensing    | 10–95% operating, 5–95% storage                           |
| RF reference               | TCXO                                                      |
| Standard antenna           | Spring antenna                                            |
| Application protocols      | LoRaWAN 1.0.3 or peer-to-peer LoRa, depending on firmware |

Sources:
[adapter specifications](https://dragino.com/products/lora/item/232-la66-usb-lorawan-adapter.html)
and
[LA66 module specifications](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-module/).

The frequency range describes the radio capability. It does not establish antenna matching
across that range. Use the project's US915 settings. The current figures describe LoRa radio
operation, not a measured total USB power budget. See the
[gateway power calculations](../dragino-gateway/SOLAR-POWER-CALCULATIONS.md) for the existing
power estimate and its limits.

The bare LA66 module has a different supply range: **1.8–3.7 V**, with **3.3 V I/O**. The USB
adapter takes 5 V at USB. These are separate electrical interfaces.
[Source: LA66 module manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-module/).

## Product version and PCB revision

Dragino uses several version labels. Its manual refers to V1 and V2 adapters, and separately
identifies a **v1.2 PCB without a reset button**. Its current
[store listing](https://shop.dragino.com/index.php?product_id=161&rt=product%2Fproduct) uses
the product name **LA66 USB LoRaWAN Adapter v2**, consistent with our case sticker. The sticker
alone does not establish the PCB marking or presence of RESET/RST.

| Documented hardware            | Recovery distinction                            |
| ------------------------------ | ----------------------------------------------- |
| Earlier adapter with RESET/RST | Short BOOT to RX, then press RESET for recovery |
| v1.2 adapter without RESET     | Short BOOT to RX before USB power for recovery  |

These distinctions come from
[manual section 1.10.2](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/#1102-update-method-for-la66-without-bootloader).
This table identifies the revision-dependent procedure. Use the complete vendor recovery
instructions before changing jumpers or writing firmware.

Before a recovery procedure that depends on the PCB layout:

1. Photograph both PCB sides and the product label.
2. Record the exact PCB revision, label identifiers, and presence of RESET/RST.
3. Compare the board with the manual and its linked hardware design files.
4. Update the identity table above with the confirmed revision and photo reference.

## Read the bootloader version

Capture the UART startup banner to identify the bootloader. Dragino documents this method in
[the UART guide, section 3.1.2](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/uart-ttl-upgrade-mode/#312-how-can-i-know-if-my-device-already-have-bootloader).

1. Open the adapter serial console at 9600 baud, 8N1, with no flow control.
2. Capture serial output while restarting the LA66.
3. Record the bootloader banner separately from the application version.

On 2026-10-17, before OTA-dongle installation, a temporary Android diagnostic sent `ATZ` to our
LA66 and captured:

```text
Dragino OTA bootloader US915 v1.4
Image Version: v1.3
```

This confirms that the v1.4 bootloader executes. The check did not test firmware transfer or
change firmware. Raw startup logs remain in private storage because they can contain device
identifiers. The diagnostic sent no sensor commands.

## Firmware files

The [firmware directory](firmware/) contains four vendor binaries for this adapter. They cover
sensor OTA, P2P operation, return to US915 LoRaWAN operation, and bootloader recovery.

| File                                                                                      |  Bytes | Purpose                                                                          | Image base   |
| ----------------------------------------------------------------------------------------- | -----: | -------------------------------------------------------------------------------- | ------------ |
| [LA66_P2P_v1.2.4_application.bin](firmware/LA66_P2P_v1.2.4_application.bin)               | 37,640 | Current P2P application for the USB serial relay candidate                       | `0x0800D000` |
| [LA66 OTA DONGLE v1.1.bin](<firmware/LA66 OTA DONGLE v1.1.bin>)                           | 26,696 | Application that makes the LA66 a sensor OTA adapter                             | `0x0800D000` |
| [LA66_US915_v1.3_without_bootloader.bin](firmware/LA66_US915_v1.3_without_bootloader.bin) | 69,928 | Normal LoRaWAN application, matching the previous application version and region | `0x0800D000` |
| [LoRa_OTA_Bootloader_v1.4.bin](firmware/LoRa_OTA_Bootloader_v1.4.bin)                     | 36,936 | Standalone bootloader for recovery, matching our reported bootloader version     | `0x08000000` |

**The installed application is `LA66_P2P_v1.2.4_application.bin`. The v1.4 bootloader is
unchanged.** Restore OTA DONGLE v1.1 before using this adapter with the sensor configuration
reader or sensor OTA. The bootloader file is a recovery copy, not an input for the normal
application-update screen. These files target the LA66 adapter. Sensor application images
remain model-specific.

The image bases identify the vendor layouts. Follow the selected tool's complete update
procedure before writing an image. A version match does not make these files a backup of our
adapter's flash, settings, or credentials.

### Sources and original filenames

The OTA and bootloader files preserve their original filenames and bytes. They come from the
previously downloaded Dragino OTA reference files. Both match the duplicate copies in the local
Sensor Manager Utility reference folder. The official
[adapter manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/#110-upgrade-firmware-of-la66-usb-lorawan-adapter)
and
[OTA guide](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#31-required-components)
link to the vendor downloads:

- [OTA firmware folder](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/ALF3WtzilGPi-2nOdtQw1Z4/Utility/Sensor%20Manager%20Utility/OTA_Firmware?dl=0&rlkey=ojjcsw927eaow01dgooldq3nu&subfolder_nav_tracking=1)
- [Bootloader reference folder](https://www.dropbox.com/scl/fo/b1970z4kjrhym28wkmayw/AM1SOP4DQpF2AIYSbw8NygI?dl=0&rlkey=gc6x95k5oid3mgncwbopz4b2f)

The US915 application comes from the
[official LA66 firmware folder](https://www.dropbox.com/scl/fo/hcfg5lao4yf9ochfmjnfd/AOVeJhB-LGOXeQMXQVWuzqQ/LA66%20LoRaWAN%20module/Firmware?rlkey=eahktqvu4shob5if3fay1khfe&subfolder_nav_tracking=1&dl=0),
downloaded on 2026-10-17 through the adapter manual. Its original archive member is:

```text
LoRaWAN Firmware/LA66 v1.3 firmware/LA66_Firmware_v1.3_without_bootloader/US915.bin
```

The local filename adds the model, version, and image layout. Its bytes are unchanged.

The P2P application comes from the
[official P2P instructions](https://wiki.dragino.com/docs/LoRaWAN-General-Configuration/instruction-for-la66-peer-to-peer-firmware/)
and its
[vendor firmware folder](https://www.dropbox.com/scl/fo/eqooauu68v3xhgz50drkp/ALCYYDF3NscJKJ1FHuCFIRc?rlkey=nvz94jp9t0la2e4o4040067sp&dl=0).
The 2026-10-20 download matches the earlier cached vendor archive. Its bytes also match the
combined v1.2.4 image at offset `0xD000`. Install the separate application to preserve our v1.4
bootloader. The combined image is not part of this collection.

### Image selection caveats

The vendor's combined US915 v1.3 image contains **bootloader v1.3**, older than our installed
v1.4. Its application bytes match the separate US915 application at offset `0xD000`. This
collection keeps the separate application and v1.4 bootloader instead of that combined image.
Do not substitute a combined image in the application-update screen.

The collection also excludes legacy `OTA_Firmware v1.0.bin`. Dragino documents that it writes
at `0x08000000` and overwrites the bootloader. OTA DONGLE v1.1 uses `0x0800D000`.
[Source: OTA guide, FAQ 4.7](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#47-why-cant-la66-burn-its-own-working-firmware-after-it-is-used-for-ota-upgrade-of--lb-products).

### Verify the copies

[SHA256SUMS](firmware/SHA256SUMS) records SHA-256 hashes for all four binaries. From the
repository root, run:

```sh
cd sensors/la66/firmware
shasum -a 256 -c SHA256SUMS
```

These hashes identify the retained bytes. They are local checksums, not vendor signatures or a
comparison with the adapter's installed flash.

## Firmware roles in this project

| Component                       | Recorded status or requirement                                                |
| ------------------------------- | ----------------------------------------------------------------------------- |
| Our LA66 application            | P2P v1.2.4, installed and checked on 2026-10-20                               |
| Sensor OTA application for LA66 | `LA66 OTA DONGLE v1.1.bin` required                                           |
| IHV configuration reader        | Expects OTA-dongle firmware at 921600 baud, 8N1                               |
| Our LA66 bootloader             | `US915 v1.4`, startup and full boot-region preservation checked on 2026-10-20 |
| Remote sensor firmware          | Separate image selected for each sensor model                                 |

Dragino requires the OTA-dongle application before the LA66 can update LB/LS sensors. Its guide
also requires a compatible bootloader. The application version reply does not verify that
bootloader.
[Source: official OTA guide](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/).

The
[installation record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66/-/blob/ihv-planning/docs/ihv/2026-10-17-ota-dongle-install.md)
retains the image identity, vendor update result, and serial checks. After installation, `ATZ`
reported `Dragino OTA dongle v1.1` at 921600 baud. `AT+FREQ=?` returned `923100000,5,2,10`. One
SDI-12 sensor returned the 1,408-byte vendor window through this firmware. Full configuration
coverage remains unverified. See the
[Android bench record](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app/-/blob/la66-config-capture/docs/validation/2026-10-17-la66-bench.md).
The previous normal LoRaWAN application reported `US915 v1.3` at 9600 baud.

Use [the project firmware procedure](../FIRMWARE.md#prepare-the-la66-once-over-usb) for adapter
preparation and sensor updates. Keep device credentials and configuration dumps outside Git.

Development copies:

- [IHV LA66 firmware repository](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)
- [IHV Android application repository](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)

See the [Dragino development index](../DRAGINO_DEVELOPMENT.md) for branch-specific source,
validation records and open work across the application, firmware and gateway repositories.
