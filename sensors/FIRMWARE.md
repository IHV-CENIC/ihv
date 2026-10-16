# Update Dragino sensor firmware OTA with the LA66

Use this procedure to update one IHV Dragino sensor through an LA66 USB adapter. Connect the
laptop to the LA66 over USB. The LA66 sends the image wirelessly to the sensor through the
private Dragino LoRa update protocol. ChirpStack supplies firmware status and telemetry checks.

The sensor stays on its normal wiring. This workflow requires no separate USB-to-TTL adapter
connected to the sensor. One-time LA66 preparation uses the adapter's own USB serial port.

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

## Software and firmware downloads

Software and firmware files are stored outside Git. A fresh checkout does not contain them. Use
these sources:

- [IHV rebuilt Mac app](s3://ihv-cenic/IHV_UPLOAD/_reference/sensor-reference/dragino-OTA-Firmware/OTA_Update.app/):
  `s3://ihv-cenic/IHV_UPLOAD/_reference/sensor-reference/dragino-OTA-Firmware/OTA_Update.app/`.
- [Dragino OTA tools and dongle firmware](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#31-required-components):
  follow the official download links for other versions, original packages, and supporting
  files.
- [Dragino LA66 USB manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/):
  adapter setup and recovery instructions.
- The exact sensor model manual: application images and release notes for that model and band.

Use an authenticated S3 client with the [project storage endpoint](../storage/README.md). This
private S3 path is an application-bundle prefix, not a single archive file. Retrieve the
complete bundle. Preserve its executable permissions and symbolic links when restoring it on a
Mac.

Select the sensor application separately for each model and regional band. These filenames
identify artifacts to obtain from the sources above. They are not repository paths.

| Artifact                       | Role                    | Selection rule                                               |
| ------------------------------ | ----------------------- | ------------------------------------------------------------ |
| IHV `OTA_Update.app`           | Rebuilt Mac utility     | Intel x86-64, based on vendor v1.1                           |
| Dragino Sensor Manager Utility | Vendor utility          | Select the required host version from the official downloads |
| `LA66 OTA DONGLE v1.1.bin`     | LA66 update application | Use with an intact bootloader                                |
| `OTA_Firmware v1.0.bin`        | Legacy dongle image     | Exclude from this procedure                                  |

Check that the selected utility contains the **OTA Update Firmware** screen. Adapter
preparation also needs **UART Update Firmware**. Confirm support for the required regional
band. Verify application launch and USB access on the selected host before preparing an
adapter. Record package versions, hashes, and host checks in the dated task record.

### Mac preparation

The legacy Mac application uses Intel translation on Apple Silicon. Use the
[Apple Intel-app guidance](https://support.apple.com/en-us/102527) for the installed macOS
version.

Obtain the rebuilt `OTA_Update.app` from the IHV S3 path above. Copy the complete application
bundle into `/Applications`. Open `OTA_Update.app` from Finder. If using an original vendor
archive instead, preserve its complete extracted directory and support files.

Check that the application opens and lists the LA66 serial port. Do not press **Start** during
this software check. Use the Windows package if the Mac application cannot open or access the
adapter. Record the host check separately from the firmware audit.

Record the exact macOS warning before changing the application. A **damaged** warning needs
package and signature checks. An **Apple could not verify** warning can require approval for
that application in **System Settings → Privacy & Security → Open Anyway**. Follow
[Apple's application-opening guidance](https://support.apple.com/en-us/102445) after checking
the source. A local signature repair does not provide Apple notarization. Keep host-specific
repair steps and launch results in the dated task record.

### Windows preparation

Download the Windows package through the official Dragino links above. Extract the complete
archive with a suitable extractor. Run `Dragino_Sensor_Manager_Utility.exe` from its extracted
directory. Keep the DLLs, UI files, configuration files, and `OTA_Frequency.txt` beside it.
Select the Windows COM port for the adapter.

A VM must own the LA66 USB device throughout the transfer. Close host serial tools before
attaching the device to the VM. Verify utility execution and CP210x driver support before using
Windows ARM or a VM. Use a Windows computer with working CP210x serial access if that path
fails.

## Check the sensor version

Read the sensor firmware version from its ChirpStack status uplink. The LA66 serial console
reports the adapter firmware. Use the status uplink to verify the remote sensor version.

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

### Record existing configuration and the OTA credential

Save the available configuration records in ignored `_private/` storage. Use project setup
records, prior configuration backups, and recorded downlinks. Include the reporting interval,
sub-band, payload mode, SDI commands, response delays, data cuts, conversion settings, and
probe addresses. Keep a reference to the existing LoRaWAN credentials.

Mark settings whose current values are unverified. Resolve settings needed for recovery before
updating. These records are a configuration baseline, not a fresh full configuration readback
through the LA66.

Obtain the sensor's **16-character hexadecimal OTA password** from its shipped label or a
vendor-confirmed replacement. Dragino describes it as the last 16 hexadecimal characters of the
APPSKEY on the device. Use the
[official OTA password guidance](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#42-where-to-find-ota-password).
The sensor UART PIN and LoRaWAN AppKey serve different purposes. Do not substitute them or
derive the OTA password from a current server session key.

Keep OTA passwords and keys outside tracked task evidence. Record the DevEUI, hardware
revision, version, image hash, and redacted configuration results in the task record.

## Select the images

Select two distinct application images:

| Image                                 | Target           | Use                                                   |
| ------------------------------------- | ---------------- | ----------------------------------------------------- |
| LA66 OTA DONGLE v1.1                  | LA66 USB adapter | One-time adapter preparation over its USB serial port |
| Sensor application without bootloader | Remote sensor    | Wireless transfer through the prepared LA66           |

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

## Prepare the LA66 once over USB

Reuse an adapter already verified with the v1.1 dongle application and an intact bootloader.
Otherwise, prepare it as below. These steps target the LA66 itself through USB. Sensor updates
use the wireless OTA screen in the next section.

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

If the LA66 bootloader is missing, stop adapter preparation. Follow the revision-specific
recovery instructions in the LA66 manual before returning here. Verify the recovered bootloader
before loading the v1.1 dongle application.

## Update one sensor wirelessly through the LA66

Start with one supported device. Continue to another device only after the first passes
verification.

### Before the transfer

1. Save a fresh ChirpStack firmware status and the private configuration baseline.
2. Record the target profile, reporting interval, sub-band, recent readings, and pending
   downlinks.
3. Record the selected image and rollback image hashes.
4. Arrange stable laptop, adapter, and sensor power.
5. Record the maintenance start time in UTC.

Confirm that the configuration baseline includes the settings for every attached probe. Keep
the sensor region and LoRaWAN registration unchanged. The vendor utility example changes
regions for demonstration. IHV's update uses US915 before and after the transfer.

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
**DEUI_File** option unused for this first-device workflow. The official
[PC OTA instructions](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#33-ota-update-firmware-via-pc)
show these fields and their order.

## Verify before updating the next node

1. Read a fresh ChirpStack status and confirm the selected version and US915 application band.
2. Compare reported settings and observed behavior with the saved configuration baseline.
3. Verify a successful join or resumed uplinks in ChirpStack.
4. Verify at least two new normal measurement uplinks at the expected interval.
5. Compare their decoded values and timestamps across the archive, ThingsBoard, and InfluxDB.
6. Verify that the task downlinks completed without deleting unrelated queue entries.
7. Record the result and maintenance end time.

Confirm the original probe readings and their units. Keep valid negative matric-potential
values. For weather stations and multi-probe nodes, verify the full expected field set. Do not
replace an IHV decoder with a generic vendor decoder during a firmware update. The
[decoder and sink rules](CHIRPSTACK.md#dragino-decoder-and-sink-safety-live) remain in force.

Validate new features in a separate task after the OTA update passes these checks. Check the
[project guardrails](CHIRPSTACK.md#dragino-and-sensecap-guardrails) before changing datalog
settings or sending history requests such as `0x31`. Keep those restrictions in force after
firmware changes. An OTA update does not qualify embedded timestamps for canonical historical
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
| Wrong application image               | Repeat the LA66 OTA procedure with the verified previous sensor application.           |
| Missing or damaged bootloader         | Stop OTA attempts and follow the affected device manual for recovery.                  |

Keep stable power while the tool reports an active transfer. Retry only after recording an
explicit failure or confirming that the transfer has stopped. Dragino notes that some failed
sessions require restarting the tool. Stop the remaining fleet updates until the first node
passes verification.

The displayed bootloader OTA band can differ after an image change or configuration erase. Use
the
[vendor explanation](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#48-why-i-see-bootloader-has-different-frequency-vs-the-firmware-frequency-band)
before selecting recovery frequencies. Keep the intended application region US915. Avoid
factory reset during normal updating because it clears configuration.

Restore the saved sensor settings through supported configuration methods when necessary.
Repeat the same telemetry checks. Record any outage and unproven data interval. Keep replay
timestamp restrictions in place.

## Record the result

Save a dated task record under `tmp/tasks/sensors/` with these fields:

| Field            | Required evidence                                                   |
| ---------------- | ------------------------------------------------------------------- |
| Identity         | Device name, DevEUI, site, model, hardware revision                 |
| Before and after | Firmware, application band, sub-band, raw status, UTC times         |
| Software         | Host OS, utility version, LA66 hardware and firmware, image hashes  |
| Configuration    | Private baseline location, unknown settings, and comparison result  |
| Transfer         | Tool log, completion result, retry or rollback details              |
| Telemetry        | New frame counters, event times, readings, sink checks, queue state |
| Remaining work   | Datalog proof, firmware compatibility, or recovery items still open |

Keep OTA passwords, keys, and unredacted dumps outside tracked task evidence. Update the
[device inventory](../GIS/IHV%20Sensors.csv) only after verified device readback. Update the
firmware field for the transmitter and its associated probe rows. Then update the
[fleet guide](CHIRPSTACK.md#live-fleet), [TODO](../TODO.md#notes), and
[changelog](../CHANGELOG.md). Keep the LA66 dongle application installed for later OTA updates.
For a return to normal LoRaWAN use, follow the LA66 manual separately.

## Android

Use the Android Device Tool with the same LA66 and sensor images described above. The tablet
replaces the laptop. Use Dragino's
[mobile OTA instructions](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#32-ota-update-firmware-via-mobile-phone--la66)
for the app screens and its official download links for other app versions.

### Connect the tablet and LA66

1. Connect the LA66 through a USB adapter that supports the tablet's USB host/OTG mode.
2. Enable OTG in the tablet settings if that model requires it.
3. Approve the Android USB device prompt for Device Tool.
4. Confirm that Device Tool detects the LA66 before selecting an upgrade.

If detection fails, check the USB adapter, cable, OTG setting, and app USB permission. An
installed app alone does not establish USB access. Close another app that owns the adapter.

Copy the approved `.bin` files to a location available through the Android file picker. Keep
the LA66 dongle image separate from the sensor image. Record filenames and hashes in the same
task record used for the desktop workflow.

### Prepare the LA66 from Android if needed

Skip this step when the adapter already has a verified OTA DONGLE v1.1 application. Otherwise,
use **Upgrade Device → LA66** and **SELECT UPGRADE FILE** to select the
`LA66 OTA DONGLE v1.1.bin` image. Press **Start** and wait for explicit completion.

This operation updates the USB adapter itself. It requires an intact LA66 bootloader. If the
adapter previously received OTA DONGLE v1.0, follow the
[vendor bootloader recovery guidance](https://wiki.dragino.com/docs/LoRaWAN-Firmware-Update/lorawan-ota-upgrade-mode/#44-how-to-update-the-la66-ota-dongle-v11-via-mobile-phone)
before proceeding.

### Update the sensor from Android

Complete the inventory, configuration baseline, and image checks above first. Use the **LB**
workflow described in Dragino's mobile instructions for the supported LB/LS sensor family.

1. Open **Upgrade Device → LB**.
2. Enter the target sensor DevEUI and its 16-character OTA password in the **PIN** field.
3. Select the sensor's current OTA band, normally **US915** for this fleet.
4. Select the verified application-only sensor `.bin` file.
5. Reset or reactivate the target sensor and press **Start**, following the app's prompts.
6. Keep USB and power connected until the app reports success or an explicit failure.

Dragino's Android instructions place sensor reset immediately before **Start**. For supported
LB/LS nodes, holding ACT for five seconds provides the documented reset alternative. Follow the
exact sensor manual for its button behavior. If discovery times out, save the result before
retrying that sensor's reset.

After success, repeat
[the ChirpStack and telemetry checks](#verify-before-updating-the-next-node) before updating
another node. Save the Android app version and transfer result in
[the task record](#record-the-result). A success message alone does not verify the installed
sensor version or reporting behavior.
