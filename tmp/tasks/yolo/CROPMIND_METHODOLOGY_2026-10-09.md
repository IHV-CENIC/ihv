# CropMind methodology and SOP evidence - October 9, 2026

CropMind has published a capture recipe, a high-level vision architecture, an onboarding
roadmap, and descriptions of forecast and prescription products. I did not locate a complete
operator SOP, annotation manual, trained-model configuration, satellite processing recipe, or
modality-ablation study. This document distinguishes company disclosures, independently
documented algorithms, our calculations, and proposed IHV evaluation procedures.

Use this with the [meeting briefing](CROPMIND_MEETING_2026-10-09.md). The proposals below are
questions and experiments for agreement with CropMind, not descriptions of their unpublished
implementation. No field data was uploaded or external messages sent.

## 1. Published capture and onboarding details

The yield
[whitepaper, pp. 2–3](https://cropmind.ca/resources/whitepapers/ai-crop-estimation-specialty-crops.pdf)
gives this recipe:

| Field        | Disclosed value                                                     |
| ------------ | ------------------------------------------------------------------- |
| Camera       | GoPro Hero 11/12/13                                                 |
| Recording    | 4K, 60 fps                                                          |
| Mount        | One or two sides; tractor, utility vehicle, or mower; canopy height |
| Row offset   | 0.8–1.5 m                                                           |
| Travel speed | 5–15 km/h                                                           |

CropMind's [Grow page](https://cropmind.ca/grow) describes recording every row, using a
smartphone or GoPro, with extraction handled by the service, approximately 30 minutes per
block, and overnight processing. Its [homepage](https://cropmind.ca/) identifies H.265 upload.
The [pricing FAQ](https://cropmind.ca/pricing) permits Hero 9+ or modern smartphones for bud
walks. Supported upload hardware and the equipment underlying a validation claim may differ.

A separate
[onboarding whitepaper, p. 6](https://cropmind.ca/resources/whitepapers/cost-of-reactive-farming.pdf)
provides a generic 90-day sequence: mount standardized cameras and establish RTK-GPS block
shapefiles in days 1–15; capture an early baseline in days 16–45; execute variable-rate
prescriptions in days 46–75; use fruit-set/veraison scans to calibrate counts and align harvest
planning in days 76–90. It also proposes collecting imagery during routine tractor work.

This is an enterprise roadmap, not a camera settings sheet. Biological stages need their own
timing; joining a service does not put a block at bud break on a particular onboarding day.

### What the actual SOP still needs to specify

Request a versioned document with an owner, revision date, and allowed/rejected examples:

- Camera models, firmware, lens/FOV, stabilization, distortion correction, resolution and
  codec, bit rate, and whether original camera files are required.
- Shutter/exposure/ISO rules, acceptable lighting and wind, glare/shadow limits, and minimum
  object detail. Obtain quantitative blur and rejection thresholds.
- Measured camera height, lateral offset, pitch/yaw, view direction, fruit-zone targeting, and
  mounting repeatability. Clarify whether offset means camera-to-canopy or camera-to-row
  center, and whether a single mount captures one side or uses a repeating route.
- Required row/side coverage, distance/overlap between analyzed frames, handling of turns,
  pauses, reversal, duplicate traversals, and visible gaps or missing vines.
- GPS precision, timestamp synchronization, camera/GPS positional offset, row/vine reference
  assignment, and use of RTK versus ordinary GNSS for each output.
- File limits, clock/timezone conventions, upload resumption, integrity checks, completion
  reporting, rejected-segment feedback, and criteria for rescanning.
- Per-stage capture cadence and whether pruning, shoot thinning, leaf removal, spraying, or
  harvest creates a new baseline.

The homepage's simple no-calibration message and the roadmap's calibration phase need a
definition: hardware calibration, georeferencing, training, count correction, and biological
mass calibration are different tasks.

### Why Insta360 compatibility needs a real test

Recording resolution alone does not determine pixels on a bud. A 360 image distributes pixels
around the sphere; projecting it to a large rectilinear image cannot create missing detail. Ask
them to inspect the native and proposed projected representations of the same IHV source.

For a rectilinear ideal camera, an approximate planning relationship is:

`object pixels = horizontal pixels × object width / (2 × distance × tan(horizontal FOV / 2))`

For example, at 3840 horizontal pixels, a 90° field of view, and 1 m distance, a 2 mm object
occupies about 3.8 pixels and a 5 mm object about 9.6 pixels. This is our geometric
illustration, not a CropMind minimum or an acceptance result. Blur, focus, compression,
occlusion, and projection reduce usable detail further.

The best compatibility artifact is a small set of original files, their exact metadata,
representative difficult sections, and agreed expert counts from the same vines. Obtain a
written verdict on which stages and targets those files support.

## 2. What is known about detection, tracking, and hidden fruit

The yield whitepaper names YOLOv8/v10, Mask R-CNN, multi-scale features, and ByteTRACK. It
describes hidden mass inferred from visible berry area and learned canopy-depth priors, with
GDD/variety modeling downstream. It does not publish weights, inference settings, annotation
rules, or measured-geometry validation.
[Technical source](https://cropmind.ca/resources/whitepapers/ai-crop-estimation-specialty-crops.pdf)

The [patent](https://patents.google.com/patent/WO2025199659A1/en), paragraphs 0087–0097,
describes geolocated lateral/overhead fusion, object IDs, possible 3D maps, optional radar, and
contextual models. Those alternatives do not establish the deployed hidden-fruit method.

### What ByteTRACK explains, and what it does not

The upstream [ByteTRACK paper](https://arxiv.org/abs/2110.06864) describes associating lower
confidence detections with existing trajectories to retain partially occluded objects. The
[reference tracker](https://github.com/FoundationVision/ByteTrack/blob/main/yolox/tracker/byte_tracker.py)
predicts positions, matches higher-confidence detections, performs a second lower-confidence
matching step, and retains lost tracks for a finite buffer. It can reactivate a lost track
without changing its ID. The
[motion model](https://github.com/FoundationVision/ByteTrack/blob/main/yolox/tracker/kalman_filter.py)
is a constant-velocity Kalman model for image-space boxes. CropMind's modifications and
parameters are undisclosed.

Inference: a short-lived image-space track ID is not automatically a persistent vine/cluster
identity across cameras, opposite sides, a later pass, or another date. Counting needs a
separate rule for accepting one physical object once.

Ask for effective inference fps; detector resize/tile settings; score/matching thresholds;
lost-track duration in seconds; minimum observations per accepted object; count event logic;
fragmented-track merging; camera-motion handling; and boundary behavior when video is split.
Request a trace showing an occluded cluster, its loss/reappearance, and the resulting count.

### Contiguous video versus sparse annotation frames

Our [workflow plan](../../../yolo/WORKFLOW_PLAN.md) proposes one-second or 0.5–1 m samples for
manageable annotation. Those are planning suggestions, not a validated counting cadence.
Preserve the original continuous source so inference can use a denser sequence if required.

Our calculation: distance between analyzed frames is `speed / inference fps`.

| Travel speed | At 60 fps | At 30 fps | At 10 fps | At 1 fps |
| ------------ | --------: | --------: | --------: | -------: |
| 5 km/h       |    2.3 cm |    4.6 cm |   13.9 cm |   1.39 m |
| 15 km/h      |    6.9 cm |   13.9 cm |   41.7 cm |   4.17 m |

These values do not identify the best rate. They explain why an annotation sampling policy must
not silently become a tracking policy. Recording at 60 fps also does not prove inference uses
all 60 frames.

At 15 km/h, the camera travels about 4.2 mm during a 1/1000-second exposure. That is not a
prescribed shutter speed; it demonstrates why the small-object target, lens geometry, and speed
must jointly determine the exposure test.

### Across sides and repeated passes

Suppose side A shows 40 clusters and side B shows 35. If 20 physical clusters occur in both
views, the unique visible total is 55. Without matching evidence, the union could be anywhere
from 40 to 75. Hidden-cluster inference is another quantity beyond that union.

Ask whether they use one standardized side plus correction, cross-view geometric association,
appearance matching, or independently calibrated per-side estimates. Request separate fields
for observations, local tracks, persistent physical IDs, side, count inclusion, and inferred
mass. Test repeated views, motion reversals, row revisits, stopped vehicles, and file
boundaries.

### Hidden mass: insist on a physical reference

Learned priors predict what similar canopies usually conceal; measured reconstruction derives
geometry from the particular capture. Neither phrase alone proves mass accuracy.

Proposed test: for a stratified set of identified vines, compare visible-only count,
deduplicated multi-view count, corrected total, and weighed harvest. Separate errors in missed
objects, duplicate objects, cluster size/weight, and hidden-mass correction. Include
dense/sparse canopies, green/dark fruit, shaded/sunlit sides, and management changes. Ask which
physical references they actually used: inspected vines, defoliation, harvested cluster counts,
destructive weights, depth sensors, or another method.

## 3. Labels, expertise, and local recalibration

A related academic study,
[Pattern Recognition in Apple Orchards During Dormancy and Bud Development](https://par.nsf.gov/servlets/purl/10611611),
printed pp. 9–15 in the proceedings, acknowledges CropMind video. It uses RGB/depth capture,
row-distance thresholds to isolate foreground trees, point-cloud filtering, and YOLOv4 boxes.
Tree identity starts with a human label and continues through row/column assignment,
trunk-region focus, and box position/dimension comparisons as trees enter/leave the frame.
Results are qualitative; numerical accuracy and independent splits are not supplied.
Multispectral/LiDAR are future directions. This is connected orchard research, not evidence of
the production vineyard algorithm or berry identity across opposite sides.

I did not find CropMind's complete annotation schema, required local label count, annotation
agreement results, or a transfer-learning recipe for a new camera/cultivar. These should be
requested rather than supplied as guessed numeric requirements.

For IHV, ask them to review a proposed label manual before annotating more images:

| Topic                     | Rule we need to agree on                                                                                                     |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Countable unit            | Bud, fruitful shoot, inflorescence, cluster, individual berry, vine, or another unit; separate visible and inferred targets. |
| Partially visible objects | Visible-only mask/box versus full inferred extent; occlusion fraction and uncertain identity.                                |
| Touching clusters         | When to separate instances; when a merged object remains ambiguous.                                                          |
| Small/damaged objects     | Minimum resolvable size; shriveled, diseased, aborted, or thinned fruit; avoid forcing uncertain labels.                     |
| Background and confusers  | Trellis, trunk, irrigation fittings, foliage, neighboring rows, glare, and irrelevant fruit.                                 |
| Disease                   | Symptom observation versus expert diagnosis; disease, severity, affected organ, and confirmation provenance.                 |
| Identity                  | Clip track ID, physical instance/vine ID, row/side, and how identity survives interruptions.                                 |
| Review                    | Annotator role, expert adjudication, uncertain/ignored areas, corrections, and agreement metrics.                            |

Our semantic masks are not automatically countable instances. A connected group of cluster
pixels may contain multiple physical clusters; a partially occluded cluster may split into
multiple mask components. Preserve this distinction when exchanging labels.

Separate four forms of adaptation: camera/projection calibration; detector adaptation;
tracking/identity tuning; and count-to-harvest-mass calibration. A successful change to one
does not establish the others.

Proposed local-label strategy: build a small, diverse expert-reviewed pilot; keep complete
vines/rows/dates out of fitting; evaluate the unadapted model first; add labels in batches;
plot held-out error against expert labeling effort; stop only when the agreed target is met.
Use complete short sequences for tracking truth and diverse stills for instance truth. Do not
use neighboring video frames to inflate the apparent independent sample size.

## 4. Capture time: compare route distance and coverage

The archived [IHV schedule](../../../GIS/_archive/Field%20Capture%20Schedule.md) uses H4's
1.8-mile route, 25 minutes/mile, 45 minutes, and 1.52 acres. That is about 3.86 km/h and 29.61
minutes per acre. Other block times are extrapolations from that one calibration; H5 partial
clips are explicitly excluded as calibration observations.

The following is our speed-only calculation for the same estimated routes. It assumes no extra
turns, waits, terrain restrictions, or rework, and does not establish usable footage at the
higher speed:

| Route                  | Archived I360 minutes | Implied route km | At 5 km/h, minutes | At 15 km/h, minutes |
| ---------------------- | --------------------: | ---------------: | -----------------: | ------------------: |
| H4                     |                  45.0 |             2.90 |               34.8 |                11.6 |
| P                      |                 142.7 |             9.19 |              110.2 |                36.7 |
| H5                     |                 216.1 |            13.91 |              166.9 |                55.6 |
| Five-block sensor loop |       769.3 / 12.82 h |            49.52 |     594.3 / 9.91 h |      198.1 / 3.30 h |

Thus the advertised 30-minute block cannot be assumed for each IHV block with identical
coverage. Ask which acreage, row spacing/length, number of traversals, vehicle, and accounting
boundary produced that claim. A dual-side rig may see two neighboring faces but does not
automatically resolve cross-side duplicate counts.

Measure crew time, route distance, unique vines with acceptable coverage, valid fruit-zone
detail, setup, turns, upload, inference wait, review, and rescans on one shared block. Report
both minutes per acre and minutes per usable vine/row length. A routine tractor pass may save
incremental crew effort only when its stage, route, view, and image quality qualify.

## 5. Satellite/multispectral inputs and canopy separation

The [grape product page](https://cropmind.ca/crops/wine-grapes) describes satellite NDVI/NDMI,
satellite-led veraison analysis, and satellite/weather/Brix inputs during ripening. A
[CropMind recruiting post](https://ca.linkedin.com/jobs/view/backend-devops-engineer-gcp-terraform-failover-dr-at-cropmind-inc-techstars-25-4326874164)
explicitly lists drone/multispectral ingestion for Quebec pilots. This establishes an intended
pilot modality, not production M3M acceptance or measured improvement.

I did not find their satellite provider, native resolution, bands, correction process, cloud
policy, canopy mask, or co-registration tolerances. Do not assume Sentinel-2 or another
particular source.

Questions for their geospatial/ML lead:

- Which spacecraft/product, bands, spatial resolution, acquisition times, and usable revisit
  frequency feed each prediction? Distinguish scheduled downloads from cloud-free observations.
- Are indices based on surface reflectance? What atmospheric, shadow, illumination, and
  radiometric corrections are applied? What fills missing periods?
- How are physical block polygons, row orientation, edge buffers, missing vines, headlands,
  inter-row cover, and soil handled? Is canopy separation learned, geometric, or absent?
- What spatial unit gets an index: pixel, canopy polygon, row segment, or whole block? How are
  mixed pixels and uncertainty propagated into a plant-level output?
- Which inputs actually influenced the displayed forecast or disease decision? Return a
  provenance record with product ID, acquisition date, processing version, and quality flags.

Reference comparison only: Sentinel-2's bands have 10/20/60 m native resolutions according to
[ESA](https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-2/Facts_and_figures).
A 10 m pixel covers 100 m² and can contain several canopy/inter-row features; resampling it to
a fine output grid cannot supply the original missing spatial detail. CropMind's provider
remains unknown.

Our M3M can supply RGB plus green/red/red-edge/NIR imagery, as described by
[DJI](https://ag.dji.com/mavic-3-m/faq). Its actual ground resolution depends on the flight. It
has no dedicated SWIR band, so it cannot directly duplicate an NIR/SWIR NDMI product. Check
their precise index definition before promising interchangeable features.

Proposed comparison: derive reviewed canopy-only features and whole-block features from the
same eligible IHV flight, compare each with their normal satellite input at compatible dates,
and evaluate on the same withheld targets. Verify reflectance and inter-band alignment first; a
sharp map display alone is insufficient. Keep each capture date separate and record offsets
between field measurements and aerial/satellite acquisition.

## 6. Observed, inferred, and grower-supplied outputs

Use this as a requested output contract, not a claim that CropMind already exports these
fields:

| Quantity                            | Evidence category to request                                                         |
| ----------------------------------- | ------------------------------------------------------------------------------------ |
| Visible cluster/bud/berry detection | Image evidence, reviewed object definition, confidence, and source frame.            |
| Unique visible objects              | Tracking and cross-view identity evidence; correction/audit history.                 |
| Hidden count/mass                   | Inference model, training/reference population, uncertainty, and calibration.        |
| Harvest yield                       | Forecast issue date, conversion model, management assumptions, projected weight.     |
| Brix/TA/pH                          | Distinguish laboratory/field observations, user input, and modeled values.           |
| Readiness date                      | Target chemistry/quality definition, prediction interval, issue time.                |
| Actual pick date                    | Operational outcome with logistics, weather, and winemaker decisions recorded.       |
| Disease                             | Visual symptom score, confirmed diagnosis, or weather-based risk; organ/denominator. |
| Irrigation/spray action             | Prescribed action, decision rationale, reviewed approval, and executed amount.       |

The
[harvest article](https://cropmind.ca/resources/articles/veraison-harvest-window-forecasting)
discusses NDVI/GDD/sugar models but does not provide their equations, local chemistry sampling
requirements, or an independent sparkling-wine readiness test.

For IHV, agree on winemaker-defined Brix, TA, pH, desired style, and quality constraints for
each block. Ask whether these targets are configurable and what must be measured versus
estimated. Specify berry sampling locations, representation of row sides/vigor zones, sample
method, laboratory units/methods, timestamps, and sampling cadence.

Evaluate two targets separately: when the agreed readiness criteria were met and when the block
was actually picked. Logistics may shift the latter. Report prediction error in days,
target-specific chemistry error, and interval coverage by forecast lead time. Do not use a
later chemistry result or actual pick date as an input to an earlier scored forecast.

## 7. Disease and spray methodology

The [prescription page](https://cropmind.ca/prescriptions) describes disease scores, NDVI, and
weather generating high/medium/skip row segments. The grower edits and approves a map;
prescriptions are exported to equipment and application records return. It advertises
ISOXML/John Deere, Trimble shapefiles, PDF, and beta DJI Agras KML, plus 30–47% reductions. No
underlying disease confusion matrix or controlled intervention outcome is supplied.

Request the denominator for disease percentage: infected berries, leaves, vines, pixels,
visible organs, or a calibrated risk score. Ask how negative-but-unobserved organs, foliage
occlusion, mild disease, lookalike symptoms, and missing imagery are represented.

For each disease and severity, request sensitivity/false-negative rate, specificity, precision,
sample sizes, confidence intervals, and diagnostic reference. Include true-negative controls.
Ask whether confirmation was by expert visual inspection, lab assay, or another method, and
whether testers were blinded to predictions. An alert before a scout visits is different from
detecting infection before symptoms exist.

For the prescription model, request features, decision thresholds, weather horizon, treatment
history, residual protection, action limits, unavailable-input handling, and the basis for each
skip zone. No public table of example scores establishes those rules.

Evaluate operational results with comparable treated/control groups or another agreed design:
executed volume and active ingredient, treated area, passes, subsequent disease, yield, fruit
chemistry, and crew/equipment effort. Normalizing by weather, starting severity, and
product/pass history matters. Reducing spray liquid volume is not automatically the same as
reducing chemical dose, disease incidence, or total cost.

Their displayed prescription example has three skip rows although its caption states four. Ask
for the underlying area/dose-weighted application log and denominator behind savings, rather
than treating the illustration as validation data.

## 8. Irrigation methodology

The grape page advertises a fruit-set irrigation recommendation, but I did not find a published
dose/timing equation, water-balance specification, soil-probe integration protocol, or
irrigation intervention trial.

Ask whether the output is a stress alert, estimated requirement, scheduling recommendation, or
executable irrigation dose. What plant/soil/weather/ET, rainfall, application-efficiency,
root-zone, variety, growth-stage, water-allocation, and management inputs are mandatory? Which
are measured, defaults, or inferred from imagery? What happens when local observations
contradict the imagery or inputs are missing?

Proposed evaluation: compare the recommendation with recorded application, appropriate
independent vine/soil observations agreed with the field team, yield, and chemistry. Match
zones by baseline condition and record interventions. A yield forecast alone cannot validate
the effect of an irrigation action.

## 9. What a fair modality comparison would look like

I did not find a CropMind study that isolates each modality's added predictive value. Ask for
existing ablations first. If none are available, propose the following nested comparisons:

| Configuration | Inputs                                                                       |
| ------------- | ---------------------------------------------------------------------------- |
| A             | Row imagery plus identical necessary static block/variety metadata.          |
| B             | A plus their standard weather/GDD inputs.                                    |
| C             | B plus their normal satellite features.                                      |
| D             | C plus IHV soil/matric/local weather telemetry.                              |
| E             | C plus reviewed M3M canopy/spectral features.                                |
| F             | C plus both telemetry and M3M; optional measured 3D as a separate later arm. |

Ablations must use the same independent target cases and prediction dates. Fit each model using
the same training partitions and comparable tuning effort. Keep entire blocks/seasons or
complete independent vineyard units out of fitting; adjacent frames are not independent tests.
Holdout scale must match the transfer claim.

Publish performance for every arm, not just the winner: per-block signed/absolute yield error,
chemistry/readiness error where applicable, uncertainty coverage, count error, missing-input
failure rate, and added collection cost. Estimate improvement uncertainty at the independent
block/season level; hundreds of correlated frames do not create hundreds of independent harvest
outcomes.

Use only data available when the forecast is issued. Retain source time versus receipt time,
missingness, actual stage, sensor depth/placement/units, and management interventions. Future
observed weather, postforecast pruning/thinning, and later chemistry cannot leak into an early
forecast. Weather forecasts may be used only if preserved as the forecast available then.

Reconcile our [GDD implementation](../../../sensors/thingsboard/gdd_daily_contract.py): base
10°C, Fahrenheit degree-day output, January 1–September 30, America/Los_Angeles. Ask for
CropMind's full convention before exchanging cumulative values. Sensor data should include
block joins and source-quality flags; an API's existence does not prove a complete study
window.

## 10. Concrete packet to request from CropMind

Request one versioned capture SOP; annotation/identity manual with hard examples; original
accepted/rejected clips; stage-specific production-capability matrix; effective inference
configuration and a track-loss example; and one anonymized chain from video to physical
reference to frozen forecast to harvest outcome.

Request satellite product/processing metadata; actual disease validation records; irrigation
and spray decision-model documentation; executed application logs and control outcomes;
configurable chemistry targets and sample protocol; modality-ablation results; and actual
CSV/JSON/geospatial export/API schemas with research rights.

The public yield validation still has an important limitation: the stated trial population is
larger than the displayed summaries, and prediction lead times and independent splits are
unspecified. The
[earlier briefing](CROPMIND_MEETING_2026-10-09.md#the-accuracy-claim-needs-clarification)
records the arithmetic. Ask for block-level records, exclusions, timestamps, units, and
intervals rather than another aggregate headline.

The most useful demonstration would process a difficult IHV clip live, explain every
correction, and export enough evidence for us to independently inspect coverage, identity,
inferred components, and the resulting forecast.
