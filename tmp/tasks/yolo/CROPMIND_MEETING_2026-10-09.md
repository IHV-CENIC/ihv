# CropMind meeting briefing - October 9, 2026

For the expanded SOP evidence, tracking explanation, route calculations, and evaluation design,
see [the methodology dossier](CROPMIND_METHODOLOGY_2026-10-09.md).

Our best use of this meeting is to get an agreed capture protocol, inspect independent
validation, and define a small IHV comparison. CropMind's approach is closely aligned with our
row-video, aerial-imaging, telemetry, and map plans. The unanswered question is how well their
measurements transfer to our cameras, vineyard conditions, and decisions.

Prepared from public primary sources and current repository documents. No account trial,
upload, purchase, or external message was made. Public product descriptions are vendor claims;
a patent describes possible implementations, not deployed performance. This briefing does not
reconstruct the conversation earlier this week.

## Start here if meeting time is short

1. **Can you review an actual IHV Insta360 clip with us and prescribe the capture settings
   needed for reliable counts?** Identify acceptable source formats, projection, fruit-zone
   detail, camera placement, lighting, speed, and whether both canopy sides are required.
2. **Can you show forecasts made before harvest, with their issue dates, against independent
   harvest weights for each test block?** We want accuracy by forecast lead time, variety,
   site, and season, including failures and uncertainty.
3. **How do you distinguish unique visible fruit from inferred hidden fruit?** Explain repeated
   frames, opposite row sides, interrupted tracks, revisited rows, and missed vines.
4. **What is the minimum capture and ground-truth schedule that would let us test this at
   IHV?** Agree on growth-stage triggers, full-row versus sampled coverage, and measurements
   our field crew must collect.
5. **Can we jointly evaluate our existing imagery, then run a prospective 2027 pilot?** Leave
   with named owners, sample deliverables, acceptance criteria, and a follow-up date.

## What their public work already answers

| Our question                                           | Published answer                                                                                                                                                                                                                                                                                                                                     | Implication for IHV / remaining question                                                                                                                |
| ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Is ordinary row video a useful foundation?             | CropMind describes GoPro or smartphone capture along every row, automated extraction, and overnight processing. [Grow](https://cropmind.ca/grow)                                                                                                                                                                                                     | Strong overlap with I360 capture. Camera compatibility and effective detail still need a sample test.                                                   |
| What capture settings have they disclosed?             | Their whitepaper specifies Hero 11/12/13, 4K60, single/dual mounts at canopy height, 0.8–1.5 m row offset, and 5–15 km/h. [Whitepaper, p. 3](https://cropmind.ca/resources/whitepapers/ai-crop-estimation-specialty-crops.pdf)                                                                                                                       | Treat this as a proposed comparison protocol. It does not establish tolerances for fisheye, stitching, blur, glare, or IHV canopy density.              |
| How do they avoid counting the same object repeatedly? | The whitepaper names YOLOv8/v10, Mask R-CNN, and ByteTRACK, plus learned depth priors for hidden-mass inference. [Whitepaper, pp. 2–3](https://cropmind.ca/resources/whitepapers/ai-crop-estimation-specialty-crops.pdf)                                                                                                                             | Our semantic masks need a separate path to reviewed instances, temporal identity, and calibrated mass. Ask for tracking and occlusion error separately. |
| When does capture have the most value?                 | CropMind emphasizes the short flowering window before canopy closure; its fruit-set article describes a subsequent crop-load checkpoint. [Flowering](https://cropmind.ca/resources/articles/why-june-is-the-most-important-month-in-your-vineyard), [fruit set](https://cropmind.ca/resources/articles/fruit-set-insights-okanagan-sonoma-vineyards) | Schedule by observed stage in each block. A calendar-month recommendation is insufficient.                                                              |
| Does the approach extend beyond RGB?                   | Their patent describes geolocated lateral and overhead views, fused maps, object IDs, and stage-dependent models. [Patent](https://patents.google.com/patent/WO2025199659A1/en)                                                                                                                                                                      | Close architectural fit with our row imagery, aerial products, PostGIS, and retrieval plans. Ask which elements operate in the current product.         |
| What supports harvest timing?                          | Their article combines NDVI trends, GDD, and sugar modeling. [Harvest-window article](https://cropmind.ca/resources/articles/veraison-harvest-window-forecasting)                                                                                                                                                                                    | Compare against our weather/GDD series and measured fruit chemistry. Ask for errors in days and a definition of the target picking decision.            |
| Are all advertised stages equally mature?              | The grape page labels bud break live, shoot growth in progress, fruit set complete, and later phases satellite-led; ripening lists Brix input. [Wine grapes](https://cropmind.ca/crops/wine-grapes)                                                                                                                                                  | Ask for a live walkthrough for each desired function and for Pinot noir/Chardonnay specifically.                                                        |
| Can we integrate results into our own map?             | Their platform advertises REST APIs, scan-completion webhooks, and plant/yield/phenology feeds. [Platform](https://cropmind.ca/platform)                                                                                                                                                                                                             | Request an actual schema and sample export. A marketing page is not an integration contract.                                                            |

## The accuracy claim needs clarification

The whitepaper claims about 3% harvest error and describes 42 blocks covering more than 1,200
acres. Its displayed table summarizes four region/variety groups totaling 210 acres, with a
reported 2.38% mean absolute percentage error across those four summaries. It supplies no
forecast issue dates, independent split definition, or block-level error distribution.
[Whitepaper, pp. 3–4](https://cropmind.ca/resources/whitepapers/ai-crop-estimation-specialty-crops.pdf)

Our calculation from the table: `(785.4 − 777.5) / 777.5 × 100 = +1.02%` signed error for
pooled mass. That differs from the mean absolute error because over- and under-predictions can
cancel. Neither calculation establishes typical error for an individual block.

Useful, neutral questions:

- What is included in the larger trial population, and why is only a subset tabulated?
- Are these early forecasts, final preharvest estimates, or estimates updated using harvest
  information? Were predictions timestamped and frozen before outcomes became available?
- Were entire farms, seasons, and blocks excluded from fitting and calibration? How did you
  keep nearby frames of the same vine out of both training and evaluation?
- Can you provide per-block signed error, absolute error, worst cases, intervals, and the
  baseline available to the grower on the same forecast date?
- Can you provide held-out Sonoma Pinot noir and Chardonnay results, with canopy and trellis
  conditions comparable to ours?

An independent comparison is useful: Cornell researchers reported 4.9% average
**cluster-count** error across two seasons and two cultivars, using calibrated video before
bloom. Their setup used nighttime LED lighting, stabilized 240-fps smartphone video, and about
1.6 km/h travel. That is a different target and capture regime from CropMind's. It shows why we
should ask how performance changes with speed, lighting, foliage, and calibration, rather than
compare headline percentages directly.
[Original research](https://www.frontiersin.org/journals/agronomy/articles/10.3389/fagro.2021.648080/full)

## How this relates to our actual work

### Row vision: add identity and calibrated outcomes

Our [vision plan](../../../yolo/WORKFLOW_PLAN.md) proposes repeatable I360 capture, perspective
views, quality filtering, reviewed labels, and block/date holdouts. It is a roadmap, not
evidence that every stage is implemented. The [current task record](../../../yolo/TODO.md)
records dense SAM3 candidates and CVAT review infrastructure, but further label correction,
instance contracts, independent evaluation, and checkpoint promotion remain open.

The [YOLO technical trial](../../../yolo/README.md#run-yolo-from-cvat) had poor accuracy and is
blocked from reuse. Its same-capture split checked the technical path rather than transfer to
new field conditions. We should present ourselves as having useful infrastructure and source
data, with operational fruit counting still to validate.

Ask CropMind to review our label definitions and difficult examples. Can they contribute
expert-reviewed instances or error categories? How much local labeling and recalibration are
needed for a new camera, cultivar, stage, and canopy-management practice?

Sparse samples are useful for annotation. For counting, our proposed inference must preserve
enough contiguous video to track identity. Summing detections from sampled frames would not
give a unique-fruit count. Ask how they choose inference frame rate and recover after track
loss, and how they reconcile counts across both sides of a row.

### Capture effort: test the time estimate in a real block

CropMind's Grow page advertises roughly 30 minutes per block. Our archived
[field schedule](../../../GIS/_archive/Field%20Capture%20Schedule.md) estimates about 29.61
I360 minutes per acre, based on one trusted H4 walk. Its five-block sensor loop is about 12.82
recording hours; these are provisional planning figures, not a fresh field audit.

Different block sizes, vehicles, row coverage, and protocols could explain the difference.
Measure one shared route before changing the estate schedule: acreage, row length, both-side
coverage, usable footage, setup, travel, upload, and rework. Ask whether routine mowing or
spraying passes supply equivalent measurements and which stages require a dedicated pass.

Our previous bloom review found some 2026 stage thresholds in April/early May. The old reports
use weekly observations and sometimes combine H4/5, so they do not supply exact H5-only onset
dates. Bring the original reports and agree on stage definitions. Do not adopt the public
article's June timing as an IHV calendar rule. The archived
[May 7 field report](https://drive.google.com/file/d/1xXO3KfwvrvOEPIjBCSI0iZ9f5AR6phPc) is one
source to reconcile with their stage definitions.

### Telemetry: reconcile units, locations, and missing periods

We already have soil, matric, weather, and GDD assets documented in
[dashboard records](../../../sensors/dashboard/README.md). Our
[GDD contract](../../../sensors/thingsboard/gdd_daily_contract.py) applies a 10°C base but
exports Fahrenheit degree-days: `max(0, mean_C − 10) × 1.8`. Its tracked season is January 1
through September 30 in America/Los_Angeles. CropMind's grape table identifies a 10°C base
without a complete accumulation convention.

Ask for units, season origin, temperature aggregation, caps, station selection, timezone, and
missing-data policy. A base-temperature match alone does not make totals comparable. For
matched conventions, Fahrenheit degree-days are 1.8 times Celsius degree-days.

The [anonymous sensor API](../../../sensors/influxdb/public_api/README.md) documents stable
sensor aliases and approved measurements, while withholding coordinates and device identities.
GDD is a separate derived product. A research packet will therefore need an agreed block join,
units, depth, placement, quality flags, and a frozen historical interval. API existence does
not establish completeness or current availability; verify coverage before delivery.

Ask whether local soil/weather data improves forecasts compared with their standard inputs.
Propose an ablation comparison: imagery alone, imagery plus their usual weather/satellite
inputs, and imagery plus IHV telemetry. This would measure the added value of our sensors.

### Aerial imagery and 3D: measure the added value

Our [map sources](../../../map/ASSET_SOURCES.md) preserve source identity, capture dates, GIS
assignment, and modality. Our [orthomosaic rules](../../../map/ODM_QUALITY.md) exclude oblique
and mixed-view sets. Use only eligible, reviewed aerial products for raster comparisons; row
video can still support a separate proximal-vision experiment.

Ask which satellite products and resolutions they use, how they separate vine canopy from
inter-row vegetation and soil, and whether our higher-resolution M3M data improves results. Ask
whether hidden-fruit estimates use measured multi-view geometry or learned priors, and what
evidence would show added value from our 3D/splat work. Do not make reconstruction a
prerequisite unless the comparison demonstrates a benefit.

### Fruit quality and management: define the target

Our [background research](../../../mcp/IHV%20Background%20Research%20Overview.md) distinguishes
crop load, water status, canopy structure, disease, ripening chemistry, and eventual wine
quality. Use it as project context, not as a new verified literature review.

Ask which outputs are directly measured, inferred, or supplied by growers. For picking
recommendations, can they use our intended Brix/TA/pH targets for sparkling-wine blocks and
evaluate readiness separately from the actual logistics-driven pick date? What fruit-chemistry
samples are still required? Does a visible disease alert have scout/lab confirmation, and what
are the false-negative rates for each disease and severity?

For irrigation or spray guidance, ask for the decision model, required inputs, and evaluated
outcomes. Forecast accuracy alone would not establish that a recommended intervention improves
fruit quality or reduces disease. Keep insurance and carbon as secondary topics unless the team
identifies a concrete IHV use case.

## Data and documents to request

Request a compact follow-up packet with the following artifacts and a named owner:

| Priority | Artifact                            | What we need inside it                                                                                                                                                                                                                                |
| -------- | ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1        | Capture SOP and examples            | Accepted/rejected clips; camera and lens mode; resolution/fps; shutter/exposure; height and row distance; speed; both-side coverage; lighting/wind limits; minimum fruit detail; upload formats and GPS requirements.                                 |
| 1        | Validation dataset and protocol     | Anonymized block/season/variety IDs, acreage, capture dates/stages, forecast issue timestamps, model version, calibration inputs, predictions, intervals, independent weights, exclusions, and split membership. Include count truth where available. |
| 1        | Tracking and hidden-fruit audit     | Annotated sequences with stable object/vine IDs, observed versus inferred components, opposite-side reconciliation, track failures, missed vines, and count/weight errors by canopy density.                                                          |
| 1        | Sample IHV-compatible result export | CSV/JSON/GeoJSON or actual supported formats; block/row/vine IDs, geometry/CRS, timestamps, units, counts, forecast, uncertainty, quality flags, source references, and versioning.                                                                   |
| 2        | API and research terms              | Actual API specification, sandbox sample, webhooks/retries, bulk exports, pilot price/limits, data ownership, reuse for training, annotation access, publication rights, retention/deletion, and export after the pilot.                              |
| 2        | Model and feature status            | Functions available today for our varieties; required inputs; retraining/calibration effort; disease confusion matrices; forecast error versus lead time; regional-transfer evidence.                                                                 |

IHV can prepare a small representative packet after agreeing on scope: original I360 clips and
metadata, the same source's documented projections if needed, selected reviewed labels,
canonical physical-block boundaries, eligible M3M products, time-aligned telemetry, stage
observations, management logs, chemistry samples, and harvest tickets where available.
Inventory first; do not assume every listed ground-truth field already exists.

## Proposed pilot and meeting outcome

**October 2026: retrospective feasibility.** Start with P, where our task record documents July
I360 sources, and one contrasting block chosen with the field team. Let CropMind grade existing
footage, return inspectable measurements, and identify which dates can support a forecast test.
Withhold evaluation outcomes during calibration and record every input provided. If imagery
misses the needed stage, use it for compatibility testing and mark the forecast comparison
unavailable.

**Next suitable capture: paired protocol comparison.** Record the same vines with I360 and
their prescribed camera setup as close in time as possible. Independently count sampled vines,
record occlusion/lighting and crew effort, and compare repeatability and unique-object counts.
A current-season capture only tests the stage actually present.

**2027: prospective forecast evaluation.** Capture at agreed observed stages, freeze forecasts
before decisions/outcomes, retain management changes, and compare with independent harvest
weights and the grower's contemporaneous baseline. H5 is a candidate for the new sensor
experiment based on our prior plan; confirm installation and the second block before fixing the
study. The earlier H5/M/Q/O shortlist is planning history, not proof of deployed sensors.

Agree on thresholds before inspecting results. Evaluate per-block absolute and signed yield
error, forecast lead time, interval coverage, count error, missed vines, repeat-scan agreement,
usable coverage, and crew hours. A retrospective success is a reason to proceed, while a
prospective season establishes performance under the intended workflow.

Leave today's meeting with one capture SOP, one sample data contract, one validation packet
owner, selected pilot blocks/stages, agreed success measures, and a follow-up date.
