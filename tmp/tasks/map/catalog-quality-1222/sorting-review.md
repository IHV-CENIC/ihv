# Sorting review, December 22

This review covers the 69 unsorted sets that need a decision and the sorted sets that may need
a split or a combination. The inputs are the unsorted review table of December 21 20:07 PT, the
sorted report of December 22 03:19 PT, and the live catalog of December 22. Each row gives our
proposal. A row marked "look" needs a map view before we decide.

No set moves until we approve its row. A move of a set that feeds a published map also waits
for the path-update step, because the survey code tracks each source by its folder path.

## 1. Big route flights in the unsorted folder

25 sets. 24 of them feed 39 published maps.

| Set                    | Date       |                   Height | Route images                  | Proposed folders | Maps fed |
| ---------------------- | ---------- | -----------------------: | ----------------------------- | ---------------- | -------: |
| `DJI_202603261147_001` | 2026-03-26 |                    140 m | Big 2 196, Big 3 125          | `Big-2`, `Big-3` |        0 |
| `DJI_202603261335_001` | 2026-03-26 |                    122 m | Big 2 9, Big 3 207, Big 4 125 | `Big-3`, `Big-4` |        1 |
| `DJI_202606011407_003` | 2026-06-01 |                    104 m | Big 2 118, Big 3 377          | `Big-2`, `Big-3` |        3 |
| `DJI_202606081156_002` | 2026-06-08 |                    163 m | Big 2 47, Big 4 309           | `Big-2`, `Big-4` |        3 |
| `DJI_202606171318_003` | 2026-06-17 |                    103 m | Big 2 128, Big 3 298          | `Big-2`, `Big-3` |        5 |
| `DJI_202606171356_004` | 2026-06-17 |                    151 m | Big 2 2, Big 3 132, Big 4 308 | `Big-3`, `Big-4` |        3 |
| `DJI_202606221224_001` | 2026-06-22 |                    112 m | Big 1 318, Big 2 1, Big 3 169 | `Big-1`, `Big-3` |        2 |
| `DJI_202606221256_002` | 2026-06-22 |                    149 m | Big 3 163, Big 4 272          | `Big-3`, `Big-4` |        2 |
| `DJI_202606291149_001` | 2026-06-29 |                    107 m | Big 1 306, Big 2 185          | `Big-1`, `Big-2` |        2 |
| `DJI_202606291224_002` | 2026-06-29 |                    111 m | Big 2 361, Big 3 104          | `Big-2`, `Big-3` |        2 |
| `DJI_202606291255_003` | 2026-06-29 |                    142 m | Big 3 217, Big 4 266          | `Big-3`, `Big-4` |        2 |
| `DJI_202607081157_001` | 2026-07-08 |                    111 m | Big 1 336, Big 2 157          | `Big-1`, `Big-2` |        2 |
| `DJI_202607081234_002` | 2026-07-08 |                    109 m | Big 2 381, Big 3 85           | `Big-2`, `Big-3` |        2 |
| `DJI_202607081306_003` | 2026-07-08 |                    141 m | Big 3 225, Big 4 258          | `Big-3`, `Big-4` |        2 |
| `DJI_202607131007_001` | 2026-07-13 |                    110 m | Big 1 361, Big 2 129          | `Big-1`, `Big-2` |        2 |
| `DJI_202607131059_002` | 2026-07-13 |                    108 m | Big 2 393, Big 3 77           | `Big-2`, `Big-3` |        1 |
| `DJI_202607131134_003` | 2026-07-13 |                    108 m | Big 2 32, Big 3 368           | `Big-2`, `Big-3` |        1 |
| `DJI_202607131200_004` | 2026-07-13 | -16 m (height tag wrong) |                               | look             |        1 |
| `DJI_202609111135_001` | 2026-09-11 |                    109 m | Big 1 339, Big 2 150          | `Big-1`, `Big-2` |        2 |
| `DJI_202609111201_002` | 2026-09-11 |                    106 m | Big 2 356, Big 3 118          | `Big-2`, `Big-3` |        2 |
| `DJI_202609251021_003` | 2026-09-25 |                    117 m | Big 1 443, Big 2 1            | `Big-1`          |        2 |
| `DJI_202609251119_004` | 2026-09-25 |                    119 m | Big 1 66, Big 2 430           | `Big-1`, `Big-2` |        4 |
| `DJI_202609251151_005` | 2026-09-25 |                    139 m | Big 2 159, Big 3 65           | `Big-2`, `Big-3` |        4 |
| `DJI_202609251205_006` | 2026-09-25 |                    138 m | Big 3 297, Big 4 187          | `Big-3`, `Big-4` |        4 |
| `DJI_202609251314_007` | 2026-09-25 |                    176 m | Big 4 241                     | `Big-4`          |        2 |

The route images are the GPS points that fall in each Big route. Above 50 m, Big routes apply
to M3M multispectral flights. The sorter still proposes a field block for each of these sets,
because its point rule prefers a field block over a route.

Proposal: split each set into one folder per route, `IHV/SORTED/UGCS/Big-N/<date>/m3m/<set>/`.
Each image goes to the route that holds its camera position. An image outside every route goes
to the nearest route. A route with less than 5% of the set's route images joins its neighbour.
This matches the published maps, which the survey already cuts per route.

- `DJI_202607131200_004` reads −16 m, so the sorter did not test the routes. It feeds the Big 4
  map of July 13, so it is a route flight. The split plan uses its camera positions.
- `DJI_202603261147_001` feeds no map. It is the only one of these sets that is not in the
  survey journal of December 5.
- September 25 has two published Big 1 maps and two Big 4 maps, an old and a `v1` version of
  each. That is a separate duplicate to resolve.

## 2. Big route flights already sorted

31 sorted sets sit in `UGCS/Big-*` folders. 15 sit in combined folders: `Big-1+Big-2`,
`Big-2+Big-3`, and `Big-3+Big-4` hold 5 sets each. Proposal: split the 15 combined-folder sets
per route with the rule of section 1. For the 16 single-route sets, the split plan tests every
image. A set moves only if some of its images fall in another route.

## 3. Block flights in the unsorted folder

| Set                    | Date       | Height | Best fit (block coverage) | Proposal                             |
| ---------------------- | ---------- | -----: | ------------------------- | ------------------------------------ |
| `DJI_202602081314_004` | 2026-02-08 |   49 m | Cb 3%                     | look: just under the 50 m route rule |
| `DJI_202602081748_004` | 2026-02-08 |   −4 m | none                      | look: no block match                 |
| `DJI_202604300952_004` | 2026-04-30 |   10 m | H6 100%                   | `BLOCKS/H6`                          |
| `DJI_202606031227_003` | 2026-06-03 |  −16 m | P 42%                     | `BLOCKS/P`                           |
| `DJI_202606031337_005` | 2026-06-03 |  −20 m | F 5%                      | look: the F 5% patch                 |
| `DJI_202606031532_007` | 2026-06-03 |   25 m | I, tiny                   | `BLOCKS/I`                           |
| `DJI_202606051151_001` | 2026-06-05 |   39 m | C High PG route 43%       | `UGCS/Ca-Cc`                         |
| `DJI_202606051241_003` | 2026-06-05 |   34 m | P 87%                     | `BLOCKS/P`                           |
| `DJI_202606101344_005` | 2026-06-10 |  −15 m | F 5%                      | look: the F 5% patch                 |
| `DJI_202606121036_001` | 2026-06-12 |   39 m | C High PG route 41%       | `UGCS/Ca-Cc`                         |
| `DJI_202606121125_003` | 2026-06-12 |   33 m | P 90%                     | `BLOCKS/P`                           |
| `DJI_202606121152_004` | 2026-06-12 |   22 m | F 15%                     | `BLOCKS/F`                           |
| `DJI_202607031213_003` | 2026-07-03 |   31 m | P 92%                     | `BLOCKS/P`                           |
| `DJI_202607121204_003` | 2026-07-12 |   33 m | P 89%                     | `BLOCKS/P`                           |
| `DJI_202607241301_016` | 2026-07-24 |    3 m | H4 85%                    | `BLOCKS/H4`                          |

The same 5% patch of F shows up in two multispectral sets and two videos on four dates. It may
be a takeoff or test spot. A negative height means the drone took off above the flight area.

## 4. Videos

All 28 are M3M RGB videos. The I360 set is the last row.

| Set                        | Date       | Height | Best fit (block coverage)  | Proposal                                                                   |
| -------------------------- | ---------- | -----: | -------------------------- | -------------------------------------------------------------------------- |
| `DJI_202602191239_001`     | 2026-02-19 |   18 m | H6 100%, also H1, H3       | look: spans 3 H blocks                                                     |
| `DJI_202602191327_002`     | 2026-02-19 |   30 m | H6 100%, also H1, H2, H3   | look: spans 4 H blocks                                                     |
| `DJI_202602191352_003`     | 2026-02-19 |   35 m | H6 100%, also H1, H2, H3   | look: spans 4 H blocks                                                     |
| `DJI_202603141434_001`     | 2026-03-14 |   17 m | H4 100%, 10 blocks         | look: spans 10 blocks                                                      |
| `DJI_202603141533_002`     | 2026-03-14 |   35 m | H4 100%, 10 blocks         | look: spans 10 blocks                                                      |
| `DJI_202603141620_003`     | 2026-03-14 |   16 m | F 25%                      | `BLOCKS/F`                                                                 |
| `DJI_202603251241_001`     | 2026-03-25 |   −3 m | F 20%                      | `BLOCKS/F`                                                                 |
| `DJI_202603251254_002`     | 2026-03-25 |   −5 m | F 20%                      | `BLOCKS/F`                                                                 |
| `DJI_202603251450_001`     | 2026-03-25 |    9 m | P 0%                       | look: no block coverage                                                    |
| `DJI_202604291500_003`     | 2026-04-29 |   11 m | H6 100%, also H1, H3       | look: spans 3 H blocks                                                     |
| `DJI_202605201511_005`     | 2026-05-20 |    1 m | P 3%                       | look: small part of P                                                      |
| `DJI_202605291338_005`     | 2026-05-29 |   11 m | H4 50%                     | `BLOCKS/H4`                                                                |
| `DJI_202606031317_004`     | 2026-06-03 |  −17 m | F 5%                       | look: the F 5% patch                                                       |
| `DJI_202606101212_001`     | 2026-06-10 |   −1 m | Ca 47%                     | `BLOCKS/Ca`                                                                |
| `DJI_202606101239_002`     | 2026-06-10 |    4 m | Cc 67%                     | `BLOCKS/Cc`                                                                |
| `DJI_202606101303_003`     | 2026-06-10 |  −16 m | B North 31%                | `BLOCKS/B-North`                                                           |
| `DJI_202606101320_004`     | 2026-06-10 |  −15 m | P 42%                      | `BLOCKS/P`                                                                 |
| `DJI_202606171430_005`     | 2026-06-17 |    0 m | Ca 46%                     | `BLOCKS/Ca`                                                                |
| `DJI_202606171459_006`     | 2026-06-17 |   −3 m | Ca 30%                     | `BLOCKS/Ca`                                                                |
| `DJI_202606171519_007`     | 2026-06-17 |    8 m | Cc 8%                      | look: small part of Cc                                                     |
| `DJI_202606191245_001`     | 2026-06-19 |    2 m | Cc 71%, route continuation | `BLOCKS/Cc`                                                                |
| `DJI_202606191316_002`     | 2026-06-19 |    2 m | Cc 58%, route continuation | `BLOCKS/Cc`                                                                |
| `DJI_202606191345_003`     | 2026-06-19 |  −10 m | I 0%                       | look: no block coverage                                                    |
| `DJI_202606191438_004`     | 2026-06-19 |  −15 m | P 39%                      | `BLOCKS/P`                                                                 |
| `DJI_202606261026_001`     | 2026-06-26 |   none | no GPS                     | same flight as the sorted `UGCS/Ca-Cc/2026-06-26/m3m/DJI_202606261026_001` |
| `DJI_202606261057_002`     | 2026-06-26 |   none | no GPS                     | same flight as the sorted `UGCS/Ca-Cc/2026-06-26/m3m/DJI_202606261057_002` |
| `DJI_202606261213_005`     | 2026-06-26 |  −13 m | P 40%                      | `BLOCKS/P`                                                                 |
| `DJI_202606261243_006`     | 2026-06-26 |  −16 m | F 5%                       | look: the F 5% patch                                                       |
| I360 `20261017_105523_002` | 2026-10-17 |   none | no GPS, 9 seconds          | look: a false start 32 seconds before the Cc and Cb sets of that morning   |

For a video that spans several blocks, there are two choices. A combined block folder such as
`BLOCKS/H1+H2+H3+H6` keeps the video whole. A `reviewed_spatial_scope` marker would leave it
unsorted, but no review action sets that marker yet.

## 5. Sorted block sets that may be route flights

The sorted report flags these `BLOCKS/` sets as continuations of a route. If a set flew above
50 m, it is a route flight and belongs under `UGCS/`. We check the heights before we propose a
move.

| Set                                                | Block share                    | Route evidence                |
| -------------------------------------------------- | ------------------------------ | ----------------------------- |
| `BLOCKS/Ca/2026-02-08/m3m/DJI_202602081133_001`    | Ca 98%                         | Big 1                         |
| `BLOCKS/Cb/2026-02-08/m3m/DJI_202602081207_002`    | Cb 82%, Ca 15%                 | Big 1                         |
| `BLOCKS/Cb+Cc/2026-02-08/m3m/DJI_202602081241_003` | Cc 62%, Cb 28%, Ca 7%          | Big 1                         |
| `BLOCKS/Cd/2026-01-17/m3m/DJI_202601171530_001`    | Cd 66%, Train Barn 16%, Ce 13% | Big 1                         |
| `BLOCKS/Cd/2026-01-17/m3m/DJI_202601171603_002`    | Cd 58%, Train Barn 23%, Ce 15% | Big 1                         |
| `BLOCKS/Ce/2025-12-16/m3m/DJI_202512161206_006`    | Ce 53%, Cc 37%                 | Big 1, an oblique set on hold |
| `BLOCKS/Ca/2026-07-23/m3m/DJI_202607231448_010`    | Ca 76%                         | C High PG                     |
| `BLOCKS/Ca/2026-07-23/m3m/DJI_202607231521_011`    | Ca 85%                         | C High PG                     |

## Decisions of December 22

We decided each part of this review on December 22. No set has moved yet.

1. **Path update before any move.** A move of a set that feeds a map waits for a step that
   updates the old path in the catalog source record, the survey journal, the provenance of
   each map (`source_inputs`), and the survey policy. The step runs only when the file lists of
   the copy and the original match. It has a dry run first, and the moves go in batches.
2. **Big route split by camera position.** Each capture goes whole (all its band images) to the
   Big route that holds its camera. A capture outside every route goes to the nearest route. A
   route with under 5% of a flight's captures joins the nearest remaining route. The four Big
   routes do not overlap. Of the 62 Big flights, 38 split into two routes and 22 stay in one.
   The two May 25 sets `_001` and `_004` have no MRK file and wait for image GPS. 28 flights
   have a small piece, 72 captures in all, at most 2.4% of a flight. The smallest piece that
   stays is 7.8%, so any limit from 3% to 7% gives the same folders.
   [Counts per flight](route-split.json)
3. **Rows of sections 3 and 4.** The table below gives each of the 43 rows. A photo grid that
   covers touching blocks goes to a combined folder, as `P+Q` already does. A video splits by
   segment, where a segment is one D and F file pair with its SRT. A photo set with two areas
   that do not touch splits by capture. A video with no main block goes to a new `TOURS/`
   folder. Stray images, such as transit, the flight home, or a few photos in another block,
   stay with their set or piece. They do not count when we decide its block or route.
4. **Section 5.** All 8 sorted block sets flew at 10 m to 38 m, under the 50 m route rule. They
   stay where they are.
5. **June 26 recovery folders.** They stay in place with the review action `ignore`. We copied
   each playable clip into its sorted set.
   [Recovery record](../june26-untrunc-1220/README.md#copy-to-the-sorted-sets)
6. **I360 `20261017_105523_002`.** It stays unsorted with the review action `ignore`.

| Date       | Set                    | Kind   | Decision                                      | Destination                   |
| ---------- | ---------------------- | ------ | --------------------------------------------- | ----------------------------- |
| 2026-02-08 | `DJI_202602081314_004` | photos | one block (our change: Cc with extra overlap) | `BLOCKS/Cc`                   |
| 2026-02-08 | `DJI_202602081748_004` | video  | tour                                          | `TOURS/2026-02-08/m3m`        |
| 2026-02-19 | `DJI_202602191239_001` | video  | tour                                          | `TOURS/2026-02-19/m3m`        |
| 2026-02-19 | `DJI_202602191327_002` | video  | tour                                          | `TOURS/2026-02-19/m3m`        |
| 2026-02-19 | `DJI_202602191352_003` | video  | tour                                          | `TOURS/2026-02-19/m3m`        |
| 2026-03-14 | `DJI_202603141434_001` | video  | tour                                          | `TOURS/2026-03-14/m3m`        |
| 2026-03-14 | `DJI_202603141533_002` | video  | tour                                          | `TOURS/2026-03-14/m3m`        |
| 2026-03-14 | `DJI_202603141620_003` | video  | tour                                          | `TOURS/2026-03-14/m3m`        |
| 2026-03-25 | `DJI_202603251241_001` | photos | one block                                     | `BLOCKS/F`                    |
| 2026-03-25 | `DJI_202603251254_002` | photos | one block                                     | `BLOCKS/F`                    |
| 2026-03-25 | `DJI_202603251450_001` | video  | tour                                          | `TOURS/2026-03-25/m3m`        |
| 2026-04-29 | `DJI_202604291500_003` | video  | tour                                          | `TOURS/2026-04-29/m3m`        |
| 2026-04-30 | `DJI_202604300952_004` | video  | tour                                          | `TOURS/2026-04-30/m3m`        |
| 2026-05-20 | `DJI_202605201511_005` | video  | tour                                          | `TOURS/2026-05-20/m3m`        |
| 2026-05-29 | `DJI_202605291338_005` | video  | split by segment                              | `BLOCKS/Cb` + `BLOCKS/H4`     |
| 2026-06-03 | `DJI_202606031227_003` | video  | one block                                     | `BLOCKS/P`                    |
| 2026-06-03 | `DJI_202606031317_004` | video  | one block                                     | `BLOCKS/F`                    |
| 2026-06-03 | `DJI_202606031337_005` | video  | one block                                     | `BLOCKS/F`                    |
| 2026-06-03 | `DJI_202606031532_007` | photos | nearest block (2 test photos)                 | `BLOCKS/I`                    |
| 2026-06-05 | `DJI_202606051151_001` | photos | one block                                     | `UGCS/Ca-Cc`                  |
| 2026-06-05 | `DJI_202606051241_003` | photos | combined folder                               | `BLOCKS/P+Q`                  |
| 2026-06-10 | `DJI_202606101212_001` | video  | one block                                     | `BLOCKS/Ca`                   |
| 2026-06-10 | `DJI_202606101239_002` | video  | split by segment                              | `BLOCKS/Cb` + `BLOCKS/Cc`     |
| 2026-06-10 | `DJI_202606101303_003` | video  | one block                                     | `BLOCKS/B-North`              |
| 2026-06-10 | `DJI_202606101320_004` | video  | one block                                     | `BLOCKS/P`                    |
| 2026-06-10 | `DJI_202606101344_005` | video  | one block                                     | `BLOCKS/F`                    |
| 2026-06-12 | `DJI_202606121036_001` | photos | one block                                     | `UGCS/Ca-Cc`                  |
| 2026-06-12 | `DJI_202606121125_003` | photos | combined folder                               | `BLOCKS/P+Q`                  |
| 2026-06-12 | `DJI_202606121152_004` | photos | split by capture                              | `BLOCKS/B-South` + `BLOCKS/F` |
| 2026-06-17 | `DJI_202606171430_005` | video  | one block                                     | `BLOCKS/Ca`                   |
| 2026-06-17 | `DJI_202606171459_006` | video  | one block                                     | `BLOCKS/Ca`                   |
| 2026-06-17 | `DJI_202606171519_007` | video  | one block                                     | `BLOCKS/Cc`                   |
| 2026-06-19 | `DJI_202606191245_001` | video  | split by segment                              | `BLOCKS/Cb` + `BLOCKS/Cc`     |
| 2026-06-19 | `DJI_202606191316_002` | video  | one block                                     | `BLOCKS/Cc`                   |
| 2026-06-19 | `DJI_202606191345_003` | video  | split by segment                              | `BLOCKS/B-North` + `BLOCKS/I` |
| 2026-06-19 | `DJI_202606191438_004` | video  | one block                                     | `BLOCKS/P`                    |
| 2026-06-26 | `DJI_202606261026_001` | none   | recovery folder                               | stays, marked `ignore`        |
| 2026-06-26 | `DJI_202606261057_002` | none   | recovery folder                               | stays, marked `ignore`        |
| 2026-06-26 | `DJI_202606261213_005` | video  | split by segment                              | `BLOCKS/B-North` + `BLOCKS/P` |
| 2026-06-26 | `DJI_202606261243_006` | video  | split by segment                              | `BLOCKS/F` + `BLOCKS/P`       |
| 2026-07-03 | `DJI_202607031213_003` | photos | combined folder                               | `BLOCKS/P+Q`                  |
| 2026-07-12 | `DJI_202607121204_003` | photos | combined folder                               | `BLOCKS/P+Q`                  |
| 2026-07-24 | `DJI_202607241301_016` | video  | one block                                     | `BLOCKS/H4`                   |
