# TEROS22 capture preparation and commissioning

The prepared profile is a bench candidate. It is not approved hardware configuration. It
supports one TEROS22 sensor, command slot 1, PAYVER 1, one F1 block and no EXT fields. It does
not support segmented DATAUP packets. Do not apply it to an unread field logger.

## Evidence and limits

The retained field packets lose temperature digits before server decoding. A nonpersistent B
North query returns a complete XR3 response. The preparation also finds a decoder issue for
complete frames: the current codec drops TAB while retaining outer CR/LF. The candidate keeps
TAB and removes exactly one outer CR/LF pair. The existing API parser then verifies the two
checksums. The live shared profile remains unchanged.

The
[METER integrator guide, pages 2–4 and 6–11](https://library.metergroup.com/Integrator%20Guide/18553%20TEROS%2022%20Integrator%20Guide.pdf)
defines XR3 framing and checksums. XR3 returns its result directly, without D0. Sensor firmware
and logger firmware are separate identities. The guide lists trailer type `k`. The identified B
North sensor instead returns checksum-valid `v`. Keep the actual trailer unchanged.

## Record the baseline

1. Isolate one sensor on one logger.
2. Record its identity, serial number, SDI-12 address and firmware.
3. Record the logger model, board revision and firmware.
4. Read the installed settings through supported local BLE or serial access.
5. Retain only command, cut, conversion, framing, timing, power, cadence and radio settings.
6. Exclude keys, passwords and other credential fields from project records.
7. Record all command slots and the exact rollback settings.

Stop if another slot is active, EXT fields are enabled or the baseline is incomplete. The
candidate changes global ALLDATAMOD, PAYVER and DATAUP settings. Another active command needs a
separate reviewed profile.

The
[Dragino command definitions](https://wiki.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/sdi-12-lb/#234-define-periodically-sdi-12-commands-and-uplink)
state that DATACUT overrides full-response mode. CMDEAR clears COMMAND and DATACUT together
within the selected range. DATACONV can change the representation. Its reset syntax is not
established here. Verify that conversion is inactive. Do not guess a reset command.

## Prepare the local candidate

Use the exact reviewed codec snapshot as the source. Export the current profile before any
future installation. Stop if its hash differs from the reviewed baseline. The preparation tool
has no device, profile or database writer.

```bash
python -m sensors.chirpstack.teros22_capture prepare \
  --source tests/fixtures/operational_evidence/teros22/sdi12-codec-20261112.js \
  --output tmp/ihv-health-evidence/teros22-candidate-UNIQUE \
  --address 0 --payload-capacity 38
```

Address `0` and capacity `38` are example inputs. Identify each sensor address separately.
Prove the capacity before activation. The tool preserves existing output directories.

The candidate command sequence is:

```text
AT+CMDEAR=1,1
AT+COMMAND1=0XR3!,1,0,0
AT+ALLDATAMOD=1
AT+PAYVER=1
AT+DATAUP=0
```

The four COMMAND parameters select XR3, a one-second receive wait, no D0 and no logger
validation. Downstream checks validate the complete METER frame. Confirm that the installed
logger firmware supports this syntax. These commands are preparation output. The tool does not
send them.

## Verify power and radio capacity

Measure the supply at the sensor under load. METER specifies 4 to 15 V and at least 15 mA. Do
not use the logger's 3V3 rail as the sensor supply. Verify startup and power-hold timing before
the first command. A receive timeout is not a power-startup delay. The candidate sets no power
timer. Preserve existing power settings until measured evidence supports a change.

The observed response needs 24 application bytes with the logger wrapper. The range-endpoint
test needs 28 bytes. This is a test budget, not a guaranteed maximum response length. Reject
larger packets when they exceed the effective capacity. Never cut their fields to make them
fit.

[LoRa Alliance RP002-1.0.3, section 2.5.6](https://lora-alliance.org/wp-content/uploads/2021/05/RP002-1.0.3-FINAL-1.pdf#page=34)
permits only 11 application bytes at US915 DR0 without FOpts. DR1 permits 53 bytes before FOpts
consume space. Confirm capacity across every permitted ADR state and MAC-option load. Do not
force a higher rate without link evidence. Segmentation needs a separate reassembly contract
and is outside this candidate.

## Qualify one unit

1. Save the candidate, original profile assignment and exact rollback before changing the owned
   slot.
2. Confirm all activation gates in `manifest.json`.
3. Create a separate candidate device profile for the selected logger.
4. Preserve its radio settings and install the generated `codec.js` in that candidate profile.
5. Keep the shared SDI-12-LS and Apogee profiles unchanged.
6. Apply the candidate logger settings through a supported configuration path.
7. Read back the complete settings and compare them with the candidate.
8. Capture console bytes and scheduled FPort 2 bytes from the same measurement.
9. Check the complete F1 packet with the local verifier.

```bash
python -m sensors.chirpstack.teros22_capture check \
  --uplink-hex FULL_APPLICATION_PAYLOAD_HEX --address 0 --payload-capacity 38
```

The verifier checks one complete packet. It does not qualify firmware, timing, radio margin,
sensor identity or calibration. It requires complete decimal fields under the current API
quality contract. Stop on unexpected formatting instead of adding missing digits.

Compare console text, candidate codec output and API values across wet, dry, cold and warm
cases. Include the range-endpoint test vectors without treating them as physical calibration.
Keep both checksums and the original numerical values. Confirm numeric-field completeness and
preserve calibration uncertainty. Require repeatable scheduled capture before fleet rollout.

## Commission each new sensor

Repeat identity, wiring, settings and scheduled-capture checks for every new unit. Record its
location, depth, installation date and logger assignment. Register its device and block mapping
through the existing provisioning workflow. Validate the intended sinks and public quality
flags before deployment. Keep uncertain values excluded from interpretations.

Restore the original profile assignment, recorded slot and global settings if qualification
fails. Verify the restored settings and the original reporting path. Preserve stored history
and failure evidence. Do not clear flash records or rewrite historical observations. Do not
edit Google reports.
