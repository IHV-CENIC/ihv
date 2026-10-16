# Dragino firmware checks and LA66 OTA updates

Use this procedure to check sensor firmware and update one IHV Dragino node through an LA66 USB
adapter. The LA66 sends the image directly to the sensor through the private Dragino LoRa
update protocol. ChirpStack supplies the before-and-after telemetry checks.

## Device inventory and upgrade selection

Use the [device inventory](../GIS/IHV%20Sensors.csv) for device names, sites, identities, and
recorded firmware. The `Firmware version` column contains the installed-version record. The
[inventory guide](../GIS/README.md) describes its source and maintenance. Probe rows can belong
to the same transmitter. Match the parent device and DevEUI before planning an update.

Refresh the sensor version before selecting an image. Open the firmware folder linked by the
exact model manual. Compare its newest compatible release with the fresh sensor version. Read
the changelog before proposing an upgrade. Skip nodes already on that release.

Save each comparison in a dated task record under `tmp/tasks/sensors/`. Record candidate
devices, observed versions, target releases, evidence dates, and image sources there. Keep
those findings separate from this procedure.

This procedure updates the Dragino transmitter, including an SDI-12 interface node. Attached
ATMOS, matric, and Apogee instruments have separate firmware.

## Local software and images

Keep the vendor folders intact:

- [OTA firmware and older utilities](reference/dragino-OTA-Firmware/).
- [Sensor Manager Utility and instructions](reference/dragino-Sensor-Manager-Utility/).
- [Vendor utility instructions](reference/dragino-Sensor-Manager-Utility/Dragino%20Sensor%20Manager%20Utility_instructions.docx).

These folders are local reference material ignored by Git. A fresh checkout needs these
downloads again. Select the sensor application separately for each model and regional band.

| Local artifact                                                                   | Role                     | Status                                              |
| -------------------------------------------------------------------------------- | ------------------------ | --------------------------------------------------- |
| `dragino-Sensor-Manager-Utility/Dragino Sensor Manager Utility V1.5.rar`         | Windows utility          | Cached v1.5, x86-64 executable                      |
| `dragino-Sensor-Manager-Utility/Dragino_Sensor_Manager_Utility v1.4.zip`         | Windows fallback package | Older utility                                       |
| `dragino-OTA-Firmware/OTA Tool/Old/Dragino Sensor Management Tool_V1.1_MAC .zip` | Legacy Mac utility       | Contains `dist/OTA_Update.app`, Intel x86-64        |
| `dragino-OTA-Firmware/LA66 OTA DONGLE v1.1.bin`                                  | LA66 update application  | Use with an intact bootloader                       |
| `dragino-OTA-Firmware/LoRa_OTA_Bootloader_v1.4.bin`                              | Bootloader image         | Wired recovery or deliberate bootloader maintenance |
| `dragino-OTA-Firmware/OTA_Firmware v1.0.bin`                                     | Legacy dongle image      | Exclude from this procedure                         |

Check that the selected utility contains **UART Update Firmware** and **OTA Update Firmware**
screens. Confirm support for the required regional band. Verify application launch and USB
access on the selected host before preparing an adapter. Record package versions, hashes, and
host checks in the dated task record.

### Mac preparation

The legacy Mac application uses Intel translation on Apple Silicon. Use the
[Apple Intel-app guidance](https://support.apple.com/en-us/102527) for the installed macOS
version.

Run these commands from the repository root to extract the complete archive:

```bash
firmware_work_dir="$PWD/tmp/dragino-ota-work"
mkdir -p "$firmware_work_dir/macos-v1.1"
ditto -x -k \
  'sensors/reference/dragino-OTA-Firmware/OTA Tool/Old/Dragino Sensor Management Tool_V1.1_MAC .zip' \
  "$firmware_work_dir/macos-v1.1"
open "$firmware_work_dir/macos-v1.1/dist/OTA_Update.app"
```

Preserve the complete extracted `dist` directory and its support files. Check that the
application opens and lists the LA66 serial port. Do not press **Start** during this software
check. Use the Windows package if the Mac application cannot open or access the adapter.

Record the exact macOS warning before changing the application. A **damaged** warning needs
package and signature checks. An **Apple could not verify** warning can require approval for
that application in **System Settings → Privacy & Security → Open Anyway**. Follow
[Apple's application-opening guidance](https://support.apple.com/en-us/102445) after checking
the source. A local signature repair does not provide Apple notarization. Keep host-specific
repair steps and launch results in the dated task record.

### Windows preparation

Extract the complete v1.5 RAR archive with a RAR-capable extractor. Run
`Dragino_Sensor_Manager_Utility.exe` from its extracted directory. Keep the DLLs, UI files,
configuration files, and `OTA_Frequency.txt` beside it. Select the Windows COM port for the
adapter.

A VM must own the LA66 USB device throughout the transfer. Close host serial tools before
attaching the device to the VM. Verify utility execution and CP210x driver support before using
Windows ARM or a VM. Use a Windows computer with working CP210x serial access if that path
fails.

## Check the sensor version

Check versions through the sensor UART or its ChirpStack status uplink. The LA66 serial console
reports the adapter firmware. The OTA utility is not a verified remote inventory reader.

### ChirpStack status

1. Open the target device in [ChirpStack](http://137.164.38.253:8080/).
2. Match its DevEUI against the field label and device inventory.
3. Inspect its latest FPort 5 status packet and reception time.
4. Request a fresh status if the packet is stale.
5. Save the raw packet, decoded version, band, sub-band, and UTC reception time.

For SDI-12, SE01, and SE0X, the manuals document the two-byte status request `26 01`. Use the
deployed Dragino downlink FPort, currently 2, through the normal ChirpStack queue. Wait for the
next Class A uplink and the resulting FPort 5 response. Preserve unrelated queue entries. An
enqueued command or radio ACK alone does not prove the firmware version.

| Status family | Model byte | Version example     | US915 band byte |
| ------------- | ---------- | ------------------- | --------------- |
| SDI-12-LB/LS  | `17`       | `01 32` means 1.3.2 | `02`            |
| SE01-LB/LS    | `26`       | `01 32` means 1.3.2 | `02`            |
| SE0X-LB/LS    | `F9`       | `01 00` means 1.0.0 | `02`            |

For example, `17 01 32 02 00 0D 44` reports SDI-12 firmware 1.3.2, US915, and sub-band byte
`00`. Keep the reported sub-band value in the record. Do not confuse the normal payload's
`PAYLOAD_VER` or `Payver` with the firmware version. Use the
[SDI-12](https://wiki.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/sdi-12-lb/),
[SE01](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se01-lb/), and
[SE0X](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se0x-lb/) status
formats.

### Sensor UART and configuration backup

Use the documented sensor UART connector and a suitable USB-to-TTL adapter. Connect the
USB-to-TTL adapter directly to the sensor UART. Use the Dragino
[UART wiring and access guide](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/uart-ttl-upgrade-mode/).
The documented AT settings are 9600 baud, eight data bits, no parity, and no flow control. Use
CRLF line endings.

After sensor login, use the documented read commands:

```text
AT+VER=?
AT+CFG
```

Capture the boot banner to identify the bootloader and application versions separately. Keep
the configuration dump in ignored `_private/` storage because it can contain keys. Keep DevEUI,
hardware revision, version, image hash, and redacted results in the task record. The
[general command reference](https://wiki.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/)
defines these queries.

| Credential                                     | Use                                                                |
| ---------------------------------------------- | ------------------------------------------------------------------ |
| Device OTA password, 16 hexadecimal characters | Wireless update authentication, supplied on the device label       |
| Sensor UART PIN, usually six characters        | AT console login with the documented model PIN                     |
| LoRaWAN AppKey                                 | Network registration, retained in the private configuration backup |

Dragino describes the OTA password as the last 16 hexadecimal characters of the APPSKEY on the
device. Do not substitute the LoRaWAN AppKey or derive it from a current session key from the
server. Use the shipped OTA credential or vendor-confirmed replacement when these differ.

## Select the images

Keep these three image roles separate:

| Image                                 | Target           | Address and method                             |
| ------------------------------------- | ---------------- | ---------------------------------------------- |
| LA66 OTA DONGLE v1.1                  | LA66 application | `0x0800D000`, bootloader-based UART update     |
| LoRa OTA bootloader                   | LA66 bootloader  | `0x08000000`, model-specific wired programming |
| Sensor application without bootloader | Selected sensor  | OTA utility writes the application partition   |

The
[LA66 manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/)
defines adapter preparation. The
[OTA guide](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/)
explains the bootloader requirement and image layout. The old `OTA_Firmware v1.0.bin`
overwrites the LA66 bootloader. Use v1.1 for this workflow.

Record the selected dongle image hash in the task record. A matching file hash identifies the
image and does not prove a successful flash.

For a sensor image:

1. Open the firmware link in the exact model manual.
2. Select the intended version, US915 region, hardware revision, and LS power variant.
3. Get an explicitly identified application-only image for the OTA workflow.
4. Record its source URL, original filename, size, and SHA-256.
5. Retain a matching application-only rollback image for the previous version.

A generic filename such as `US915.bin` does not establish the bootloader layout. File size
alone does not establish that layout. Do not relabel or slice a combined image to manufacture
an OTA image. Resolve the layout with the vendor before flashing an ambiguous file.

## Prepare the LA66 once

Reuse an adapter already verified with the v1.1 dongle application and an intact bootloader.
Otherwise, prepare it as below.

1. Identify the adapter hardware revision and current firmware from its label and boot output.
2. Identify its serial port by disconnecting and reconnecting it.
3. Close any serial terminal that owns that port.
4. Confirm that its bootloader is intact.
5. Select **UART Update Firmware** in Sensor Manager Utility.
6. Select the LA66 port and `LA66 OTA DONGLE v1.1.bin`.
7. Click **Start** and use the reset prompt if the utility shows one.
8. Wait for explicit completion before reconnecting the adapter.
9. Record the tool result and adapter boot output.

Discover the current serial port on macOS:

```bash
ls /dev/cu.*
```

Keep the adapter in normal application mode for the bootloader-based UART method. Use the
[UART guide, section 3.2](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/uart-ttl-upgrade-mode/#32-update-firmware-assume-the-device-already-have-a-bootloader).
The utility manages the application address. Do not send the standalone bootloader file through
this application-update screen.

If the bootloader is missing, use the LA66 manual's revision-specific wired recovery procedure
and Tremo Programmer. That path programs the bootloader at `0x08000000`. Use its BOOT/RX jumper
and reset instructions for the actual board revision. Remove the programming connection before
normal operation. Verify the bootloader banner before returning to the v1.1 preparation steps.
The two local reference folders do not include Tremo Programmer.

## Update one sensor

Start with one supported device. Continue to another device only after the first passes
verification.

### Before the transfer

1. Save a fresh firmware status and the private configuration backup.
2. Record the target profile, reporting interval, sub-band, recent readings, and pending
   downlinks.
3. Record the selected image and rollback image hashes.
4. Arrange stable laptop, adapter, and sensor power.
5. Record the maintenance start time in UTC.

Capture SDI commands, response delays, data cuts, conversion settings, payload mode, and probe
addresses. Keep the sensor region and LoRaWAN registration unchanged. The vendor utility
example changes regions for demonstration. IHV's update uses US915 before and after the
transfer.

Compare the captured reporting interval with the
[project reporting policy](CHIRPSTACK.md#outage-recovery-result). Restore the intended interval
for that device role.

### Transfer

1. Open **OTA Update Firmware**.
2. Select the LA66 serial port.
3. Enter the target sensor DevEUI and 16-character OTA password.
4. Select the current sensor OTA band in **LoRa-FREQ**, normally US915 for this fleet.
5. Select the verified sensor application image in **Upgrade_File**.
6. Click **Start**.
7. Wait for the sensor-scan prompt.
8. Reset or reactivate only the target sensor as its manual specifies.
9. Keep power and USB attached while the transfer runs.
10. Save the explicit completion or failure result.

For supported LB/LS nodes, Dragino describes holding ACT for five seconds as a reset
alternative. Confirm the button behavior in the target model's manual. Leave the bulk
**DEUI_File** option unused for this first-device workflow. The supplied
[utility instructions](reference/dragino-Sensor-Manager-Utility/Dragino%20Sensor%20Manager%20Utility_instructions.docx)
show these fields and their order.

## Verify before updating the next node

1. Read the sensor version and confirm the selected version and US915 application band.
2. Compare its configuration with the private backup.
3. Verify a successful join or resumed uplinks in ChirpStack.
4. Verify at least two new normal measurement uplinks at the expected interval.
5. Compare their decoded values and timestamps across the archive, ThingsBoard, and InfluxDB.
6. Verify that the task downlinks completed without deleting unrelated queue entries.
7. Record the result and maintenance end time.

Confirm the original probe readings and their units. Keep valid negative matric-potential
values. For weather stations and multi-probe nodes, verify the full expected field set. Do not
replace an IHV decoder with a generic vendor decoder during a firmware update. The
[decoder and sink rules](CHIRPSTACK.md#dragino-decoder-and-sink-safety-live) remain in force.

Validate newly supported datalog features separately from the firmware transfer. For SDI-12
firmware 1.3.x, the vendor changelog limits PNACKMD datalog to `DATAUP=0`. Confirm firmware
support and payload mode before enabling the documented settings:

```text
AT+SYNCMOD=1
AT+PNACKMD=1
```

Verify time synchronization, status activation, confirmed uplinks, and queue completion. The
[SDI-12 datalog guide](https://wiki.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/sdi-12-lb/#29-datalog-featuresince-v130)
defines the feature. Close a local-history acceptance item only after a supported readback
proves it. Check the [project guardrails](CHIRPSTACK.md#dragino-and-sensecap-guardrails) before
sending history requests such as `0x31`. Keep those restrictions in force after firmware
changes. A firmware update does not qualify embedded timestamps for canonical historical
replay.

## Failure and rollback

| Symptom                               | Next action                                                                            |
| ------------------------------------- | -------------------------------------------------------------------------------------- |
| No serial port                        | Check CP210x USB enumeration, cable, host driver, and VM ownership.                    |
| Port busy                             | Close the terminal or other updater that owns it.                                      |
| Mac utility fails to open             | Preserve the full archive layout, check Intel-app support, or use the Windows utility. |
| Tool scans without finding the sensor | Check DevEUI, OTA password, current bootloader band, and reset timing.                 |
| Transfer fails                        | Save the error and tool state before restarting the utility.                           |
| Update completes but telemetry fails  | Check version, band, sub-band, registration, SDI settings, and decoder compatibility.  |
| Wrong application image               | Use the verified previous application image through the intact bootloader.             |
| Missing or damaged bootloader         | Use the model-specific wired recovery guide and Tremo Programmer.                      |

Keep stable power while the tool reports an active transfer. Retry only after recording an
explicit failure or confirming that the transfer has stopped. Dragino notes that some failed
sessions require restarting the tool. Stop the remaining fleet updates until the first node
passes verification.

The displayed bootloader OTA band can differ after an image change or configuration erase. Use
the
[vendor explanation](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#48-why-i-see-bootloader-has-different-frequency-vs-the-firmware-frequency-band)
before selecting recovery frequencies. Keep the intended application region US915. Avoid
factory reset during normal updating because it clears configuration.

Reapply the captured sensor configuration after rollback when necessary. Repeat the same
telemetry checks. Record any outage and unproven data interval. Keep replay timestamp
restrictions in place.

## Record the result

Save a dated task record under `tmp/tasks/sensors/` with these fields:

| Field            | Required evidence                                                   |
| ---------------- | ------------------------------------------------------------------- |
| Identity         | Device name, DevEUI, site, model, hardware revision                 |
| Before and after | Firmware, application band, sub-band, raw status, UTC times         |
| Software         | Host OS, utility version, LA66 hardware and firmware, image hashes  |
| Configuration    | Private backup location and redacted comparison result              |
| Transfer         | Tool log, completion result, retry or rollback details              |
| Telemetry        | New frame counters, event times, readings, sink checks, queue state |
| Remaining work   | Datalog proof, firmware compatibility, or recovery items still open |

Keep OTA passwords, keys, and unredacted dumps outside tracked task evidence. Update the
[device inventory](../GIS/IHV%20Sensors.csv) only after verified device readback. Update the
firmware field for the transmitter and its associated probe rows. Then update the
[fleet guide](CHIRPSTACK.md#live-fleet), [TODO](../TODO.md#notes), and
[changelog](../CHANGELOG.md). If the LA66 must resume normal LoRaWAN use, restore its matching
application through the documented UART procedure. Keep its working bootloader intact.
