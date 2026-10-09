# Sensor packet loss, September 9, 2026

Fresh 72-hour window: 2026-09-06T18:46:58.971720+00:00 to 2026-09-09T18:46:58.971720+00:00
(UTC).

12 nodes have at least 3% missing counter values and weak or marginal radio measurements. The
largest losses are on the Ca upslope quad node and CO₂ unit 8 in P downslope. These are likely
RF-loss candidates. The main table excludes one confirmed ChirpStack rejection. Remaining rates
measure absence from the gateway archive, not proven RF-only loss.

## Sensors with likely RF loss

| Device            | Nice label                   | Block   | Slope     | Gateway-absent / span | Rate   | Median RSSI / SNR    |
| ----------------- | ---------------------------- | ------- | --------- | --------------------- | ------ | -------------------- |
| SE0X-LS-2         | Soil Sensor (Quad) - Ca      | Ca      | upslope   | 349 / 864             | 40.39% | -110.0 dBm / -0.8 dB |
| EM500-CO2-915M-8  | CO₂ Sensor - P               | P       | downslope | 115 / 429             | 26.81% | -111.0 dBm / -4.8 dB |
| SE0X-LS-4         | Soil Sensor (Quad) - B North | B North | downslope | 166 / 862             | 19.26% | -109.0 dBm / 1.0 dB  |
| EM500-CO2-915M-5  | CO₂ Sensor - B North         | B North | downslope | 79 / 431              | 18.33% | -113.0 dBm / -4.0 dB |
| EM500-CO2-915M-6  | CO₂ Sensor - Ca              | Ca      | upslope   | 67 / 431              | 15.55% | -111.0 dBm / -3.2 dB |
| EM500-CO2-915M-7  | CO₂ Sensor - F               | F       | downslope | 49 / 431              | 11.37% | -110.0 dBm / -0.4 dB |
| SE0X-LS-3         | Soil Sensor (Quad) - F       | F       | downslope | 92 / 864              | 10.65% | -109.0 dBm / 0.8 dB  |
| SE0X-LS-1         | Soil Sensor (Quad) - P       | P       | downslope | 88 / 865              | 10.17% | -109.0 dBm / 0.5 dB  |
| SDI-12-LS-US915-4 | Soil Matric Sensor - B North | B North | upslope   | 73 / 931              | 7.84%  | -108.0 dBm / 2.2 dB  |
| EM500-CO2-915M-2  | CO₂ Sensor - Cc              | Cc      | downslope | 21 / 430              | 4.88%  | -107.0 dBm / 3.2 dB  |
| EM500-CO2-915M-3  | CO₂ Sensor - B North         | B North | upslope   | 14 / 430              | 3.26%  | -107.0 dBm / 3.8 dB  |
| SE01-LS-3         | Soil Sensor - B North        | B North | upslope   | 27 / 893              | 3.02%  | -106.0 dBm / 4.0 dB  |

Each quad row covers its four probes, labeled with the same base name plus `Sensor 1` through
`Sensor 4`. They share one radio and one packet-loss rate. Exact probe labels and DevEUIs are
retained in the JSON evidence.

## Other active nodes

| Device               | Nice label                    | Block  | Slope       | Missing / span | Loss  |
| -------------------- | ----------------------------- | ------ | ----------- | -------------- | ----- |
| EM500-CO2-915M-1     | CO₂ Sensor - P                | P      | upslope     | 4 / 431        | 0.93% |
| EM500-CO2-915M-4     | CO₂ Sensor - F                | F      | upslope     | 5 / 431        | 1.16% |
| EM500-PP-4842        | Water Pressure Sensor         | Office | -           | 2 / 432        | 0.46% |
| SDI-12-LS-US915-1    | Soil Matric Sensor - P        | P      | upslope     | 12 / 864       | 1.39% |
| SDI-12-LS-US915-2    | Soil Matric Sensor - Cc       | Cc     | downslope   | 13 / 864       | 1.50% |
| SDI-12-LS-US915-3    | Weather Station - I           | I      | -           | 105 / 8641     | 1.22% |
| SDI-12-LS-US915-5    | Soil Matric Sensor - F        | F      | upslope     | 10 / 878       | 1.14% |
| SDI-12-LS-US915-6    | UV Sensor                     | I      | unspecified | 10 / 876       | 1.14% |
| SE01-LS-1            | Soil Sensor - Cc              | Cc     | downslope   | 12 / 880       | 1.36% |
| SE01-LS-2            | Soil Sensor - P               | P      | upslope     | 12 / 879       | 1.37% |
| SE01-LS-4            | Soil Sensor - F               | F      | upslope     | 7 / 874        | 0.80% |
| SenseCAP-S2103-CO2-1 | CO₂ Sensor - Office (Inside)  | Office | -           | 1 / 147        | 0.68% |
| SenseCAP-S2103-CO2-2 | CO₂ Sensor - Office (Outside) | Office | -           | 1 / 146        | 0.68% |

These smaller gaps do not establish RF problems. No analyzed active node had a counter reset or
repeated counter. The RAK earthquake node has no matching current ThingsBoard inventory entry.
The August audit recorded it as never joined.

[Fresh counters, radio summaries, and gap boundaries](../../../../sensors/chirpstack/reconciliation/2026-09-09-sensor-rf-summary.json)
preserve the evidence.

## Attribution check

**High-confidence RF attribution remains open.** The evidence strongly argues against
downstream delivery or storage as the main cause. It does not yet exclude losses inside the
gateway or between its forwarder and the primary MQTT broker.

The 12 candidates had 1,141 missing counter values. Of these, 1,140 have no matching raw
gateway receipt. One B North downslope quad packet reached the gateway and was rejected by
ChirpStack. The main table excludes that packet.

- All 22,870 native ChirpStack application records match raw gateway receipts within 1.81
  seconds.
- All candidate-device counters match between ThingsBoard and external PostgreSQL. None of
  their missing counters appears in the native application or MQTT archive.
- The gateway capture contains 26,408 CRC-valid frames over the wider 73-hour capture window.
  It has no data-frame pause longer than 90 seconds.
- All 4,086 in-window watchdog samples pass the selected broker, archive, replay-process,
  bridge, receipt-freshness, and restart checks. The largest sample interval is 75.16 seconds.
  This does not establish continuous monitoring between samples.
- The delivery ledger marks 22,870 events delivered to each sink. That status alone is
  insufficient, as the ATMOS exception shows.

The independent native PostgreSQL integration and raw gateway archive make a shared downstream
loss substantially less plausible. The weak radio measurements and earlier DR2 trials support
RF as the main cause of the large losses. No numerical confidence percentage is assigned.
Correlated records do not justify treating independent-loss assumptions as proven.

### Confirmed exceptions

| Device                                   | Counter | UTC time                     | Finding                                                                                                                                                |
| ---------------------------------------- | ------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| SE0X-LS-4, B North downslope quad        | 44323   | September 7, 01:59:13        | Valid-CRC FPort 2 frame reached the gateway. ChirpStack rejected it with `min margin value is -32`. This is not RF loss.                               |
| SDI-12-LS-US915-3, ATMOS weather station | 133150  | September 9, 02:30:10.797214 | Gateway, native application, MQTT archive, and external PostgreSQL retain the packet. ThingsBoard lacks its counter despite a delivered ledger status. |

The ATMOS device is outside the 12-candidate table. Its 1.22% total gap rate includes this
confirmed downstream exception in the original audit. The packet is now restored, with 28
values verified at its original timestamp. The quad parser repair is deployed and daily status
polling is restored. See the [diagnosis and recovery](packet-processing-defects-2026-09-09.md),
including the replay preflight limitation and permanent fixes still needed.

### Remaining proof boundary

The gateway publishes to the primary broker at QoS 0. The durable archive guarantee starts
after the primary broker accepts a message. A missing gateway-archive record therefore cannot
distinguish a missed RF reception from loss before broker acceptance. The gateway rejected the
available SSH key, so its receiver and forwarder logs have not been checked. Read those logs
and reconcile receive and publish counts before calling these rates confirmed RF loss. If those
historical records are unavailable, use a bounded observation with gateway-local capture and
matched server records.

The gateway's retained hourly metrics cover only 48 hours of this window. Aggregate counts do
not identify individual missing packets. They are not used as proof that every gateway
reception reached the archive.

[Attribution evidence](../../../../sensors/chirpstack/reconciliation/2026-09-09-sensor-rf-attribution.json)
retains counter identities, comparisons, capture hashes, and both exceptions.

## What we have done

| Change                                                                          | Measured effect                                                                             | Limit                                                                                                               |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Capped ADR at DR2 for CO₂ unit 5 on August 4                                    | Matched 24-hour loss fell from 17.01% to 8.72%, an 8.29 percentage-point reduction          | About 49% relative improvement, with residual loss                                                                  |
| Extended that profile to CO₂ units 6 and 8 on August 5                          | Unit 6 fell from 14.19% to 10.49%. Unit 8 fell from 16.89% to 14.08%                        | About 26% and 17% relative improvement, respectively                                                                |
| Enabled Milesight history and retransmission on all eight CO₂ nodes             | Readback confirmed both settings and one recent local history record per node               | Protects recoverable observations. Does not prove fewer RF losses or recovery of every missing observation          |
| Enabled synchronized logging and confirmed reporting on supported Dragino nodes | SDI-12 units 4–6 and SE01 units 1–4 acknowledged commands and switched to confirmed uplinks | No matched loss comparison proves the effect. SDI-12 units 1–3 need newer firmware for documented logging support   |
| Temporarily set Dragino reporting to 1,200 seconds                              | Verified reporting behavior and empty queues                                                | Superseded August 20 by 300-second reporting, except ATMOS at 30 seconds. No measured RF-loss reduction established |
| Added durable archive and per-sink replay                                       | Repository evidence documents receipt retention and sink recovery                           | Addresses delivery after reception. Cannot recover a transmission the gateway never received                        |

The initial supported-rate override failed to hold unit 5 below DR3. The custom ADR plugin
established the verified DR2 transition. All received September uplinks for units 5, 6, and 8
used DR2. Their current gap rates are 18.33%, 15.55%, and 26.81%. The matched trials support a
benefit at that time. They do not establish the effect under September conditions.

Sources:
[radio trials and rollout history](../../../../sensors/CHIRPSTACK.md#em500-radio-reliability),
[unit-5 trial](../../../../sensors/chirpstack/reconciliation/em500-co2-rf-pilot-audit.json),
[unit-6/8 trial](../../../../sensors/chirpstack/reconciliation/em500-co2-dr2-extension-rf-audit.json),
[history verification](../../../../sensors/CHIRPSTACK.md#durable-local-archive-live).

## Additional steps without new hardware

1. Trial a more conservative ADR setting on one weak node at a time. Use a family-specific plan
   and matched control nodes. Start with CO₂ units 8, 5, and 6. Require device acknowledgement
   and observed data-rate changes before measuring the result. A lower data rate can improve
   reception but increases airtime. Keep the existing approval boundary for changes outside
   units 5, 6, and 8.
2. Reposition existing radio enclosures or antennas where existing mounts and cables permit.
   Improve clearance from foliage and metal without moving measurement probes. Compare packet
   loss before and after each move. Do not promise an improvement before measurement.
3. Review reporting frequency and confirmed-uplink traffic against the required sampling
   resolution. Consider longer intervals or staggered reports where the data requirements
   permit. Treat congestion as a hypothesis. The August audit did not establish broad
   interference, and it does not describe September channel conditions.
4. Verify ADR settings and device transmit-power configuration with supported vendor tools. Use
   documented settings within the deployed regional profile. Received RSSI does not reveal
   actual transmitter power. Do not infer that maximum power is already active.
5. Complete timestamp-safe recovery for supported device history. Compare missing counters with
   the raw application and gateway archives before replay. This can improve data completeness
   but does not improve the physical RF path. Retain the existing hold on unsafe Dragino
   history requests.

These are recommendations, not configuration changes made by this report. ChirpStack documents
the effect of
[ADR and installation margin](https://www.chirpstack.io/docs/chirpstack/features/adaptive-data-rate.html).
The Things Network documents the
[data-rate and airtime tradeoff](https://thethingsnetwork.github.io/docs/lorawan/spreading-factors/).

## Method and limits

The collector read four ThingsBoard keys in non-overlapping six-hour windows: `f_cnt`, `rssi`,
`snr`, and `dr`. Each query used ascending order, no aggregation, and a 10,000-row limit. No
accepted query reached that limit. Inventory names, labels, blocks, and slopes come from
[IHV Sensors.csv](../../../../GIS/IHV%20Sensors.csv), joined through DevEUI. An empty slope is
reported as unspecified. The report does not infer it from coordinates.

Missing counts sum positive frame-counter jumps minus one. Loss divides this count by received
distinct counters plus missing counters. Counter resets start new segments. Repeated counters
do not add missing transmissions or enlarge the denominator. The first and last received
counters bound each observed span. Missing traffic outside those boundaries is not estimated.
Loss is measured in uplinks, not individual sensor measurements. Counter gaps can also include
uplinks without measurement data. Radio medians describe received packets only.

ThingsBoard gaps can include storage or integration losses. Weak radio measurements plus
repeated gaps support likely RF loss, not proof for every missing packet. This report does not
match each gap against gateway frames or exclude every shared outage. The August RF diagnosis
provides historical supporting evidence. September radio conditions and delivery infrastructure
can differ. The out-of-scope EM300-DI is excluded. The unjoined RAK node is listed separately
and is not classified as RF packet loss.
