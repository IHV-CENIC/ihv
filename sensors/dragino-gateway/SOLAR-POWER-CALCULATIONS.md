# DLOS8N + LA66 USB relay power budget

Updated 2026-09-22. Planning estimates, not measurements of our gateway. Assumptions: 12 V DC
input, Wi-Fi disabled, no cellular modem, PG1302 continuously receiving, LA66 USB performing
the additional relay radio role. Radio settings/traffic and actual firmware operation remain
untested.

## Actual photographed power kit

Source:
[solar-kit.png](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/photos/solar-kit.png),
copied from the photo supplied in this discussion.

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

## Explicit stage-by-stage model

This section replaces the earlier blanket 80% battery and 75% solar factors. All efficiencies
below are **engineering assumptions**, not measured specifications of this kit. The low/high
cases are sensitivity scenarios, not confidence bounds. Controller topology, battery wiring,
and converter curves are unknown.

```text
20 W panel
  -> real-world panel output factor
  -> solar cable/connectors
  -> charge controller / voltage matching
  -> battery charge/discharge energy loss
  -> battery output converter to 12 V
  -> output cable/connectors
  -> DLOS8N input (gateway base + LA66 USB branch)
```

The battery may not physically be a single 3.7 V cell group: its 24 Ah rating is expressed at a
3.7 V equivalent. Therefore we call the output stage a converter, without assuming a specific
boost topology. The model routes all harvested energy through storage. If the kit has a direct
daytime power path, actual daytime losses may be lower. Charging while supplying the gateway
has not been verified.

### 1. Gateway and USB load: work backward from the load

The vendor's approximately 2 W gateway figure is already measured at its 12 V input. It already
includes the base gateway's internal conversion losses; do not divide that 2 W by an internal
efficiency again.

For the additional USB branch, keep the earlier conservative 5 V radio-current proxy:

```text
Example TX fraction D = 1% = 0.01
Radio average current = 9 mA * 0.99 + 108 mA * 0.01 = 9.99 mA
Radio USB-side power proxy = 5 V * 0.00999 A = 0.04995 W
Assumed USB bridge/other overhead = 0.050 W
Total USB-side load = 0.09995 W
Assumed gateway 12-to-5 V efficiency = 85%
Additional gateway-input power = 0.09995 / 0.85 = 0.11759 W
Conversion loss in this branch = 0.11759 - 0.09995 = 0.01764 W
Modeled gateway + radio = 2.000 + 0.11759 = 2.11759 W
Daily modeled energy = 2.11759 * 24 = 50.82 Wh
```

A 1% fraction is 864 seconds of relay transmission per day. For example, 864 packets/day with
one second airtime each produce 1%; the one-second airtime is illustrative, not a computed
airtime for our packets. More generally:

```text
D = packets_per_day * airtime_seconds_per_packet / 86400
```

Include retransmissions and all transmissions by that radio. Airtime depends on the complete
relay frame, spreading factor, bandwidth, coding rate, and preamble.

The 5 V proxy effectively allows for a lossy internal radio supply rather than treating the
listed currents as proven total USB input measurements. For illustration only, if the radio
uses a 3.3 V linear-regulated rail, ideal linear-regulator efficiency is 3.3/5 = 66%; the 5 V
current proxy already includes that voltage drop. **Do not apply another 66% factor to the
proxy.** The actual LA66 USB board revision and internal power path need verification.

At 1% TX, varying assumed bridge overhead from 0.025–0.100 W and USB conversion efficiency from
90–75% gives an additional input load of:

```text
Low:  (0.04995 + 0.025) / 0.90 = 0.0833 W
High: (0.04995 + 0.100) / 0.75 = 0.1999 W
```

Allowing for unknown base draw, CPU work and operating variation, retain **2.5 W at the gateway
input** as the design allowance. It is 0.382 W above the 1%-TX illustrative model,
approximately 18% margin. This is not a measured maximum.

```text
Gateway-input energy/day = 2.5 W * 24 h = 60 Wh
Average gateway current at 12 V = 2.5 / 12 = 0.2083 A
Kit's labeled output rating = 12 V * 1.2 A = 14.4 W
```

The rating provides ample nominal steady-state power for this estimate, but does not establish
transient behavior, regulation, or low-load auto-off.

### 2. Efficiency and usable-capacity assumptions

| Stage / factor                              | Low-yield case | Central case | High-yield case | Reason for allowance                                                                    |
| ------------------------------------------- | -------------: | -----------: | --------------: | --------------------------------------------------------------------------------------- |
| Panel real-world output factor              |            80% |          90% |             95% | Temperature, dirt, nameplate mismatch; excludes irradiance already counted in sun-hours |
| Solar cable/connectors                      |            97% |          98% |             99% | Resistive/connector loss                                                                |
| Controller / voltage matching               |            75% |          90% |             95% | Unknown MPPT/PWM/linear topology and panel matching                                     |
| Battery energy round-trip efficiency        |            90% |          95% |             98% | Charge/discharge energy loss; separate from usable capacity                             |
| Battery-to-12 V converter                   |            80% |          88% |             93% | Low-load conversion loss                                                                |
| 12 V output cable/connectors                |            97% |          98% |             99% | Resistive/connector loss                                                                |
| Usable fraction of nominal battery capacity |            75% |          90% |             95% | Cutoff, capacity tolerance, age/temperature allowance; not an efficiency                |

These factors could be worse with shading, cold, a poorly matched charger, or an aged battery.
The central 90% controller estimate should not be mistaken for evidence that the kit has MPPT.
A cable loss can be refined from measured loop resistance: P_loss = I²R and efficiency = 1 -
I²R/P_in. At 0.21 A, a 1 ohm loop loses about 0.044 W; the 2% output-cable allowance is about
0.051 W at the design load.

For converter losses, these are effective efficiencies at the operating load, intended to
include converter overhead. Do not add the same converter's quiescent draw again. A separately
measured controller standby draw is an additional load; for example 0.02 W at the battery
boundary adds 0.48 Wh/day there.

### 3. Battery capacity and output losses

```text
Nominal energy = 24 Ah * 3.7 V equivalent = 88.8 Wh
Usable cell energy = 88.8 * 0.90 = 79.92 Wh
After output converter = 79.92 * 0.88 = 70.3296 Wh
After output cable = 70.3296 * 0.98 = 68.9230 Wh delivered
Nominal-to-delivered fraction = 0.90 * 0.88 * 0.98 = 77.616%
Usable delivered capacity at 12 V = 68.9230 / 12 = 5.744 Ah
Runtime at 2.5 W = 68.9230 / 2.5 = 27.57 hours
```

Do not apply battery round-trip efficiency to an already-full battery's stated stored energy.
It applies when computing how much incoming solar energy replenishes discharged energy.
Usable-capacity fraction applies to autonomy, not to each day's harvested energy.

| Gateway input load | Daily energy | Central battery-only runtime |
| ------------------ | -----------: | ---------------------------: |
| 2.0 W              |      48.0 Wh |                      34.46 h |
| 2.2 W              |      52.8 Wh |                      31.33 h |
| 2.5 W              |      60.0 Wh |                      27.57 h |
| 3.0 W              |      72.0 Wh |                      22.97 h |

At 2.5 W, battery autonomy across the assumed low/central/high cases is:

- Low: 88.8 × 0.75 × 0.8 × 0.97 = **51.68 Wh delivered**, or **20.67 hours**.
- Central: 88.8 × 0.9 × 0.88 × 0.98 = **68.92 Wh delivered**, or **27.57 hours**.
- High: 88.8 × 0.95 × 0.93 × 0.99 = **77.67 Wh delivered**, or **31.07 hours**.

### 4. Daily load referred back to the battery and panel

At the 2.5 W design point:

```text
Energy required at gateway = 60.000 Wh/day
Before output cable = 60 / 0.98 = 61.224 Wh/day
Before 12 V converter = 61.224 / 0.88 = 69.573 Wh/day
Before battery round-trip loss = 69.573 / 0.95 = 73.235 Wh/day
Before charge controller = 73.235 / 0.90 = 81.372 Wh/day
Before solar cable = 81.372 / 0.98 = 83.032 Wh/day
Equivalent panel-nameplate energy = 83.032 / 0.90 = 92.258 Wh/day
Required peak-sun-hours = 92.258 / 20 W = 4.613 hours/day
```

Peak-sun-hours represent integrated irradiance on the panel plane relative to 1,000 W/m², not
daylight duration. If a solar estimate already includes temperature, wiring or controller
losses, do not apply those same losses again. No location-specific winter irradiance or shading
has been included.

### 5. Forward calculation: four peak-sun-hours

| Stage                 | Calculation   | Energy remaining | Loss at this stage |
| --------------------- | ------------- | ---------------: | -----------------: |
| Nameplate × sun-hours | 20 W × 4 h    |        80.000 Wh |     Not applicable |
| Panel output factor   | 80.000 × 0.9  |        72.000 Wh |           8.000 Wh |
| Solar cable           | 72.000 × 0.98 |        70.560 Wh |           1.440 Wh |
| Charge controller     | 70.560 × 0.9  |        63.504 Wh |           7.056 Wh |
| Battery round-trip    | 63.504 × 0.95 |        60.329 Wh |           3.175 Wh |
| 12 V converter        | 60.329 × 0.88 |        53.089 Wh |           7.239 Wh |
| Output cable          | 53.089 × 0.98 |        52.028 Wh |           1.062 Wh |

Total modeled panel-to-gateway yield = 0.90 × 0.98 × 0.90 × 0.95 × 0.88 × 0.98 = **65.03%**.

At four sun-hours, delivery is **52.03 Wh/day**, versus **60 Wh/day** load: a **7.97 Wh/day
deficit**. This is more conservative than the previous lumped 75% yield assumption. The revised
central estimate is **4.61 hours/day to break even**, rather than 4.0; no new hardware
measurement caused this change, only a more explicit loss model.

| Peak-sun-hours/day | Central solar delivery | Surplus/deficit against 60 Wh/day |
| ------------------ | ---------------------: | --------------------------------: |
| 2                  |               26.01 Wh |                         -33.99 Wh |
| 3                  |               39.02 Wh |                         -20.98 Wh |
| 4                  |               52.03 Wh |                          -7.97 Wh |
| 5                  |               65.03 Wh |                          +5.03 Wh |
| 6                  |               78.04 Wh |                         +18.04 Wh |

### 6. Sensitivity: how uncertain efficiencies affect solar sizing

| Scenario | Combined panel-to-load yield | Solar delivery at 4 sun-hours | Sun-hours needed at 2.5 W |
| -------- | ---------------------------: | ----------------------------: | ------------------------: |
| Low      |                       40.65% |                  32.52 Wh/day |                7.38 h/day |
| Central  |                       65.03% |                  52.03 Wh/day |                4.61 h/day |
| High     |                       80.62% |                  64.49 Wh/day |                3.72 h/day |

### 7. Recharge margin and larger-system examples

Break-even only maintains battery state on average. Recovery after cloudy weather requires a
surplus. With five sun-hours and the central assumptions:

```text
Solar delivery = 20 * 5 * 0.6503445 = 65.03 Wh/day
Daily load = 60 Wh/day
Surplus = 5.03 Wh/day
Recovery from one zero-solar day = 60 / 5.03 ≈ 11.9 subsequent five-sun-hour days
```

This uses gateway-delivered-equivalent energy throughout. Recovery assumes no further deficit
days and that charging is not limited or clipped. At four sun-hours the central model never
recovers; it continues discharging.

Battery required for three no-sun days at 2.5 W:

```text
Required delivered energy = 2.5 * 24 * 3 = 180 Wh
Required nominal battery = 180 / (0.90 * 0.88 * 0.98) = 231.9 Wh
```

Panel nameplate needed at three peak-sun-hours/day:

```text
Break-even = 60 / (3 * 0.6503445) = 30.8 W
With 50% daily recharge surplus = 90 / (3 * 0.6503445) = 46.1 W
```

These are system-sizing examples, not permission to connect a larger panel to this kit. The
label states 9–12 V input but no maximum charging current or power; controller limits and panel
open-circuit voltage must be established before changing the panel.

## Result

For the photographed 20 W/88.8 Wh kit, the expanded central model gives **27.6 hours without
sun** and **4.61 peak-sun-hours/day to sustain a 2.5 W relay**. At five sun-hours the recharge
margin is small. The LA66's average incremental load is modest in the illustrated traffic case;
the always-on gateway dominates. Actual no-Wi-Fi base power, USB current, controller matching
and conversion efficiency are the most useful measurements to replace assumptions.

## Validation needed

Measure energy at the gateway's 12 V input for 24 hours with the actual relay software, Wi-Fi
disabled and representative traffic, including TX bursts and startup. Record packet count,
airtime/SF, RF power, and USB current if available. Verify operation through loss of IP
connectivity: the DLOS8N manual documents an Internet Detect watchdog that can reboot the
gateway after 15 minutes offline. Configure that appropriately for an intentional LoRa-only
relay. Final solar sizing needs worst-season site yield and required cloudy-day reserve.
