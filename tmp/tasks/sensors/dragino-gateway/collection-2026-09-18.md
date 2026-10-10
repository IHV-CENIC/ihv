# Dragino gateway investigation

This collection dates from 2026-09-18 and covers the DLOS8N solar-powered LoRa relay
investigation.

The [solar power calculations](../../../../sensors/dragino-gateway/SOLAR-POWER-CALCULATIONS.md)
cover the photographed 20 W / 88.8 Wh kit. They include LA66 relay estimates and battery/solar
calculations.

## Contents

- `research/`: hardware/firmware findings, follow-up component notes, source and download
  manifests.
- `evidence/photos/originals/`: copies of the 12 board HEIC originals and solar-kit HEIC. The
  collection leaves the originals in Photos intact.
- `evidence/photos/board-jpeg/`: twelve numbered JPEG previews and reference images.
  [photo-index.json](evidence/photos/photo-index.json) maps numbers to original filenames.
- [uart-header.png](evidence/photos/uart-header.png): supplied close-up showing GND, RXD, TXD,
  3V3.
- `evidence/documents/`: datasheets, schematics, pinout extracts, and comparison documents.
- `evidence/fcc/`: available FCC report. The report concerns the original DLOS8. It does not
  prove DLOS8N/NR hardware equivalence.
- `evidence/reference-pages/`: downloaded HTML snapshots. They can omit linked images/assets.
  The download manifest retains original URLs and retrieval failures.
- `../../../../sensors/dragino-gateway/source/openwrt_lede-18.06/`: full clone of the Dragino
  firmware repository.
- `../../../../sensors/dragino-gateway/source/dragino_fwd_src/`: full clone of the separate
  forwarder/relay implementation.
- `../../../../sensors/dragino-gateway/source/dragino-packages/`: full clone of the Dragino
  package repository. The default branch does not establish which feed branch the firmware
  selects.

The parent repository ignores the nested repositories. Each retains its own Git history and
GitHub origins. See [repository-manifest.json](evidence/research/repository-manifest.json) for
exact checked-out revisions. The collection fetched no dependencies/toolchains. It built or
flashed no firmware.

## macOS checkout limitation

The firmware repository tracks both `.config.FULL` and `.config.full`. This volume is
case-insensitive, so both cannot coexist correctly in the checkout. The collection preserves
both committed blobs under `evidence/research/firmware-config-collision/`. Use a case-sensitive
filesystem/Linux environment before building. Do not treat the current checkout as build-ready.

## Missing original attachments

The two saved FCC HTML files and their asset directories were absent from the supplied
Downloads paths. `LA66_USB-30.jpg` was also absent when this collection was created. See
[file-provenance.json](evidence/research/file-provenance.json). The collection retains source
links and prior observations. Fresh downloads do not represent recovered originals.

The collection copied the research note from `sensors/chirpstack/`. The original has both
staged and unstaged changes. The copy preserves its existing Git state.
