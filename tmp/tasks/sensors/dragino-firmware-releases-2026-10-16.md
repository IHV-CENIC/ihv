# Dragino public firmware release audit — 2026-10-16

The recorded fleet has **three version-upgrade candidates**: SDI-12-LS-US915 units 1–3,
recorded at 1.2.0. Dragino's latest public SDI-12 release is 1.3.2. The other three SDI-12
devices and all four SE01-LS devices already match their public 1.3.2 releases. The four
locally named SE0X-LS devices report 1.0.0, matching the only public SE0X-LB release, v1.0; the
vendor datasheet confirms LS is the solar-powered LA66 variant, while the LB-named binary's
power-variant compatibility remains to confirm before any future flash.

## Scope and evidence

Checked the official manuals and followed their firmware links into Dragino's public Dropbox
folders. Rendered directory listings were inspected on 2026-10-16 using the browser because the
web text fetcher timed out and static Dropbox HTML omitted file listings. The complete SE01
firmware ZIP and SE0X product ZIP also downloaded and passed ZIP CRC checks. SDI-12 ZIP
download was incomplete and is not used as release evidence; its rendered listing and
separately downloaded changelog are the evidence. No live sensor query, configuration change,
downlink, firmware installation, or flash was performed.

Recorded versions come from [`sensors/CHIRPSTACK.md`](../../../sensors/CHIRPSTACK.md), lines
404–406, and remain recorded observations rather than fresh device reads. The parent audit
retains the inventory and status evidence separately. Vendor source text is preserved in
[`sdi12-vendor-changelog.txt`](dragino-firmware-audit-2026-10-16/evidence/sdi12-vendor-changelog.txt)
and
[`se01-vendor-changelog.txt`](dragino-firmware-audit-2026-10-16/evidence/se01-vendor-changelog.txt).
The complete, CRC-checked ZIP directories are recorded in
[`se01-vendor-firmware-zip-listing.json`](dragino-firmware-audit-2026-10-16/evidence/se01-vendor-firmware-zip-listing.json)
and
[`se0x-vendor-zip-listing.json`](dragino-firmware-audit-2026-10-16/evidence/se0x-vendor-zip-listing.json).
The extracted SE0X datasheet text is in
[`se0x-vendor-datasheet.txt`](dragino-firmware-audit-2026-10-16/evidence/se0x-vendor-datasheet.txt).

| Deployed group                                         | Count | Recorded firmware | Latest public release | Public US915 artifact date | Assessment                                                                           |
| ------------------------------------------------------ | ----: | ----------------- | --------------------- | -------------------------- | ------------------------------------------------------------------------------------ |
| SDI-12-LS-US915-1 through -3                           |     3 | 1.2.0             | 1.3.2                 | 2025-06-12                 | Upgrade candidates; below datalog introduction and subsequent PNACKMD fix            |
| SDI-12-LS-US915-4 through -6, including Apogee profile |     3 | 1.3.2             | 1.3.2                 | 2025-06-12                 | Matches latest public version                                                        |
| SE01-LS-1 through -4                                   |     4 | 1.3.2             | 1.3.2                 | 2025-07-08                 | Matches latest public version                                                        |
| SE0X-LS-1 through -4                                   |     4 | 1.0.0             | SE0X-LB v1.0          | 2024-12-04                 | No newer public version; confirm LB-named image compatibility before future flashing |

Dates above are the vendor Dropbox file modification dates, not independently established
firmware release dates. “Latest public” means the highest version present in the manual-linked
folder at this audit, not a claim about unpublished support builds.

## SDI-12-LB/LS

The official combined
[SDI-12-LB/LS manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/sdi-12-lb/)
links the
[firmware root](https://www.dropbox.com/sh/qrbgbikb109lkiv/AACBR-v_ZhZAMengcY7Nsa1ja?dl=0).
That root contains releases 1.1, 1.2, 1.3, 1.3.1, and **1.3.2**. The
[1.3.2 directory](https://www.dropbox.com/scl/fo/27mhtx0klc118v9q0k43t/AGIx_soBZlfZOhcM3mHfvaw/SDI12-LB_v1.3.2?rlkey=7rcus10u87db8d694klek5lka&dl=0)
contains
[US915.bin](https://www.dropbox.com/scl/fo/27mhtx0klc118v9q0k43t/ANtMIK3qqPYFS2ouXoT1tPE/SDI12-LB_v1.3.2/US915.bin?rlkey=7rcus10u87db8d694klek5lka&dl=0),
shown as 104.15 KB and modified June 12, 2025. Although the folder name says LB, the combined
manual explicitly directs LB/LS users to it.

The
[vendor changelog](https://www.dropbox.com/scl/fo/27mhtx0klc118v9q0k43t/ANqctGtCyIphblK91Sc81bA/SDI12-LB_Changelog.txt?rlkey=7rcus10u87db8d694klek5lka&dl=0)
establishes these upgrade benefits:

- 1.3 introduces datalog, with PNACKMD restricted to DATAUP=0, plus ASCII conversion, timing,
  pulse/analog functions, expanded data cuts, and pulse-count reset.
- 1.3.1 repairs ineffective PNACKMD, DATACONV conversion, and an EXT/DATAUP payload problem;
  software reset preserves the pulse count.
- 1.3.2 adds NEWLINE and repairs DATACUT input containing `+`.

The manual independently identifies datalog as available since 1.3.0. Thus 1.3.2 is the useful
target for the three 1.2.0 devices, rather than stopping at the earliest datalog release. The
deployed SDI converter firmware is separate from firmware in attached third-party SDI probes,
such as the Apogee UV instrument.

## SE01-LB/LS

The
[combined SE01-LB/LS manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se01-lb/)
links the
[firmware root](https://www.dropbox.com/sh/sl7fhggzqy0tcbx/AAAIESNEZiKyiHQQz8XIf4e_a?dl=0). The
highest published folder is explicitly
[SE01-LS_v1.3.2](https://www.dropbox.com/scl/fo/jeqm3rt7te7ihpmmhuyap/AHURDk3pnWkinNkkpyrMP44/SE01-LS_v1.3.2?rlkey=c9aji0yapfknmln6vy4j8yxc7&dl=0).
Its complete ZIP directory includes `SE01-LS_v1.3.2/us915.bin`, with file date July 8, 2025.

The
[vendor changelog](https://www.dropbox.com/scl/fo/jeqm3rt7te7ihpmmhuyap/ABYQk8MwSKPWUFOL4_8dKJc/changelog.txt?rlkey=c9aji0yapfknmln6vy4j8yxc7&dl=0)
says 1.3.2 repairs battery-voltage reporting; 1.3.1 adds counting, and 1.3 introduces
UART/RS485 sensor compatibility. All four recorded SE01-LS nodes already run 1.3.2, so no
version upgrade is indicated.

## SE0X family identity and release

The
[SE0X-LB manual](https://wiki.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/se0x-lb/)
describes a transmitter supporting up to four probes and identifies its status model byte as
`0xF9`. This is its own family, distinct from SE01 and SE02. The repo's retained `SE0X-LS`
profile sources Dragino's SE0X-LB decoder and has the four-probe payload contract; it must not
receive SE01/SE02 firmware merely because the names look similar.

The manual's linked product directory leads to the
[SE0X-LB firmware root](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/AJgzNhFjiR23LRZOSa--OO0/LoRaWAN%20End%20Node/SE0X-LB/Firmware?rlkey=ojjcsw927eaow01dgooldq3nu&dl=0).
It contains only
[SE0X-LB v1.0](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/AKu7sBXwdWSQLQMcHCu2X8s/LoRaWAN%20End%20Node/SE0X-LB/Firmware/SE0X-LB%20v1.0?rlkey=ojjcsw927eaow01dgooldq3nu&dl=0).
Its
[us915.bin](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/ACtgJ68mkSUJYqkxHpoSBP0/LoRaWAN%20End%20Node/SE0X-LB/Firmware/SE0X-LB%20v1.0/us915.bin?rlkey=ojjcsw927eaow01dgooldq3nu&dl=0)
is shown as 78.52 KB, modified December 4, 2024. No separate changelog or newer version was
present in those directories.

The official
[SE0X series datasheet](https://www.dropbox.com/scl/fo/ztlw35a9xbkomu71u31im/AIgSihozVC5BgPr2FUu4Yys/LoRaWAN%20End%20Node/SE0X-LB/Datasheet_SE0X%20Series_Soil%20Moisture%20%26%20EC%20Transmitter.pdf?rlkey=ojjcsw927eaow01dgooldq3nu&dl=0),
pages 2 and 4, explicitly identifies LB, LB2, and LS as LoRaWAN variants using the LA66 module.
LS denotes a solar panel plus 3000 mAh rechargeable Li-ion battery. Thus SE0X-LS is a
documented vendor model within this four-probe family. The shared product ZIP also includes
`Photos/SE0X-LS.jpg`, yet contains only `Firmware/SE0X-LB v1.0` firmware. This supports “no
newer public SE0X release found,” but does not explicitly establish LB-named binary
compatibility for every power variant. No update is proposed for these four devices on present
evidence.

## Flash preparation remains separate

The current artifact names are plain `.bin`; this audit does not establish their bootloader
layout or OTA-tool compatibility. Before flashing a candidate, preserve its current
configuration and credentials, confirm exact hardware revision, power variant, US915 region and
OTA image layout, then use the appropriate vendor procedure. This release comparison alone does
not qualify a firmware image or a post-upgrade decoder path.
