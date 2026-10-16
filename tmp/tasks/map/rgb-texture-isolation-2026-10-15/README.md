# July 3 B-North RGB native texture isolation

The retained native texture mapping reproduces the visible smear. A bounded native comparison
holds geometry fixed and changes nadir mode. The completed replay selects a grazing source
view. Strict mode omits the face, so that treatment fails repair. Original outputs, source
images, camera reconstruction, and quality holds remain.

## Repeatable failure

The earlier [comparison](../rgb-texture-comparison-2026-10-15/README.md) fixes three smear
crops and nearby detail crops. The native OBJ and six exact-identity atlas headers now provide
a sharper diagnostic. Texture-to-horizontal mapping anisotropy exceeds 10:1 in all three smear
regions. Two detail controls have none above that threshold.

The local check fails twice in about 0.2 seconds. It detects high-anisotropy mappings over at
least 1% of each fixed smear crop. Their projected fractions are 14.47%, 8.27%, and 4.82%. The
[mapping overlay](evidence/mapping-stretch-overlay.png) shows those regions on the original
native window. This incident threshold detects the retained mapping symptom. It is not a
complete visual-quality or publication gate.

One triangle reproduces the west failure. Native OBJ face 32,613 corresponds to original PLY
face 87,298 with unchanged vertex order. Vertex coordinates agree within 0.5 micrometres. Its
texture mapping has 23.05:1 anisotropy and covers 2,663 pixels of the west crop. See the
[minimal case](evidence/minimal-face.json).

## Hypotheses and probes

The ranked hypotheses are hole filling, grazing-view selection, unsuitable mesh geometry, and
UV interpretation or rendering. Each probe keeps the original artifacts intact.

Seven native cameras place the whole suspect triangle inside their images. The closest UV shape
match is `DJI_20260703115913_0041_D_point42.JPG.tif`. Its edge-shape residual is 0.0000437
relative to the actual atlas triangle, with scale approximately one. This closely supports a
source-view projection rather than arbitrary hole filling. Shape agreement alone does not prove
the selected label.

The triangle's normal has a vertical component of 0.3063. The matching view is back-facing, and
all four independent interior rays meet intervening mesh geometry. Another camera,
`DJI_20260703115958_0062_D_point59.JPG.tif`, has a 2.97:1 projected mapping. It is
front-facing, and all four interior probes are unblocked. These probes use the unchanged full
native mesh. They do not replay native vertex-ray tests or photometric costs. See the
[camera comparison](evidence/camera-triangle-comparison.json) and
[visibility probes](evidence/camera-visibility.json).

The ODM 3.6.2 build pins mvs-texturing commit `c5a4d0c9a434553533c6e39d426e349fcfa5f48d`. Its
[visibility implementation](https://github.com/OpenDroneMap/mvs-texturing/blob/c5a4d0c9a434553533c6e39d426e349fcfa5f48d/libs/tex/calculate_data_costs.cpp)
skips backface and geometric-visibility checks for steep faces in nadir mode. The
[argument parser](https://github.com/OpenDroneMap/mvs-texturing/blob/c5a4d0c9a434553533c6e39d426e349fcfa5f48d/apps/texrecon/arguments.cpp)
also forces the area data term in this mode. Those branches explain a mechanism worth testing.
The completed replay below tests this mechanism against the native result.

The tagged score formula ranks the matching grazing view first among these seven cameras. Its
predicted score is 7,993, versus 7,029 for the unblocked 2.97:1 view. This excludes photometric
and smoothness effects, so it is not a selected-label receipt. Five independent
ray-intersection controls pass. The matching view's nearest intervening hit is 0.222 metres
before the target, well beyond the one-millimetre target tolerance.

## Bounded native comparison

Both cases use the original pinned ODM image, full 397,926-face mesh, and seven unchanged
camera definitions. The fetch reads eight existing S3 objects, totaling 334,897,436 bytes. Each
read checks its exact ETag and size, captures SHA-256, and checks its source identity again.
The source prefix remains unchanged.

The baseline enables nadir mode. The treatment disables it. Both explicitly use the area data
term, Gaussian clamping, no tone mapping, one thread, and the same atlas size. Geometry, camera
parameters, input images, hole filling, and seam settings remain fixed between cases.

The native analyzer requires the baseline to reproduce the suspect face's mapping above 10:1. A
missing, ambiguous, or geometrically changed treatment face cannot count as repair. A lower
condition number alone cannot qualify the raster, full scene, source position, or publication.
Other scene cameras are excluded, so this is a diagnostic subset rather than a full-scene
trial.

The Job has a 30-minute deadline and no automatic retry. Each native case has a ten-minute
limit. Requests equal limits under the cluster resource policy. The fetch receives existing
application S3 credential references. Native processing receives no AWS credentials or service
account token. Results use a new experiment and Pod UID directory on the existing diagnostic
claim. No original output is overwritten, and no catalog or S3 write is present.

The first Job fetched all inputs and mounted the claim, then stopped before texturing. This
texrecon build rejects `--help` with exit one. The corrected retry removes that wrapper call
and uses new names ending in `-r1`. The first Job, Pod, and diagnostic evidence remain.

## Validation and reviews

The local mapping failure repeats with unchanged controls. Five analyzer controls pass:
unchanged output, missing face, ambiguous face, changed geometry, and an isotropic numerical
control. The last case tests analyzer mechanics only. It is not a native repair result.

Bash syntax, ShellCheck, and corrected API-server dry-runs pass. Initial resource-ratio
warnings were repaired by matching requests and limits. The final admission also preserves the
existing application Python import path. Source hashes, claim UID and specification, and daemon
identity and specification are checked before creating the new resources.

### Standards

The independent review finds no blocker or documented violation in the frozen native payload or
corrected retry. It confirms isolated output, preserved source data, bounded resources, and
missing-face refusal.

### Intent

The independent review finds no blocker. The comparison isolates nadir mode within the selected
native diagnostic. The completed baseline and treatment evidence appears below. Full-scene and
publication holds remain open.

The [source audit](evidence/diagnostic-source-audit.json) retains exact scripts, frozen
payloads, and reviews. Executable tools remain outside repository `tmp/`, at
`/tmp/ihv-odm-rgb-texture-isolation-20261015/`. The earlier staged changes remain untouched. No
maintained runtime module changed. The completed native outcome and preservation checks appear
below. Further geometry work requires its own validation.

## Native result and remaining repair

The corrected Job completes at `2026-10-15T22:49:59Z`, or 15:49:59 PDT. Both containers exit
zero. The input mesh and NVM file pass their before-and-after hash checks. The baseline
reproduces the same face at 23.10:1 anisotropy. Its native label is four, which selects the
grazing `0041` camera. Strict mode assigns label zero and omits the face from textured output.
The analyzer rejects this as a repair. Native cost tables admit all seven source views in the
baseline and none in strict mode for this face. Thus the missing strict label precedes texture
generation and is not merely a changed atlas or renderer. The baseline's selected view also
rules out hole filling for this reproduced face. See the
[admission analysis](evidence/native-admission-analysis.json). See the
[native comparison](evidence/native-comparison.json) and
[label receipts](evidence/retry-native-label-analysis.json).

This controlled replay confirms that nadir-mode texture selection can produce the observed
mapping with fixed geometry. Turning that mode off does not establish usable source support.
The strict result exposes an untextured surface instead. Do not deploy a global setting change
or treat the missing face as improved visual quality.

A fresh read-only consumer hashes all 32 output files, totaling 274,425,510 bytes. The
[output inventory](evidence/native-output-inventory.json) records their exact identities. The
diagnostic claim and original RGB processor retain their UIDs and complete specifications.
Fresh reads preserve all 1,774 original source entries and the prior catalog, asset, and
product records. See the [preservation proof](evidence/final-source-catalog-preservation.json).
No source-position review or registration write occurred.

The event observer received a watch error before collecting terminal evidence. A fresh terminal
collection succeeds. The observer now retains error events and reconnects on an expired
resource version. This observation failure did not repeat or change native processing.

The per-face admission boundary is isolated. The follow-up below distinguishes strict
vertex-ray occlusion from source-image validity and photometric rejection. The parent visual
repair remains open.

## Strict admission follow-up

The independent vertex probe now uses the native ray direction and relative near tolerance. It
starts each ray at an original float32 mesh vertex and tests the full unchanged mesh. Every
front-facing camera has at least one blocked vertex ray. Camera `0062` has a blocker 0.859
metres from the second vertex, although its four earlier interior probes were clear. Camera
`0079` also has a blocked second vertex. All three vertex rays are blocked for `0088`. See the
[vertex probe](evidence/admission-vertex-rays.json). These numerical probes remain independent
of the native BVH implementation.

A second native case changes only `--skip_geometric_visibility_test` from the retained strict
case. All input objects, camera order, geometry, area costs, clamping, and other settings stay
fixed. Both independent review axes find no blocker. API-server dry-runs have no warnings. The
new Job completes with exit zero and unchanged mesh and NVM hashes.

The fixed face now has three native cost entries, for views one, five, and six. Those are
cameras `0079`, `0088`, and `0062`. Strict mode had none. The new label is six, selecting
`0088`. Thus geometric visibility rejects these views in the original strict case. Image
validity and photometric filtering do not explain their absence. The
[native admission receipt](evidence/admission-native-result.json) binds this conclusion to the
fixed face and seven-camera scene. Disabling occlusion admits blocked sources, so it cannot
qualify visual repair.

A 66-point geometric grid finds five points blocked from all three front-facing views. These
points cluster near the low vertex. This is a geometric diagnostic, without an image-validity
or photographic-accuracy claim. See the [grid probe](evidence/admission-interior-grid.json).

## Retained dense-cloud crop

The native meshing log records a two-centimetre DSM and a 200,000-vertex global mesh budget.
The original mesh has 3,608 vertices inside a fixed 17-by-17-metre rectangle around the failure
window. A bounded extraction reads the complete retained dense cloud and preserves each
selected point record unchanged. Its 93,652,138 original points total 2,622,260,157 bytes. The
crop contains 496,320 points and 13,897,251 bytes. Exact source ETag, length, full-stream
SHA-256, post-read identity, record count, and crop hash all pass. See the
[crop proof](evidence/admission-crop-proof.json).

The original cloud remains unchanged. The crop persists under a unique experiment and actual
Pod UID directory on the existing diagnostic claim. This crop prepares a bounded geometry
comparison. It does not establish that simplification caused the surface defect. Source
position, visual release, and full-scene qualification remain open.

## Native geometry and stage comparisons

Only three of 66 fixed-face sample locations have dense points within three centimetres. The
[cloud profile](evidence/admission-cloud-height-profile.json) retains wider-radius height
statistics. Missing nearby dense points do not prove that every source photograph lacks usable
image support. They limit what the point cloud alone can establish.

The local native budget comparison builds one smoothed, gap-filled two-centimetre DSM from the
unchanged crop. It holds that DSM and all other meshing settings fixed. The 3,600-vertex budget
produces 3,701 vertices and 7,199 faces. The 36,000-vertex budget produces 34,973 vertices and
66,552 faces. Both cases cover all 66 sample locations.

The coarse result has distinct surface heights at two sample locations, with up to 0.369 metres
between them. The fine result has one height at all 66 locations. The original full mesh has
multiple heights at nine locations, with up to 0.627 metres between them. Mean absolute height
error against the shared local DSM is 0.079 metres for the coarse result and 0.036 metres for
the fine result. These are DSM comparisons, not ground-accuracy measurements. The local crop
does not reproduce full-scene simplification. See the
[geometry analysis](evidence/geometry-geometry-analysis.json).

A second native comparison preserves both stages. The raw `dem2mesh` output already contains
the coarse result's overlapping surfaces. `ReconstructMesh` cleanup changes their spread
slightly but does not introduce them. The fine output has the same geometry before and after
cleanup. Both cleaned output hashes match the first budget comparison exactly. Thus skipping
cleanup cannot repair the observed folding mechanism. See the
[stage analysis](evidence/mesh-stages-stage-analysis.json).

The fine mesh still contains reversed XY winding elsewhere in the crop. Increasing the budget
alone does not establish a valid heightfield. The next bounded candidate preserves regular XY
positions and uses strict native source admission. Its control retains the original clipped
geometry and nadir texturing. This combines geometry and visibility changes for a repair test.
It is not a one-variable causal comparison.

The native DSM probe emits a GDAL future-warning about its unset Python exception policy. Its
process completes and produces retained outputs. The warning remains a separate native wrapper
follow-up. It is not reported as a warning-free runtime check.

## Readback and preservation

Two fresh readers on `node-2-3.sdsc.optiputer.net` encounter a CSI operation conflict after
successful native processing. A bounded read-only consumer on the current daemon's other node
retrieves the exact crop, cloud profile, and essential native receipts. The failed readers and
CSI events remain. No administrator operation or shared storage setting changes.

A large log export completes but returns no payload through the logs API. Direct exec stdout
retrieves the crop and verifies its hash. A full native atlas inventory exceeds the read
deadline. The narrower read retains seven essential receipts, totaling 3,798,952 bytes. It
preserves the exact input hashes, native costs, label vector, process exit, and completion. It
does not claim to hash every follow-up atlas file.

Fresh checks preserve all 1,774 source entries and the prior catalog, asset, and product
records. The diagnostic claim and original RGB processor retain their UIDs and complete
specifications. See the
[fresh preservation proof](evidence/admission-source-catalog-preservation.json).

## Heightfield repair candidate

The bounded candidate samples the retained DSM at regular four-centimetre XY spacing. It
preserves pixel-center coordinates and checks the actual float32 mesh coordinates during label
lookup. Every input triangle has positive XY winding. It uses strict native texturing. The
control clips the original mesh to the same local region and retains nadir texturing. Geometry
and visibility both change, so this is a repair candidate rather than a one-variable causal
test. Both cases use the same seven source cameras, area costs, clamping, and renderer. Color
seam leveling and renderer inpainting are disabled in both cases.

The original clipped control reproduces all three smear regions. Their high-anisotropy pixel
fractions are 14.32%, 7.99%, and 4.83%. Its fixed face has 23.11:1 anisotropy. The two nearby
detail controls remain clear. Thus this bounded native control retains the incident symptom.

The candidate fails. Its rendered window covers 96.21% of pixels, and native-admitted source
labels cover 91.05%. The source-label check finds 211,254 unsupported pixels. All three smear
regions remain above the unchanged one-percent mapping threshold. Their fractions are 11.89%,
12.84%, and 9.70%. Visual inspection also finds missing areas and fragmented texture. See the
[seven-view receipt](evidence/heightfield-seven-view/comparison.json) and
[candidate window](evidence/heightfield-seven-view/candidate/window.png).

Independent review catches two issues before launch. The corrected mesh uses DSM pixel centers.
The corrected gate requires complete candidate native alpha coverage across the entire window.
Non-regression against a blank baseline cannot pass. Five controls exercise the actual gate
expression, including equal blank renders, one alpha hole, and one unsupported source pixel.
The positive numerical control tests mechanics only. See the
[gate controls](evidence/heightfield-gate-controls.json).

The full 354-camera header scan identifies eleven views that can contain a regular-grid face in
the fixed window. Four were absent from the seven-camera subset. A follow-up holds geometry,
strict texturing, renderer settings, and acceptance gates fixed while adding those views. The
prior original-mesh control remains a retained historical control. It is not rerun as an
eleven-view control. See the
[frustum selection](evidence/heightfield-all-window-frustum-views.json).

## All possible local source views

Adding all eleven frustum-possible views improves coverage but still fails repair. Native
source labels cover 93.53% of the window, leaving 152,629 unsupported pixels. The actual render
covers 98.28%. All three smear regions remain above the fixed one-percent mapping threshold, at
10.28%, 12.59%, and 9.82%. Both nearby detail controls remain clear. The
[original eleven-view receipt](evidence/heightfield-eleven-view-original-receipt.json) comes
from the completed native process log. Native completion does not qualify this candidate.

The first combined artifact response is truncated before JSON completion. That observation
failure does not change the negative native result. The original completed Job and log remain.
A replay preserves the exact algorithm, inputs, and gates while changing the readback protocol.
It saves small metadata first, then verifies each four-megabyte binary chunk and each complete
file hash. It releases the bounded evidence wait only after verified local retention. Four
controls exercise complete output, truncated metadata, a truncated final chunk, and corruption
with unchanged length. Failed transfers cannot send the release marker. The validation record
captures the replay's actual output identities and comparison with the retained negative
result.

The chunked replay retains the
[eleven-view artifacts](evidence/heightfield-eleven-view/comparison.json) and reproduces the
first negative result exactly. Visual inspection of its
[window](evidence/heightfield-eleven-view/candidate/window.png) still finds holes and
fragmented texture. An independent angle and frustum screen finds no possible view for 34,234
unsupported pixels under the current surface model. Another 118,395 pixels have a geometrically
possible view and need image-validity and visibility probes. This screen does not replay native
admission. See the [classification](evidence/eleven-view-support-classification.json).

No candidate is accepted. Folds are one confirmed mesh defect, but removing them does not
supply complete strict source support or remove the fixed smear. The next repair step must
separate the remaining surface-model errors from conservative source admission. It must use
actual photographic support for the unsupported pixels. The current tests do not prove that new
captures are necessary or that existing captures are sufficient. Keep the original failure
case, source-position hold, and full-scene qualification gates.
