# July 3 B-North RGB texture comparison

Six fixed crops now provide a repeatable local comparison of the retained northeast failure.
The comparison completes in less than 0.2 seconds. Steep native mesh faces follow visible smear
boundaries. The mesh and texture-selection paths need further isolation. The visual and
source-position holds remain. No repair trial or publication occurred.

## Fixed comparison

The baseline is the retained 1,536-square window at native column 27,321 and row 16,239. Its
SHA-256 is:

```text
7dbcf8d5ba550403947e6df7294f01ba31cb9b2b1ebf99ff752f9f32612f1575
```

Three crops cover visible smear regions. Three retain nearby ground and vegetation detail.
Their fixed coordinates and measurements are in [comparison.json](evidence/comparison.json).
The [contact sheet](evidence/comparison.png) uses unscaled RGB samples. Each future candidate
must use this same window, grid, and encoding. No alignment or resampling occurs.

The comparison records changed channel counts, mean absolute change, gradient energy,
directional coherence, and Laplacian variance. These values describe local changes. They do not
classify repair success. Natural vegetation and shadows can also change these measures. An
unchanged candidate is explicitly marked as the known failure.

The baseline control takes 0.179 seconds. The independent retained native-window control takes
0.144 seconds. Both identify the same unchanged failure with zero changed channel samples. A
deterministic numerical smoothing control increases directional coherence and reduces fine
detail. This proves metric sensitivity to that controlled change. It does not validate an
artifact detector or a release threshold.

## Native geometry evidence

Four native artifacts pass bounded full-file reads with exact ETag and size checks. Their
identities and SHA-256 values are in
[native-stage-identities.json](evidence/native-stage-identities.json). The captured
[native log](evidence/native-log.json) reports ODM 3.6.2 and 354 images. Its actual options use
high point-cloud quality, a 200,000-vertex mesh target, and the normal 2.5D path. Fast
orthophoto and 3D mesh selection are disabled. The 2.5D DSM resolution is 0.02 metres. The
orthophoto stage caps output spacing near 0.50 centimetres despite the 0.10-centimetre request.

The native PLY contains 199,290 vertices and 397,926 faces. The textured OBJ contains the same
vertex count and 380,819 faces. The face-count difference alone does not establish a defect.
The actual orthophoto command supplies east and north offsets of 509,205 and 4,257,136 metres.
Those offsets and the retained raster transform place native triangle edges on the diagnostic
window without fitting them to the visible artifact.

The [geometry overlay](evidence/mesh-steep-overlay.png) marks faces whose surface area is at
least three times their horizontal projected area. Red edges closely follow visible smear
patches. This ratio describes steep surfaces. It is a diagnostic threshold, not a quality
limit. Of 2,322 faces whose bounding boxes intersect the window, 1,268 meet this threshold.
Their rasterized projections cover about 12.91% of the window.

| Fixed crop       | Projected steep-face fraction |
| ---------------- | ----------------------------- |
| Smear west       | 20.07%                        |
| Smear east       | 20.21%                        |
| Smear south      | 16.99%                        |
| Detail northwest | 0.00%                         |
| Detail center    | 0.00%                         |
| Detail southeast | 10.12%                        |

These local associations narrow the investigation. They do not prove that the mesh, camera
projection, or texture selection caused the visible stretch. Steep faces can occur in valid
vegetation geometry. The southeast detail crop also contains such faces.

ODM's tagged
[meshing stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/odm_meshing.py) and
[mesh implementation](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/opendm/mesh.py) build the
normal 2.5D mesh from a smoothed DSM. The tagged
[texturing stage](https://github.com/OpenDroneMap/ODM/blob/v3.6.2/stages/mvstex.py) applies
nadir texturing to that mesh. These sources explain the path confirmed by the actual native
log. They do not establish the failure cause.

## Source comparison

A bounded one-megabyte NVM prefix contains all 354 native cameras and 13,251 complete track
observations. The native calibration uses a Brown model. The undistorted reconstruction uses a
perspective model. A simple pinhole comparison against exported track coordinates has a median
residual above 200 pixels. Applying Brown calibration and per-axis observation scaling reduces
that median to 4.82 pixels and its 95th percentile to 7.27 pixels. Large outliers remain. This
diagnostic control does not qualify source projection or establish a native processing bug.
Both results remain in the evidence.

The camera and mesh predict a smaller source search region. The source JPEG still passes its
original full-file hash. A SIFT comparison searches that region with the original ratio and
RANSAC tolerance. It finds 54 ratio matches and 32 homography inliers. The original minimum of
20 inliers is unchanged. The median inlier fit is 0.96 source pixels. Inliers span about 1,183
by 1,061 native pixels. The prior full-image search had 19 inliers.

The [matched source preview](evidence/sift-matched-source-preview.png) and
[feature pairs](evidence/sift-crop-matches.jpg) support local source-to-window texture
correspondence. The [fit report](evidence/sift-projected-crop.json) retains the search basis,
polygon, transform, and measurements. This is a planar diagnostic fit across a 3D scene. It
does not qualify every pixel, occlusion, absolute position, or ground accuracy. The source
shows recognizable vegetation and ground detail. The native smear remains visible.

## Next bounded diagnosis

The local source match now passes its original inlier condition. Distinguish faulty surface
geometry from texture-view selection before choosing a repair. Preserve camera reconstruction,
verified sources, dense points, original mesh, textures, and published objects. A later repair
must write isolated output and use this same comparison. Require full-scene and existing
registration gates after any promising local result.

The executable diagnostics remain in `/tmp/ihv-odm-rgb-texture-20261015/` during this open
investigation. The [source audit](evidence/diagnostic-source-audit.json) retains their exact
bytes and hashes. These are incident diagnostics, not a supported processing interface. No
runtime module, native option, source image, output pixel, or catalog record changed.

## Validation

The comparison verifies the baseline file hash and exact image dimensions. The native and COG
controls agree at every RGB sample. Numerical sensitivity and native geometry projection checks
pass. The contact sheet and mesh overlay were inspected visually. The retained source-position
hold remains required.

This slice changes task records and retained evidence only. It needs Markdown, formatting,
prose, link, and preservation checks. It does not require another image build, shared-service
restart, or runtime test gate. The previous full gate passed 5,316 main tests and 148 Dagster
tests, with eight expected skips. The parent RGB repair remains open.
