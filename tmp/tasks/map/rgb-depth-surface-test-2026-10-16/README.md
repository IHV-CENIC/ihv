# RGB depth-supported surface test

Date: 2026-10-16 PDT. The RGB repair, source-position, and publication holds remain open.

This test uses retained camera depth maps to check the proposed surface and filter the dense
point cloud. The parent task remains “Resolve July 3 B-North RGB northeast texture stretching
before visual release,” under “Map Application TODO → Priority Tasks.” It follows the
[admission diagnosis](../rgb-photographic-support-2026-10-16/README.md).

## Scope and preservation

The slice starts at commit `e53f44e1d97e6578c88c193341ea655f5275cbdc` with a clean index. The
[workspace baseline](evidence/workspace-before.json) records the initial state. Owned changes
are `map/TODO.md`, the October 16 changelog entry, this record, and its evidence. Executable
incident tools remain at `/tmp/ihv-rgb-depth-support-20261016/` outside the repository.

The original native smear remains reproducible. Its three fixed regions still exceed the
unchanged mapping threshold. Nearby detail controls remain clear. This slice does not change
production settings, source data, catalog records, original Jobs, or publication state.

## Retained depth evidence

The retained inventory contains 353 OpenMVS depth maps for 354 calibrated images. Each map
header contains its image filename, camera calibration, pose, and neighbor IDs. All headers
pass exact ETag, byte-range, length, layout, and matrix checks. The
[header archive](evidence/depth-headers.tar.gz) preserves their exact bytes. See the
[header receipts](evidence/all-depth-headers.json) and
[archive readback](evidence/header-archive-proof.json).

The missing depth map belongs to camera `0010`. Its full camera frustum cannot intersect the
original crop's bounding box. The conservative context screen retains all twenty available maps
whose frusta may intersect that box. All twenty filenames, camera centers, rotations, and
scaled focal lengths match the original NVM camera definitions. The complete maps total
522,197,406 bytes. Each download checks ETag, length, SHA-256, and post-read identity. See the
[context selection](evidence/context-selection.json) and
[depth source proofs](evidence/context-depth-proof.json).

The reader follows the retained `DR` binary layout. It checks dimensions, flags, neighbor IDs,
rotation matrices, finite depths, and exact payload lengths. Depth is optical-axis Z, not
Euclidean ray distance. The maps have quarter-resolution calibration with the correct
pixel-center offset. Their confidence values are not assumed to be normalized probabilities.
See the
[upstream format](https://github.com/cdcseacave/openMVS/blob/v2.3.0/libs/MVS/Interface.h).

The first transport scan times out on one request. The corrected fetch retains per-file
receipts, preserves failures and partial files, and retries transport errors at most three
times. Complete source identity checks still apply. The initial assumption of 354 retained maps
is corrected against the actual 353-map inventory and the missing-camera frustum check.

## Proposed surface versus image depth

The exact heightfield pixel locations are projected into the original eleven local depth maps.
Among the 152,629 unsupported pixels, 131,708 have at least one valid depth estimate. Another
20,921 have none in those maps. These are nearest-depth-pixel comparisons under the retained
reconstruction and calibration. They are not independent ground accuracy or dense
correspondence proof.

| Depth tolerance | Pixels with one agreeing view | Pixels with two agreeing views |
| --------------- | ----------------------------: | -----------------------------: |
| 0.05 metres     |                        36,860 |                         24,482 |
| 0.10 metres     |                        51,603 |                         39,414 |
| 0.20 metres     |                        68,196 |                         53,879 |

For pixels with valid estimates, the median minimum absolute depth difference is 0.183 metres.
The 95th percentile is 4.130 metres. Such differences can reflect foreground occlusion,
estimation errors, mixed depth pixels, or surface error. Agreement at some locations does not
qualify the complete surface. Missing estimates do not prove that photographs lack support. See
the [surface-depth receipt](evidence/depth-support.json).

## Point subset and frozen controls

The experimental filter keeps an original point only when at least three retained depth maps
agree within 0.10 metres. One agreeing camera pair must have at least five degrees of ray
separation. All twenty context maps participate. The filter uses nearest depth pixels and
shared reconstruction data. It does not claim independent observations or ground truth.

The selected subset contains 372,060 of 496,320 original records. Selection preserves each
record's coordinates, normal, color, view field, and order byte for byte. No retained point is
moved. The candidate threshold is fixed before native rendering. A sensitivity check retains
354,723 points at 0.05 metres and 378,992 points at 0.20 metres. These alternatives are
reported without substituting them for the chosen candidate. See the
[filter proof](evidence/cloud-filter-proof.json),
[membership](evidence/cloud-filter-membership.npz), and
[unchanged selected records](evidence/filtered.ply.gz).

All 80 previously accepted photographic tracks are frozen before candidate surface
construction. Their coordinates do not enter the filter or DSM fit. A candidate fails if any
track's absolute height error worsens by more than 0.03 metres against the baseline. Missing or
out-of-grid controls also fail. These tracks share the retained images and calibration. They
lie between 0.186 and 0.867 metres in local Z and do not cover every higher surface. They
cannot establish support for every formerly missing pixel. See the
[frozen controls](evidence/frozen-photographic-controls.json).

## Native comparison and grid correction

The baseline is the exact prior regular-grid mesh. Its written PLY must match the retained
hash. The candidate uses the filtered records with the same native maximum DSM, radius steps,
two-centimetre resolution, smoothing, and gap filling. Both meshes use four-centimetre regular
XY spacing and positive XY winding.

The first native attempt fails before texturing. Filtering changes the point extrema, which
shifts the DSM grid. The exact-transform guard rejects it. Its failed Job, Pod, and log remain.
The retry anchors the candidate DSM to the original bounds and dimensions with nearest-neighbor
GDAL warping. It preserves the exact-grid guard and original baseline mesh hash. Mesh building,
photographic controls, and retained outputs all use the aligned DSM. See the
[alignment receipt](evidence/native/outputs/grid-alignment.json).

Both cases use the same twenty original source images and camera definitions. Strict area
costs, Gaussian clamping, thread count, atlas limit, seam settings, renderer, and raster window
remain fixed. Renderer inpainting is zero. The same pinned ODM image processes both cases. This
is a bounded geometry comparison, not a full-scene trial.

The candidate gate requires complete native source labels and complete rendered alpha across
the window. Every smear region must stay below the unchanged one-percent threshold for mapping
above 10:1. Nearby alpha coverage cannot regress, and all frozen photographic controls must
pass. The baseline must still reproduce all three smear controls. A crop pass alone cannot
approve source position, the full scene, or publication.

## Native result

The baseline reproduces the prior failure exactly. Its unsupported count stays at 152,629, and
all three mapping fractions match the retained eleven-view result. The added context cameras do
not remove the fixed failure.

| Fixed window measure              | Baseline | Depth-filtered candidate |
| --------------------------------- | -------: | -----------------------: |
| Pixels without admitted labels    |  152,629 |                   98,410 |
| Native source-label coverage      |   93.53% |                   95.83% |
| Rendered alpha coverage           |   98.28% |                   98.95% |
| West mapping fraction above 10:1  |   10.28% |                    0.73% |
| East mapping fraction above 10:1  |   12.84% |                   11.91% |
| South mapping fraction above 10:1 |    9.82% |                    2.82% |

The candidate passes only the west mapping threshold. That region's alpha coverage falls to
98.79%, so it still cannot qualify as repaired. East and south retain mapping failures. All 80
photographic controls pass. Their median absolute height error remains 0.0094 metres. The
largest error regression is 0.0225 metres, below the frozen 0.03-metre limit.

The lower unsupported total hides a substantial exchange. Exactly 112,164 formerly missing
pixels receive labels, while 57,945 previously labelled pixels lose them. Another 40,465
original missing pixels remain unlabelled. These are exact mask intersections, not inferred
from total counts. A new label is not proof of a correct photographic correspondence. See the
[native comparison](evidence/native/outputs/comparison.json),
[mask transitions](evidence/label-mask-transition.json), and
[photographic results](evidence/native/outputs/photographic-control-result.json).

Visual inspection of the [candidate window](evidence/native/outputs/candidate/window.png)
confirms missing areas, displaced vegetation, and remaining stretching. The
[baseline window](evidence/native/outputs/baseline/window.png) remains alongside it. No repair
candidate is accepted.

## Selected source-depth check

A further check uses each pixel's actual selected native source camera. Among the 112,164 newly
labelled locations, 62,848 have no valid depth estimate in that camera. Another 49,316 have an
estimate. Only 15,394 agree within 0.10 metres, while 17,110 differ by more than one metre. The
median absolute difference among valid estimates is 0.562 metres.

These measurements use the candidate's actual input mesh and retained label vector. They share
the same nearest-depth-pixel and reconstruction limits as the earlier screen. Unknown depth
does not prove absent photographic support. Nevertheless, positive native labels and nearby
photographic controls do not establish support for these changed areas. See the
[selected-source depth receipt](evidence/selected-source-depth-proof.json).

## Execution and validation

The corrected Job completes at 09:21:50 PDT on October 16. Its UID is
`9c241e16-a2a2-42f2-a1f6-6d34e3e02a47`. Fetch and native containers both exit zero. All twenty
source proofs are retained. The original eleven source images match their prior full hashes.
The baseline mesh hash matches the prior native grid exactly. The collector retains all 21
artifacts with complete chunk lengths and file hashes. See the
[terminal proof](evidence/native-terminal-proof.json).

The corrected Job has a 2,400-second limit and no retry. It uses private eight-GiB temporary
storage. Native requests equal limits at one CPU and eight GiB. The fetch uses existing Secret
references for read-only source access. Native processing receives no AWS credentials or
service account token. No shared PVC mount or production setting change occurs.

Six depth-reader and projection controls pass. Ten controls exercise the actual point-filter
and candidate-gate expressions. Four controls exercise the actual collector's truncation and
corruption handling. Two host-GDAL controls check exact alignment on the actual baseline grid.
The first small alignment fixture exposed floating-point resolution rounding. The corrected
fixture uses the real 850-square grid and keeps the exact equality check. Actual native grid
identity and baseline mesh hashes also pass. Numerical controls do not qualify RGB repair.

Both operational packets receive separate Standards and Intent reviews without a blocker. Bash
syntax, ShellCheck, and API-server dry-runs pass without warnings. The new native helper sets
GDAL's Python exception policy explicitly. Native execution is required in addition to host
controls. Final lint, record, and review evidence appears in the
[validation record](evidence/validation.json). Exact scripts and frozen review packets appear
in the [source audit](evidence/source-audit.json).

Fresh checks preserve all 1,774 original source entries and the prior catalog, asset, and
product records. The scratch claim, original RGB processor, and shared daemon retain their UIDs
and complete specifications. See the
[preservation proof](evidence/source-catalog-preservation.json). No maintained runtime module
changes, so this slice does not rerun runtime unit tests.

## Next repair boundary

The depth filter improves some mapping but leaves the heightfield unqualified. Native module
inspection confirms that the pinned image also provides screened Poisson reconstruction from
normal-bearing points. No Poisson surface test runs in this slice. See the
[native mesh implementation](evidence/native-mesh-source.py.txt).

A 3D surface trial needs a verification method that handles overlapping surfaces. Its pixel
checks must identify the visible upper face, then bind that face to native labels and UV
mapping. Hidden faces cannot count as visible smear, and exposed lower faces cannot conceal an
unsupported upper surface. Verify that method against the retained grid and original failure
before evaluating a 3D candidate.

Keep the original failed output, source-position hold, and publication hold. A later candidate
must establish photographic support over the changed areas. Higher label coverage, depth
agreement, and nearby control tracks do not supply that proof alone. No result establishes that
new captures are necessary or that the existing captures suffice.
