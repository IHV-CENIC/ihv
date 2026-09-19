# Component follow-up from the discussion

Date: 2026-09-18. These are research conclusions, not tests on the actual gateway.

## Relay radio

The installed PG1302 is the concentrator. The discussed Dragino relay implementation additionally controls an LA66-compatible serial radio. No LA66 was positively identified in the user's photos; obscured areas prevent proving absence. The mainboard is marked DLOS8N-v2.0.0.

The photographed four-pin header is GND/RXD/TXD/3V3. Its host UART assignment and power capacity remain unverified. The LA66 USB adapter's header is GND/TXD/RXD/BOOT: the fourth pin is not power. Dragino documents LA66 USB attachment for LBT, which does not establish working relay firmware.

RAK19713 is a plausible mini-PCIe USB radio candidate (SX1262/nRF52840), but uses RUI3 rather than LA66 commands. It requires software adaptation and electrical verification. Another PG1302 is not a drop-in substitute for the serial-radio role.

### RAK19713 versus EC25 slot

Power on pins 2/39/41/52 and USB D-/D+ on 36/38 match. Pin 24 is EC25-reserved but RAK 3V3. Auxiliary pins 13/22/24/31/33 need particular checking against the actual gateway wiring. RAK's table and schematic disagree about some nominal NC pins, so the actual populated resistors matter. Physical fit and matching USB pins alone do not prove compatibility.

Alternatives considered: LiYA LRM001-915 (RN2903), Embedded Pi/MyPi RN2903 card (FT230X USB serial), DELTA PZLX1002 (SX1276, proprietary AT interface with raw-radio capability unverified). RAK19713 remained the preferred mini-PCIe development candidate. LA66 USB remains closest to the command interface in Dragino's relay code. No alternative was established as a drop-in conversion. ALFA ALMC2483U uses RN2483 and is a 433/868 MHz option, not the 915 MHz choice discussed here.

## Cellular

Dragino's DLOS8N installation guide specifies Quectel EC25 mini-PCIe with SIM and MAIN/DIV LTE antennas. Its current US ordering option is EC25-AFX. Selecting a regional module does not by itself establish carrier activation or coverage at the site.

Rokland's EC25 listing offers EC25AFA-512-STD (listed as EC25-A) and EC25VFA-512-STD (EC25-V); these are not the named EC25-AFX option. Antennas are excluded. Quectel lists EC25-A LTE bands 2/4/12 and EC25-V bands 4/13.

The Rokland URL containing `ahpi7292s` currently displays RAK8213 EG95-NA, not an AHPI7292S HaLow HAT. It includes two LTE patch antennas. Its Cat-M1/NB-IoT/375 kbps description conflicts with Quectel EG95 documentation (LTE Cat 4, 150/50 Mbps), apparently retained from the older BG96 product. DLOS8N compatibility remains unverified: board power/reset/SIM wiring and firmware recognition require checking. RAK's WisGate Connect compatibility is not Dragino compatibility.

A cellular card uses the same empty slot proposed for RAK19713. Cellular plus LA66 USB is physically plausible; relay and cellular operation together have not been tested.

## Solar power

See [power-budget.md](power-budget.md) for the full calculation using the photographed 20 W panel and 88.8 Wh battery. The solar-kit image and original are included for further sizing. A final relay power budget still requires measured consumption for the chosen radio/cellular configuration and solar conditions. Do not use adapter input ratings as measured operating load.
