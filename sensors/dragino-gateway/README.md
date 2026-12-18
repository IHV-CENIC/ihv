# Dragino gateway hardware

This guide owns the hardware reference for the vineyard Dragino gateway. See the
[repeater guide](REPEATER.md) for DLOS8N/LA66 requirements and current deployment constraints.
The [GPS guide](GPS.md) records working position reporting and corrects the earlier LA66
serial-port attribution. See [solar power calculations](SOLAR-POWER-CALCULATIONS.md) for the
photographed solar kit, relay estimates, and battery calculations.

Keep investigation notes and captured data in the
[gateway task records](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/tree/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway).
The
[September 18 collection record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/collection-2026-09-18.md)
describes the source material, missing attachments, and collection limits.

## Hardware and firmware checks

The photographed board is marked DLOS8N-v2.0.0. The PG1302 is the concentrator. The
[component review](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/research/component-follow-up.md)
records the serial-radio requirements and unresolved electrical checks. Verify wiring, voltage,
and firmware support before adding a relay radio.

The
[hardware research](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/research/dlos8n-dlos8nr-hardware-research-2026-09-18.md)
does not establish DLOS8N/NR firmware interchangeability. The FCC report concerns the original
DLOS8. It does not prove hardware equivalence.

Firmware source clones stay under the ignored `source/` directory with their own Git histories.
The
[repository manifest](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/research/repository-manifest.json)
records the reviewed revisions. On a case-insensitive volume, `.config.FULL` and `.config.full`
cannot coexist correctly. Use a case-sensitive filesystem before building. The collection
record retains the captured configuration files and the checkout limitation.

## Retained reference material

- [Datasheets and schematics](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/tree/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/documents)
- [Board and solar-kit photographs](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/tree/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/photos)
- [FCC report](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/fcc/dlos8-test-report.pdf)
- [Downloaded vendor pages](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/tree/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/reference-pages)
- [Download manifest](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/sensors/dragino-gateway/evidence/research/download-manifest.json)

These files retain their captured bytes. Vendor pages can depend on uncaptured assets. The
download manifest records original URLs and retrieval failures. Use the
[relocation manifest](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/documentation-evidence-cleanup-2026-10-10/evidence/relocations.json)
to map original checksum and provenance paths to the retained files.
