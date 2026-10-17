# Dragino LA66 USB LoRaWAN Adapter v2

## Our adapter

IHV has a **Dragino LA66 USB LoRaWAN Adapter v2 running US915 firmware**. The owner confirmed
the case sticker marked `v2` on 2026-10-17. The internal PCB revision remains unverified. The
`v1.3` firmware reply identifies the application version, not the hardware revision.

The table combines the case-label report and Samsung SM-X110 tablet checks from 2026-10-17:

| Item                              | Observed value                       |
| --------------------------------- | ------------------------------------ |
| Case sticker                      | `v2`, reported by owner              |
| USB manufacturer                  | Silicon Labs                         |
| USB product                       | CP2102 USB to UART Bridge Controller |
| USB VID:PID                       | `10c4:ea60`                          |
| USB device version descriptor     | `1.00`                               |
| USB serial descriptor             | `0001`                               |
| Application version reply         | `AT+VER=?` → `US915 v1.3`            |
| Working application console       | 9600 baud                            |
| OTA reader console                | No reply at 921600 baud              |
| Bootloader version and integrity  | Unverified                           |
| PCB marking and hardware revision | Unverified inside case               |

The USB version and serial descriptors identify the bridge. They do not establish the LA66
board revision or provide a unique project asset identity. The firmware reply confirms the
configured region, but does not establish the original order suffix or RF board revision.

Dragino's adapter manual describes a CP2101 bridge. Our unit enumerates as CP2102. Record the
observed descriptor without using this difference to infer a board revision.
[Source: adapter manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/).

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

## Firmware roles in this project

| Component                       | Recorded status or requirement                  |
| ------------------------------- | ----------------------------------------------- |
| Our LA66 application            | `US915 v1.3`, observed on 2026-10-17            |
| Sensor OTA application for LA66 | `LA66 OTA DONGLE v1.1.bin` required             |
| IHV configuration reader        | Expects OTA-dongle firmware at 921600 baud, 8N1 |
| Our LA66 bootloader             | Version and integrity unverified                |
| Remote sensor firmware          | Separate image selected for each sensor model   |

Dragino requires the OTA-dongle application before the LA66 can update LB/LS sensors. Its guide
also requires a compatible bootloader. The application version reply does not verify that
bootloader.
[Source: official OTA guide](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/).

Use [the project firmware procedure](../FIRMWARE.md#prepare-the-la66-once-over-usb) for adapter
preparation and sensor updates. Keep device credentials and configuration dumps outside Git.

Development copies:

- [IHV LA66 firmware repository](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)
- [IHV Android application repository](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)
