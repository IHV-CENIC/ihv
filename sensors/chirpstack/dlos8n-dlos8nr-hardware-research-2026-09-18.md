# DLOS8N and DLOS8NR firmware and hardware research

Research date: 2026-09-18. Sources: Dragino documentation, download server, and source
repositories.

## Documentation finding

The DLOS8NR manual does not establish either a hardware difference or firmware
interchangeability. Its substantive content is a copy of the DLOS8N manual with the model name
changed. This limits what the published specifications can prove.

I fetched both official HTML articles, extracted their text and image paths, and compared the
articles after replacing `DLOS8NR` with `DLOS8N`. The only remaining text differences were the
category breadcrumb, the manual subtitle (`IoT` versus `Relay`), and extra labels repeating
firmware/changelog links in section 5.6.6. All 89 image paths matched exactly. This is a direct
comparison result, not an assumption based on similar specifications.

Sources:

- [DLOS8N manual](https://docs.dragino.com/docs/LoRaWAN-Gateway/outdoor-gateways/dlos8n/)
- [DLOS8NR manual](https://docs.dragino.com/docs/LoRaWAN-Gateway/LoRaWAN-Relay-Gateway/dlos8nr/)
- [DLOS8NR manual mirror used for the comparison](https://wiki.dragino.com/docs/LoRaWAN-Gateway/LoRaWAN-Relay-Gateway/dlos8nr/)

Both specify an AR9331 processor, 64 MB RAM, 16 MB flash, and an SX1302 with two SX1250 radio
front ends. Neither identifies an added serial radio or a relay configuration procedure. Their
hardware diagrams reference the same asset:
[hardware diagram](https://docs.dragino.com/assets/images/image-20220907154423-1-68c6a879852549d14a4078bd02d22043.png).
The manuals do document regional RF filters; that is a real hardware variant, but it does not
explain the N versus NR distinction.

## Firmware links

The manuals' section 5.6.6 links both lead to
[LG02-OLG02 firmware](https://www.dragino.com/downloads/index.php?dir=LoRa_Gateway/LG02-OLG02/Firmware/).
Their section 9 links both lead to
[DLOS8 firmware releases](https://www.dragino.com/downloads/index.php?dir=LoRa_Gateway/DLOS8/Firmware/Release/).
The NR link labelled with its model name leads to the ordinary
[DLOS8 changelog](https://www.dragino.com/downloads/downloads/LoRa_Gateway/DLOS8/Firmware/ChangeLog).

That release listing currently contains the generic build
`lgw--build-v5.4.1785230224-20260728-1721`, an LBT build, and older releases. The linked
changelog has no NR-specific relay release entry. These links do not identify an NR-specific
image that converts an N into a relay.

## Limits of the documentation evidence

The
[official relay category](https://docs.dragino.com/docs/LoRaWAN-Gateway/LoRaWAN-Relay-Gateway/)
labels DLOS8NR a relay gateway, but gives no additional hardware or interoperability details.
The public page can establish the product designation; the copied manual cannot independently
establish its actual board population or required relay radio. A firmware-only conversion is
therefore not verified by these documents.

## Source-code evidence

The current standalone
[Dragino forwarder README](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/README.md#L220-L227)
describes relaying through an attached LA66. Its
[opening compatibility list](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/README.md#L1-L5)
includes DLOS8N. This supports a software development path on that gateway, with the radio
hardware required by the implementation.

The implementation has concrete serial-radio dependencies:

- [Relay uplink code](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/src/fwd/src/relay_serv.c#L120-L166)
  wraps the received packet and transmits it through UART using `AT+SEND`.
- [Radio initialization](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/src/fwd/src/fwd.c#L537-L635)
  opens the AT-command serial radio and disables relay flags if that fails.
- [Border return path](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/src/fwd/src/semtech_serv.c#L1455-L1504)
  also uses UART when a relay is configured.
- [Relay downlink handling](https://github.com/dragino/dragino_fwd_src/blob/f3145cb8a29d400a40801c84de01c6eaa809c3e1/src/fwd/src/pkt_serv.c#L457-L490)
  receives relayed downlinks on IF8 and schedules transmission in RX2.

This code demonstrates an extra serial LoRa radio requirement at the relay and border gateways
for this implementation. It does not prove that the DLOS8NR ships with an LA66 or establish its
production bill of materials.

The
[configured package branch](https://github.com/dragino/dragino-packages/tree/18952b82f5155ecba00c2d65b7047174fecb87f7/dragino-gw-fwd)
does not contain the standalone forwarder's `as_relay` implementation. The newer standalone
source must not be assumed to be included in the ordinary published firmware merely because
both are Dragino projects.

## Result

No firmware-only conversion was verified. No distinct NR conversion image was identified
through the manual's release links. The vendor's available relay code requires an added or
already-populated serial radio; flashing the generic firmware does not supply that hardware.
The production N/NR board difference remains unverified because the NR documentation is a
copied template. No gateway was accessed or flashed during this research.

## FCC filing follow-up

The public [Dragino grantee index](https://fccid.io/ZHZ), which includes entries through June
2026, lists `ZHZDLOS8` (2020-12-01), but no separate DLOS8N or DLOS8NR entry was located. Exact
model-name searches also did not locate those filings. This is a search result, not proof that
no applicable certification exists: the FCC ID printed on the actual device is needed to
resolve the correct filing.

The [DLOS8 filing](https://fccid.io/ZHZDLOS8) lists schematics and a block diagram as
unavailable, and its application records a long-term confidentiality request. The schematic
exhibit is approximately 243 KB, but its contents were not accessible.
[Internal-photo exhibit 5020552](https://fccid.io/ZHZDLOS8/Internal-Photos/Internal-photos-5020552)
is indexed as a public six-page PDF for the original DLOS8. Attempts to retrieve the actual PDF
failed; the FCC attachment endpoint returned HTTP 403. Its photos were therefore not visually
inspected and cannot support a board comparison.

The FCC's own search endpoint also returned HTTP 403. The findings above use mirrored filing
indexes and metadata. Neither the original DLOS8 filing nor the separate LPS8N/PG1302 entries
should be treated as an established filing for the user's DLOS8N or a DLOS8NR without matching
label or model-coverage evidence. No N-versus-NR schematic comparison was possible from the
accessible exhibits.
