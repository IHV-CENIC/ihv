# August 7 B North orthophoto review page, December 21

The map TODO item "Resolve the August 7 B-North pre-mesh geometry hold" waits for our visual
review of the v3, surface, and mesh 1M orthophotos. This folder holds a local page for that
review. The trials are in the
[August 7 trial record](../aug7-full-source-trial-1220/README.md).

## Open the page

1. In this folder, run `python3 -m http.server 8765 --bind 127.0.0.1`.
2. Open <http://127.0.0.1:8765/index.html>.

The page and its tiles stay on this Mac. It loads a local copy of OpenSeadragon 4.1.1
(`openseadragon.min.js`, SHA-256
`7fdfdc04f10db24346c574104d74d442dadc80881912b3447d695397c629dc0c`) and no other outside code.

- **Side by side** shows the three orthophotos in three synced panes.
- **Flip** shows one pane. Keys `1`, `2`, and `3` choose the layer, and `b` blinks through
  them. The ground and the zoom stay the same when the mode changes.
- **Go to** buttons open the areas that the trial record names: the two smooth patches in the
  west half, the bent rows of the west middle, the south edge, the north-west pits, and a
  well-matched east area as a control.
- The review form keeps our choices in the browser and copies them as text.

## July 3 reference layers

The page also shows the published July 3 B North multispectral and RGB maps on the same grid.
July 3 flew about 20 m above the terrain, as August 7 did, and its maps show straight
north–south rows. The August 7 rows run diagonally. The
[heading check](../aug7-heading-check-1221/README.md) traced that to the v3 camera headings,
and `heading.html` in this folder shows its flat-plane pairs.

[render_reference.py](render_reference.py) warped an internal overview of each public COG to
the grid: the 2× overview of the multispectral map (1.67 cm) and the 4× overview of the RGB map
(1.99 cm). Each layer has its own 1st to 99th percentile stretch. The renders ran in the West
Pod `aug7-ortho-reference-1221` (UID `bf71a835-72dd-4f5b-8c1c-eeeebdb294e3`,
[YAML](reference-pod.yaml)), because range reads from the Mac ran at about 1.5 MB/s. We copied
them in 19 checked 8 MB parts and deleted the Pod.

## Heading prior layer

The layer `prior` is the orthophoto of the `prior-dense` trial in the
[layer image record](../odm-heading-layer-1221/README.md). Its pixel is 0.79 cm, not 0.83 cm,
so [render_onto.py](render_onto.py) warps it (bilinear) onto the grid of `tiles/meta.json` and
uses the v3 stretch from that file. It ran in the read-only Pod `aug7-ortho-review-prior-1221`
([YAML](reader-prior-pod.yaml)) in 297 s. The 922 tiles came back in 8 checked 8 MB parts, and
the tar file hash matched. We deleted the Pod.

The page now shows v3, `prior`, and July 3 MS by default. In `prior` the rows run north to
south across the whole block, as in July 3.

## How we made the tiles

The read-only Pod `aug7-ortho-review-1221` (UID `e682bf1b-4723-4025-b4a0-fb809fc23b9f`,
[YAML](reader-pod.yaml)) mounted the West scratch claim and ran
[render_tiles.py](render_tiles.py) on the three `odm_orthophoto/odm_orthophoto.tif` files.

- The three rasters have one pixel size (0.83 cm) and CRS, but v3 sits 120 columns and 6 rows
  away from the other two. The script puts all three on their union grid, 20,753 × 32,617
  pixels.
- Each top tile level has half the input resolution, 1.66 cm per pixel, from a 2 × 2 mean of
  the valid pixels.
- Colors are color infrared: NIR, Red, and Green as red, green, and blue. One 1st to 99th
  percentile stretch from 400 sampled v3 windows applies to all three.
- Each pyramid has 922 JPEG tiles of 512 pixels at 15 levels, about 60 MB. The three renders
  ran in parallel in about 220 s.

`kubectl cp` and a plain `tar` stream both broke during the copy. We split each tar file into 8
MB parts and copied each part with a SHA-256 check. All 24 parts matched.

Local files (untracked): `tiles/`, `index.html`, `openseadragon.min.js`, and the scripts. We
deleted the Pod after the copy.
