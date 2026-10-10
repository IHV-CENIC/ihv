# Directional Wi-Fi antenna candidates

Checked 2026-09-24. Goal: connect the DLOS8N to an office 2.4 GHz Wi-Fi access point using the
existing Wi-Fi radio. User identified the office at the SenseCAP CO2 sensors and the remote
site near the Ce/Cc intersection. See map screening below. No antenna/cable combination has
been tested on this gateway.

## Candidates

- L-com HG2415Y-NF: 2.4–2.5 GHz, 14.5 dBi, approximately 30-degree beam, weatherproof radome,
  N-female, mast mounting. Preferred higher-gain candidate. DigiKey displayed $171.77 and 45 in
  stock when checked. Availability/pricing may change.
  [Product](https://www.digikey.com/en/products/detail/l-com/HG2415Y-NF/21289717),
  [manufacturer data](https://www.l-com.com/Images/Downloadables/2D/HG2415Y-NF_2D.pdf).
- L-com HG2412Y-NF: 2.4 GHz, 12 dBi, 45-degree beam, enclosed outdoor Yagi, N-female. More
  forgiving aiming.
  [Manufacturer datasheet](https://www.mouser.com/datasheet/3/6133/1/ds_HG2412Y_NF.pdf),
  [seller](https://theantennafarm.com/products/10726-l-com-hg2412y-nf). Current price/stock not
  verified.
- Tesswave TYC-2400-16E: manufacturer lists 16 dBi, outdoor pole mount, N-female on 30 cm RG58.
  Secondary quote candidate.
  [Product](https://www.tesswave.com/product/2-4-ghz-16dbi-yagi-wifi-antenna/).

The
[Rokland collection of 2.4 GHz Yagi antennas](https://store.rokland.com/collections/yagi-antennas-2-4-ghz)
currently shows zero products.

## Connection remains conditional

The existing photographs do not conclusively establish the Wi-Fi board connector series or
trace its complete antenna lead. Do not assign IPEX1/IPEX2 by label alone. The PG1302 antenna
connector belongs to LoRa. The external LoRa antenna connection on the gateway is not the Wi-Fi
connection.

Confirm that the Wi-Fi connector is U.FL / I-PEX MHF I before using this candidate
installation. Connect the board to a short U.FL-to-N-female bulkhead pigtail. Then use a short
N-male-to-N-male low-loss outdoor jumper to the N-female Yagi. Add strain relief and weather
sealing at the enclosure and external connectors. Keep the thin internal pigtail short and
mount the antenna near the gateway. Do not substitute MHF4 or order an RP-SMA adapter without
confirming the mating connector.

[Conditional pigtail product](https://www.data-alliance.net/n-female-to-u-fl-cable-3-inch-4-in-6-in-8-in-10-in-12-in-14-in-20-inch/)
supplies a bulkhead nut/washer/O-ring. Confirm connector identity before purchase.

[Dragino manual](https://docs.dragino.com/docs/LoRaWAN-Gateway/outdoor-gateways/dlos8n/)
documents Wi-Fi client operation and an existing directional Wi-Fi antenna. A directional
replacement is passive and does not itself require additional electrical power. If the
resulting Wi-Fi connection reliably reaches the network server, the gateway can forward via
Wi-Fi and does not need the extra LA66 for that backhaul route. This changes the prior no-Wi-Fi
design assumption. Coverage is not yet established.

## Site-specific map screening, 2026-09-24

Sources: `GIS/ihv-map.pdf`, `sensors/device_block_map.json`, and saved
`tmp/gateway-siting/blocks-utm.geojson`, `terrain-info.json`, `terrain.bin`, `dem-source.json`.
The aerial map and saved terrain are historical. This is not a current site survey.

The office reference [508836.4213, 4256389.9054] in EPSG:32610 matches the midpoint of the two
mapped SenseCAP S2103 office sensors. Use the Ce/Cd/Cc triple corner [509374.4268,
4256792.0904] as an explicit interpretation of the Ce/Cc intersection, not a confirmed
installation coordinate.

Distance is 671.7 m (2,204 ft), approximately 53.2 degrees grid bearing from office to gateway,
or 233.2 degrees from gateway toward office. Grid/true-north difference is small here relative
to antenna aiming precision. If the user instead means the northern end of the Ce/Cc shared
edge, distance is 849.1 m (2,786 ft), return bearing approximately 228 degrees. Exact roof
position is unmeasured.

The aerial map shows the connecting path traversing the wooded Green Valley Creek corridor.
Tree heights and roof/mast heights cannot be obtained from this map. Bilinear sampling of the
saved 3DEP terrain raster at 99 interior points gives office/triple-corner ground elevations
about 60.4/60.0 m. Assume antennas 3 m above local terrain at both ends. After subtracting 60%
of the 2.4 GHz first Fresnel radius, the minimum sampled clearance is about +1.5 m. This
indicates no modeled terrain blockage in that scenario. It does NOT account for buildings,
canopy or survey errors. The northern-end alternative has about -1.3 m minimum clearance at the
same heights and must not be conflated with the triple-corner result.

At 671.7 m and 2.4 GHz, midpoint first Fresnel radius sqrt(0.125*671.7/4) = 4.58 m. Sixty
percent is 2.75 m: seek roughly this clearance around the direct ray at midpath, including tree
canopy. At the northern alternative these figures are 5.15 m / 3.09 m.
[Cisco planning guidance](https://www.cisco.com/c/en/us/td/docs/wireless/controller/technotes/8-7/b_mesh_87/b_mesh_87_chapter_0101.html).

Recommendation: the 14.5 dBi HG2415Y-NF remains a reasonable passive antenna candidate for a
trial at this distance, contingent on the Wi-Fi connector and a clear elevated path. Do not
treat extra antenna gain as a guaranteed remedy for the wooded corridor. First determine roof
and remote mounting heights and sightline above the trees. AP model, 2.4 GHz availability,
antenna pattern, and measured signal/noise remain unknown. No complete link budget or
reliable-throughput prediction is established.

## Confirmed northern junction and 30 ft office antenna

User clarified the northern Ce/Cc boundary junction and an office antenna approximately 30 ft
(9.144 m) above local ground. Use northern endpoint EPSG:32610 [509467.5355, 4256957.9192]. The
office reference remains the mapped CO2-sensor midpoint, not a surveyed mast coordinate.
Distance: approximately 849 m. Previous triple-corner assessment does not apply.

Recomputed using 999 interior bilinear samples of the saved terrain, 2.4 GHz, and 60% first
Fresnel clearance. No tree/building heights are included. Earth curvature is negligible
relative to terrain/placement uncertainty on this sub-kilometer path. These heights are
sensitivity cases, not installation requirements.

| Remote antenna height above ground | Minimum terrain-only 60% Fresnel clearance | Distance of limiting sample from remote |
| ---------------------------------- | -----------------------------------------: | --------------------------------------: |
| 6 ft                               |                                    -1.66 m |                                  93.4 m |
| 8 ft                               |                                    -1.12 m |                                  97.6 m |
| 10 ft                              |                                    -0.58 m |                                  97.6 m |
| 12 ft                              |                                    -0.04 m |                                  97.6 m |
| 15 ft                              |                                    +0.77 m |                                  97.6 m |
| 20 ft                              |                                    +2.12 m |                                  97.6 m |

Terrain-only threshold is approximately 3.70 m (12.1 ft) at the remote end under this model,
without installation margin. Trees may require substantially more height. The DEM cannot set
that height. A 15–20 ft remote mounting height gives terrain margin in the model but is not
demonstrated canopy clearance. The office at 30 ft helps, but the limiting terrain is near the
remote end, so increasing office height alone has limited effect there.

## Flexible siting and backhaul comparison

User clarified that the northern Ce/Cc junction is only a reference point. Optimize additional
reception of degraded sensors together with reliable office backhaul. Do not lock installation
to the junction.

Existing 2026-09-09 perimeter study (`tmp/gateway-siting/perimeter-recommendation.md`) screened
1,098 outside-block sites and identified candidate A (38.46096, -122.89172) and B (38.46082,
-122.89241). A at 6 m mast height had no modeled ground above the direct ray toward Ca upslope,
P downslope, B North downslope, and F downslope. This is historical terrain screening, not
Fresnel/canopy clearance or measured reception. Cc remains a weaker path from A. Retain office
reception. The outside-block installation constraint in that study should remain in the
candidate selection.

Recomputed office backhaul using 30 ft/9.144 m office antenna and 6 m remote height, bilinear
terrain samples at 999 interior positions, 2.4 GHz, 60% first Fresnel allowance:

| Site | Distance to office | Minimum terrain-only clearance beyond Fresnel allowance |
| ---- | -----------------: | ------------------------------------------------------: |
| A    |              840 m |                                                  +3.5 m |
| B    |              786 m |                                                  +5.0 m |

These use rounded candidate coordinates from the prior report. Trees/buildings and exact mast
positions remain unmodeled. The better office terrain path from B does not establish superior
sensor coverage. The September 6–9 gap report is historical and must not be labeled current
telemetry.

Wi-Fi offers ordinary gateway IP forwarding, remote administration and no additional relay RF
airtime. LoRa backhaul may tolerate a harder radio path but requires proving the available
Dragino serial-radio protocol, office-side compatibility, downlinks, airtime capacity and
self-interference behavior. It is not established as a transparent repeater for an arbitrary
existing office gateway. Preserve reception at the office and evaluate additional unique sensor
uplinks, not just remote RSSI. Field-test A/B for sensor capture and Wi-Fi stability before
selecting a permanent site or buying a higher-gain antenna solely for the reference point.

## A/B remote backhaul height thresholds

Office antenna assumed 30 ft (9.144 m) above mapped office ground for BOTH radios. The user
confirmed office Wi-Fi height, but office LoRa antenna height must be confirmed separately.
Same saved bare-earth DEM, bilinear interpolation and 999 interior samples. Minimum remote
height solves h >= max((ground + 0.6*sqrt(wavelength*d*t*(1-t)) -
office_antenna_elevation*(1-t))/t - remote_ground_elevation). Negative thresholds would be
clipped at zero. No canopy/buildings or installation margin. Rounded site coordinates and
uncertain DEM accuracy limit precision.

| Site | Backhaul | Terrain-only minimum height | Minimum 60% Fresnel clearance at 3 m remote height |
| ---- | -------- | --------------------------: | -------------------------------------------------: |
| A    | Wi-Fi    |             2.15 m / 7.1 ft |                                            +0.77 m |
| A    | LoRa     |            3.41 m / 11.2 ft |                                            -0.37 m |
| B    | Wi-Fi    |             0.82 m / 2.7 ft |                                            +2.12 m |
| B    | LoRa     |             1.47 m / 4.8 ft |                                            +1.49 m |

These are geometric thresholds under the same clearance criterion, not proven radio
requirements. At 915 MHz the Fresnel zone is larger than at 2.4 GHz, increasing geometric
height even though LoRa can often tolerate more path loss. An obstructed LoRa path may work.
the model cannot predict its reliability. These results cover office backhaul only, not paths
to sensors. Candidate A previously used approximately 6 m height for priority-sensor terrain
screening. No equivalent all-sensor minimum is established for B.
