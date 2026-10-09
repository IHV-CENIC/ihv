# Direct-ODM approval and catalog reconciliation

The October 7 read-only reconciliation explains all 14 catalog differences in the retained
October 2 snapshot. Recovery activation remains blocked. The approval, source files, catalog,
and restore verifier are unchanged.

## Snapshot and live source

The selected archive has SHA-256
`e7538909d9231d0c763934e76997d2fed130b4cb53547e8a1f6cb7cd22f004b0`. Independent S3 download,
archive verification, and restore passed for 142 files containing 35,898,244 bytes. A separate
read of the West source found the same 142 paths and SHA-256 hashes.

The approval contains 44 completed candidates and one failed candidate. Its generation time is
July 17, 2026. Later catalog repairs did not update that historical batch. Read-only queries
captured the current catalog from `map-postgis-west-recovery-20261002-1`. Each query had a
ten-second statement timeout. The captured writer was outside recovery at 16:17 Pacific on
October 7.

The unchanged `verify_catalog` function reproduces the original rejection. Eight completed
candidates lack a source match, five have two derived source matches, and H4 remains failed
beside a published catalog record. Thirty-one completed candidates pass the original check.

## Candidate dispositions

The tables use the product IDs from each retained candidate's plan and registration report.
These dispositions describe history. They do not replace an approval or authorize processing.

### Six retired aliases

Each old product has an explicit retirement audit row and a replacement product. The
replacement audit retains the old record in its previous state. The replacement remains
published. Current source links identify the retained physical captures instead of the retired
folder aliases.

| Retained product ID                | Current product ID                              | Reconciliation / retirement audit IDs |
| ---------------------------------- | ----------------------------------------------- | ------------------------------------- |
| `derived-odm-cd-20251213-images`   | `derived-odm-cd-20251213-rgb-pair-alternate`    | 4887 / 4889                           |
| `derived-odm-cd-202512161124-005`  | `derived-odm-ce-202512161124-005-alternate`     | 4143 / 4146                           |
| `derived-odm-e-202512131430-001-e` | `derived-odm-e-202512131430-001-alternate`      | 4135 / 4138                           |
| `derived-odm-e-202512131502-002-e` | `derived-odm-e-202512131502-002-alternate`      | 4139 / 4142                           |
| `derived-odm-h5-202601081557-002`  | `derived-odm-h4-202601081557-002-alternate`     | 4147 / 4150                           |
| `derived-odm-h5-20260108-images`   | `derived-odm-h5-202601081523-001-rgb-alternate` | 4896 / 4898                           |

The Cd RGB mosaic now lists both December 13 Cd captures. The H5 RGB mosaic lists the January 8
H5 `1523_001` capture. See the
[RGB source reconciliation](../../map/CD_H5_IMAGES_RECONCILIATION.md) and
[duplicate-source reconciliation](../../map/JAN7_DEC13_SOURCE_AUDIT.md#september-24-reconciliation).

### Two deliberately retired G views

| Retained product ID              | Retirement audit ID | Current disposition                                            |
| -------------------------------- | ------------------- | -------------------------------------------------------------- |
| `derived-odm-g-202603031411-002` | 5187                | Retired partial G view. Retain its COG for the position audit. |
| `derived-odm-g-202603031447-003` | 5190                | Retired partial G view. Retain its COG for the position audit. |

Both audit rows retain the previous records. These views fail the 99% native boundary gate.
Their physical source records remain. The three-source
`derived-odm-20260303-mission-2026-03-03-g-n-contribution-repair` supplies the current visual G
view. It is not a replacement execution result for either old candidate. Do not republish the
retired views during recovery. See the
[G retirement record](../../map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md#visual-scope-and-partial-g-catalog-retirement).

### Five sources with separate alternate products

| Retained product ID               | Additional current product ID                   |
| --------------------------------- | ----------------------------------------------- |
| `derived-odm-ce-202512161124-005` | `derived-odm-ce-202512161124-005-alternate`     |
| `derived-odm-e-202512131430-001`  | `derived-odm-e-202512131430-001-alternate`      |
| `derived-odm-e-202512131502-002`  | `derived-odm-e-202512131502-002-alternate`      |
| `derived-odm-h4-202601081557-002` | `derived-odm-h4-202601081557-002-alternate`     |
| `derived-odm-h5-202601081523-001` | `derived-odm-h5-202601081523-001-rgb-alternate` |

Each retained product ID still names one published record. The additional records are distinct
reconstructions preserved by the alias repairs above. Two products sharing a canonical source
do not establish duplicate catalog rows. Do not delete an alternate to satisfy the historical
one-record-per-source check.

### Failed December 16 H4 candidate

`drone-multispectral-20251216-h4-dji-202512161333-007` remains failed with
`fullres_cog_job_failed`. Its retained plan points to the old `IHV/PUBLISHED/COG/` location.
Audit row 1812 records the separate registration of `derived-odm-h4-202512161333-007` on
September 19. Row 2866 records its move to the current public prefix. A published record does
not prove that the failed batch completed or that its COG passes the validity gate.

The current public object still has 96,054,657,612 bytes. Fresh metadata reads confirm four
float32 bands on a 307,060 by 599,500 grid. No band has a nodata value or validity mask. Every
band reports `all_valid` mask flags. Its validity and completion repair remain in the
[H4 recovery task](../../../../map/TODO.md) and
[H4 recovery record](../../map/DEC16_H4_COG_RECONCILIATION.md). Preserve the failed approval
and public object until a verified replacement passes the required checks.

## Recovery gate and validation

The 45 entries comprise 36 unchanged completed product IDs, six renamed products, two retired
views, and one failed candidate. The catalog histories explain the differences. They do not
make this snapshot eligible for activation. Keep the strict restore check. A later recovery
manifest must account for canonical source identities, distinct products, and retired views. It
must also preserve the unresolved H4 validity hold before any activation.

Anonymous HEAD and bounded range reads passed for all 13 current products involved in these
dispositions. Every range returned a TIFF header. These checks prove current object access, not
complete content equality, native coverage, pixel quality, or absolute position.

The initial binary source capture failed with `connection reset by peer`. A subsequent small
hash inventory passed and matched every retained file. That recovery does not identify the
transport failure's cause. No source or catalog write occurred.

Evidence is in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-07-odm-catalog-reconciliation-20261007T231442Z/`.
It contains the selected archive, restored history, catalog records, audit rows, all-candidate
dispositions, public read checks, and source hashes.
