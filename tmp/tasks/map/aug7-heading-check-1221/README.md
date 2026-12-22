# August 7 B North camera heading check, December 21

The August 7 v3, surface, and mesh 1M orthophotos show rows that run diagonally and break at
image seams. The published July 3 multispectral and RGB maps of B North show straight
north–south rows at the same ground ([review page](../aug7-ortho-review-1221/README.md)). Rows
do not change direction between July and August, so we checked the v3 camera headings.

Result: the v3 bundle adjustment turned the cameras away from their true heading by a median of
20.8°. The DJI tag heading, which ODM used as the prior, was correct. The surface and the
capture are not the main cause of the bent rows.

## Headings

For each of the 306 v3 shots we compared three headings of the image top
([v3 reconstruction](../aug7-full-source-trial-1220/trial-v3/reconstruction.json),
[XMP scan](../aug7-full-source-trial-1220/trial-v4/xmpscan-v3.json)):

- True: `GimbalYawDegree`, plus 180° when `GimbalRollDegree` is near 180°.
- Prior: `FlightYawDegree`, which the patched ODM uses with roll 0°.
- Reconstructed: the image top of the v3 camera rotation.

| Difference           | Median | 10th to 90th percentile | Over 20° |
| -------------------- | -----: | ----------------------- | -------: |
| Prior − true         |  −0.1° | −1.5° to 1.0°           |        0 |
| Reconstructed − true | +20.8° | +2.0° to +32.8°         |      159 |

Correction, December 21: the prior row compares two tags, not the OPK that ODM wrote. That OPK
was +32.8° from the true heading on every shot, because ODM `compute_opk` builds north in ECEF
([layer image record](../odm-heading-layer-1221/README.md#the-start-headings-were-33-off)).

The roll patch gives the right prior heading. But ODM 3.6.2 OpenSfM uses the OPK prior only to
place the start poses for triangulation and to select pairs. Its bundle adjustment adds GPS
position priors and no rotation prior. The Python bundle bindings have `add_absolute_pan`,
`add_absolute_tilt`, and `add_absolute_roll`, but only the OpenSfM tests call them. With 71% of
the tracks in 2 images and rows that repeat, nothing held the headings.

Correction, December 21: the pan and roll priors cannot hold a nadir heading. Pan is the
compass direction of the viewing axis, and both errors give 0 when that axis is vertical. The
[layer image record](../odm-heading-layer-1221/README.md) uses a relative rotation from a fixed
anchor instead.

## Flat-plane projection

[planar_check.py](planar_check.py) ran in the read-only Pod `aug7-heading-check-1221` (UID
`e54fcd44-4915-486a-9f85-65c618b73459`, [YAML](check-pod.yaml)) on the v3 workspace. For a 40
by 40 m area at 2 cm it projects the native G images onto a flat plane at the median point
height. Each pixel takes the image whose camera centre is nearest. Variant `recon` uses the v3
rotations. Variant `tags` keeps the v3 camera centres and builds a nadir rotation on the tag
heading.

| Area                | Centre (EPSG:32610)   | Shots |
| ------------------- | --------------------- | ----: |
| Bent rows, west mid | 509176.55, 4257127.28 |    31 |
| Control, east       | 509245.53, 4257088.52 |    26 |

In both areas the `recon` rows run diagonally, in a different direction in each image patch.
The `tags` rows run near north–south and mostly continue across the seams, as on July 3. The
flat plane leaves some seam offsets. The page `heading.html` in the review folder shows both
pairs.

## What this changes

- The bent rows come from the camera headings. The earlier explanations, which were the 2.5D
  mesh pits, the dense-cloud gaps, and a capture limit, describe effects of the wrong poses.
  The matches that "fit one motion but not the model pose" may be right, and the model pose
  wrong.
- The next trial reruns the v3 bundle adjustment with a heading prior from the tags, through
  the anchored rotation prior of the `ihv-odm` layer image, and then reruns ODM from the dense
  step. Gates: the reconstructed heading within 3° of the tag heading in 95% of shots, and
  straight rows in the flat-plane check and the orthophoto.
- The production port of the triangulation setting needs the same heading prior.
- The July 24 Ca–Cc v2 trial also used triangulation. Its headings need the same check before
  we decide its crop and exception.

## Newer ODM

On December 21, ODM 3.6.2 (August 12, 2026) was the latest release. The Docker tag `edge`
(December 16, `sha256:c9532497da1f…`) builds master, 146 commits ahead of 3.6.2. Master brings
OpenSfM commit `118771173` ("OpenSfM:v1 (ODM:370)") and OpenMVS 2.4.0.

- `opendm/photo.py` changed only how it passes GPS accuracy. It still takes the heading from
  `FlightYawDegree` and adds `GimbalRollDegree`, so the roll fault stays.
- The new bundle adjustment reweights outliers (IRLS) and takes horizontal and vertical GPS
  accuracy apart. Its only orientation prior is an up vector, with
  `align_method: orientation_prior`, which holds tilt and roll but not heading. It still adds
  no heading prior.

So an upgrade alone does not fix the rows. The outlier reweighting could reduce the drift, and
a sparse-only run of `edge` on a copy of the v3 workspace would measure that.

## Holes in the flat-plane images

The `start` and `prior` flat-plane images have dark holes between the image patches. We ran
[coverage_check.py](coverage_check.py) on the `start` reconstruction with the same grid and
plane, to find out whether the capture or the check made them.

| Area      | Nearest image misses | Seen by another image | Seen by no image | Images per pixel  |
| --------- | -------------------: | --------------------: | ---------------: | ----------------- |
| Bent rows |                14.6% |                  100% |                0 | median 14, p10 9  |
| Control   |                 3.9% |                  100% |                0 | median 14, p10 10 |

- The cameras are 16.3 m and 17.7 m above the check plane.
- Of the 308 captured G images, the reconstruction keeps 306. It leaves out
  `DJI_20260807121750_0245_MS_G_point214.TIF` and `DJI_20260807122005_0308_MS_G_point276.TIF`.
  The DJI frame numbers have no gap.

So the holes come from the check, not from the capture. The check fills each pixel from the
image with the nearest camera centre only. Where that image does not reach the pixel on the
flat plane, the pixel stays dark, though nine or more other images see it. The overlap is
ample, and no frame is missing.

Local files (untracked): `rows/` and `control/` with both PNG images and `report.json`, and
`start-rows/`, `start-control/`, `prior-rows/`, and `prior-control/` with `recon.png` and
`report.json`.
