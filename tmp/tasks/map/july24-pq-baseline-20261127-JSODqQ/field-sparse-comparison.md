# July 24 P + Q sparse descriptor comparison

Both local ODM 3.6.2 runs read the same 380 multispectral families and camera priors. The runs
used the same image and options except for the feature descriptor. Both stopped after sparse
reconstruction.

| Run                | Grown components | Registered shots | Registered in Block P | Block P horizontal error p99 | Block P maximum |
| ------------------ | ---------------: | ---------------: | --------------------: | ---------------------------: | --------------: |
| Published archive  |                8 |              364 |            223 of 225 |                       8.50 m |         17.81 m |
| Local RootSIFT     |                7 |              366 |            225 of 225 |                      10.55 m |         26.97 m |
| Local RootDSP-SIFT |                9 |              368 |            225 of 225 |                       0.79 m |          0.81 m |

Each local merge produced one final component. Both local runs restored Block P shots 160
and 177. RootDSP-SIFT also restored shots 361 and 362 and left 12 omitted shots outside the
Block P window. Its Block P median horizontal distance to the survey MRK was 0.53 m. The
previous archive measured distance in UTM. Both local runs used east and north coordinates
around the OpenSfM reference point.

Use RootDSP-SIFT for the next private Field reconstruction trial. Compare the resulting raster
with the current mosaic at the saved 20 cm crop. Verify row continuity and coverage before
publication. The height screen still holds the capture out of Big processing. The current local
trial stopped before the surface and raster steps.

- [RootDSP-SIFT receipt](field-local-sparse-status.json)
- [RootSIFT receipt](field-local-rootsift-status.json)
- [Camera-position comparison](field-sparse-positions.json) and
  [comparison script](compare-sparse-positions.py)
