# DLOS8N + LA66 USB relay power budget

Updated 2026-09-18. Planning estimates, not measurements of the user's gateway. Assumptions: 12
V DC input, Wi-Fi disabled, no cellular modem, PG1302 continuously receiving, LA66 USB
performing the additional relay radio role. Radio settings/traffic and actual firmware
operation remain untested.

## Actual photographed power kit

Source: `../photos/solar-kit.png`, copied from the photo supplied in this discussion.

- Battery: 24,000 mAh / **88.8 Wh**.
- Output: **12 V / 1.2 A** or 5 V / 2 A.
- Charging instructions specify a **20 W solar panel**; its actual output has not been
  measured.
- Input: 9–12 V; connector DC 5.5 x 2.1 mm.
- Listed operating temperature: 0–45 C.

These replace assumptions from an earlier, different Zorpook 10 W / 74 Wh product discussion.
Do not apply that old kit's capacity to this photo. The 24 Ah capacity is at cell voltage
(88.8/24 = 3.7 V), not 12 V. At 12 V, 88.8 Wh is 7.4 Ah ideal before losses.

## Vendor gateway measurements

[Dragino DLOS8N manual, section 7](https://wiki.dragino.com/docs/LoRaWAN-Gateway/outdoor-gateways/dlos8n/),
checked 2026-09-18. Selected 12 V DC rows:

| Test mode                    |      Current |     Input power |
| ---------------------------- | -----------: | --------------: |
| Starting                     |    98–154 mA |   1.176–1.848 W |
| No network                   |   155–166 mA |   1.860–1.992 W |
| Wi-Fi/internet, LoRa started |   150–160 mA |   1.800–1.920 W |
| Wi-Fi/internet, LoRa and 4G  |   160–226 mA |   1.920–2.712 W |
| 4G connection, LoRa started  |   117–227 mA |   1.404–2.724 W |
| Manual send / receive        | 155 / 160 mA | 1.860 / 1.920 W |

The manual does not provide a tested no-Wi-Fi/no-cellular LA66 relay row. 'No network' does not
prove the Wi-Fi radio is disabled. Use **2.0 W as a provisional base**, without subtracting an
invented Wi-Fi saving. Product nominal consumption of 12 V at 300–500 mA equals 3.6–6 W, but is
a separate nominal specification, not the above measured modes. The input adapter rating is
also not operating consumption or a measured startup peak.

## What the LA66 changes

The gateway Linux CPU and concentrator remain powered to receive weak devices. Relay mode does
not turn this into a sleeping LoRa sensor. The added USB radio retransmits traffic; its average
draw depends on airtime, with additional USB bridge/regulator consumption and possible CPU-load
changes.

[Dragino LA66 USB manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/lora-modules-accessories/la66-usb-lorawan-adapter/)
lists 5 V input, LoRa RX current <9 mA, TX <90 mA at +17 dBm and 108 mA at +22 dBm. These are
labeled LoRa currents, not a measured complete USB-dongle input-power budget. The bare module's
microamp low-power specification cannot be used for an active USB relay.

Illustrative calculation, deliberately charging the listed radio current at the full 5 V USB
supply (not claiming this is its actual internal rail):

```text
P_RX_proxy = 5 * 0.009 = 0.045 W
P_TX_proxy = 5 * 0.108 = 0.540 W
P_added = [0.045*(1-D) + 0.540*D + 0.050] / 0.85
```

D = fraction of time transmitting at +22 dBm. 0.050 W is an ASSUMED USB bridge/regulator
overhead, not a vendor measurement. 0.85 is an ASSUMED gateway 12-to-5 V efficiency. The
receive proxy between transmissions is a budgeting assumption; actual relay radio receive/idle
behavior must be measured. This formula is illustrative, not a bound on all loads.

| TX airtime fraction                     | Additional input power in this model |
| --------------------------------------- | -----------------------------------: |
| 0%                                      |                              0.112 W |
| 1%                                      |                              0.118 W |
| 10%                                     |                              0.170 W |
| 100% (electrical sensitivity case only) |                              0.694 W |

The 100% row is not a proposed operating mode. More devices, longer packets, higher spreading
factor and retries increase airtime. +22 dBm is RF output power (about 158 mW), not electrical
input power. Neither USB bridge overhead nor CPU workload has been measured here.

For preliminary light/moderate-traffic sizing, reserve **0.2–0.5 W extra** above the 2 W base:
**2.2–2.5 W total**, about 10–25% more. This is an engineering allowance, not a guaranteed
operating range. Use **2.5 W / 60 Wh per day** as the working design point, and show 3 W
sensitivity until measured.

## Battery autonomy with no solar

Assume 80% of nominal battery energy is delivered to the gateway after conversion, cutoff and
usable-capacity allowances: 88.8 * 0.8 = 71.04 Wh. This percentage is an assumption and does
not establish cold-weather/aged-battery performance.

| Gateway input load       | Daily energy | Ideal 88.8 Wh runtime | Runtime at assumed 80% delivered energy |
| ------------------------ | -----------: | --------------------: | --------------------------------------: |
| 2.0 W base               |        48 Wh |                44.4 h |                                  35.5 h |
| 2.2 W relay estimate     |      52.8 Wh |                40.4 h |                                  32.3 h |
| 2.5 W relay design point |        60 Wh |                35.5 h |                                  28.4 h |
| 3.0 W sensitivity        |        72 Wh |                29.6 h |                                  23.7 h |

At 2.5 W, three no-sun days need 180 Wh delivered, or **225 Wh nominal** at the same 80%
assumption. Battery capacity provides reserve; it cannot fix a sustained daily solar deficit.

## Solar energy balance

Assume 75% panel-to-load net daily yield, including charging/output losses. This is an
independent end-to-end energy-yield assumption, not another factor to multiply into the battery
autonomy figures.

```text
E_solar_per_day = 20 W * peak_sun_hours * 0.75
```

| Equivalent full-sun hours/day | Net daily solar energy |
| ----------------------------- | ---------------------: |
| 2                             |                  30 Wh |
| 3                             |                  45 Wh |
| 4                             |                  60 Wh |
| 5                             |                  75 Wh |

At 2.2 W, break-even requires 52.8/15 = **3.52 peak-sun-hours/day**; at 2.5 W, **4.0
hours/day**. At four hours the 2.5 W case has no surplus to recover from a cloudy day. Five
hours gives only 15 Wh/day surplus. Peak-sun-hours mean equivalent full-rated output, not
daylight hours. No site-specific winter irradiance, shading or panel orientation was provided.

Conclusion: the photographed 20 W/88.8 Wh kit could sustain the estimated relay load in
favorable sun, but offers roughly one day of practical no-sun reserve and little recharge
margin at four peak-sun-hours. It is not established as reliable year-round unattended power.
The main issue is daily energy and reserve, not the modest added LA66 load.

At 2.5 W the average 12 V current is about 208 mA, below the kit's stated 1.2 A output. This
does not test startup/transmit peaks, regulation, low-load auto-off or simultaneous
charging/output. Check the actual unit's behavior and connector polarity. Respect its listed
0–45 C operating range.

## Validation needed

Measure energy at the gateway's 12 V input for 24 hours with the actual relay software, Wi-Fi
disabled and representative traffic, including TX bursts and startup. Record packet count,
airtime/SF, RF power, and USB current if available. Verify operation through loss of IP
connectivity: the DLOS8N manual documents an Internet Detect watchdog that can reboot the
gateway after 15 minutes offline. Configure that appropriately for an intentional LoRa-only
relay. Final solar sizing needs worst-season site yield and required cloudy-day reserve.
