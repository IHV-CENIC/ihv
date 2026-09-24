# July 24 F ODM recovery

## Failed run

Job `map-local-odm-drone-multispectral-20260724-f-dji-20260-6e157b4a` failed on September 21.
Its source was `DJI_202607241154_013`. The failed checkpoint has 1,598 verified files at the F
published-set path. Keep that checkpoint and the 974 current source files. The source has 194
JPGs and 776 TIFs. The other four files are flight logs.

The saved ODM log shows exit 134 in `texrecon`. It tried to texture a 3D mesh with 579 vertices
and zero faces. The saved terrain mesh has 183,147 vertices and 365,632 faces. The short check
in `tmp/july24-f-20260924/mesh_gate.py` reads the 3D mesh header from S3. It fails on this
exact zero-face condition on repeated runs.

OpenSfM kept 191 of 194 camera positions in one component, with a mean reprojection error of
0.609 pixel. The saved image record has 194 complete five-image families. Its ODM pitch is 0 or
0.1 degrees, with no unknown pitch. These checks do not prove ground accuracy.

The camera positions span about 162 × 146 m. Yet 24 sparse points lie more than 1 km from the
median camera position, and 13 lie more than 10 km away. The terrain mesh spans more than 5 ×
21 km and extends far below the local ground height. These outliers make the terrain output
unsafe to publish, even if ODM skips the broken 3D texture step.

## Trial rule

The next trial should keep all 970 images and the pinned ODM 3.6.2 settings. It should skip the
separate 3D model and use a reviewed spatial bound before point filtering. A candidate box
extends 100 m beyond the saved camera positions in each direction. It contains every camera
position and all of the current F block boundary. It would omit 26 of 117,393 sparse points and
34,251 of 183,147 saved terrain-mesh vertices. This count tests the bound against old outputs;
it does not prove that a new run will succeed.

Run the trial in a separate workspace and keep its output outside the published ODM path. Check
camera retention, mesh extent, valid raster coverage, row shape, and band alignment before any
catalog or COG update. The failed Job and checkpoint remain in place.

The
[ODM 3.6.2 mesh stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/odm_meshing.py)
skips the full 3D mesh with `--skip-3dmodel` but keeps the terrain mesh. Its
[texturing stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/mvstex.py) then uses
the terrain mesh. Its
[point filter stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/odm_filterpoints.py)
applies a supplied boundary before meshing. These are code-path checks, not proof of the
trial's image quality.

## Bounded trial in progress

Job `map-odm-july24-f-boundary-trial-20260924` started on September 24. It uses all 970 native
images, ODM 3.6.2, `--skip-3dmodel`, and the reviewed boundary. The boundary contains all saved
camera positions and the current F block polygon. Its GeoJSON SHA-256 is
`4149a3cc425abd1024e80aa761cd06d58cedd8657b340b205b0a73586431f271`.

The Job has a separate batch label and no controller handoff. Successful outputs go only to
`IHV/PUBLISHED/BLOCKS/F/2026-07-24/m3m/DJI_202607241154_013/derivatives/odm-trials/map-odm-july24-f-boundary-trial-20260924/`.
Failed outputs go to the matching `odm-checkpoints/` trial path. Neither path updates the
published ODM output or catalog. The download checks for 128 GiB of free node storage before
copying images. The Job requests 16 CPUs, 192 GiB of memory, and 91 GiB of local workspace
storage for processing. The reviewed Kubernetes Job spec was stored with `suspend: true`, then
started after confirming the isolated output path and boundary argument.

The trial is running. Its output still needs mesh, raster coverage, row-shape, and band checks
before any publication decision.
