# IHV-CENIC Precision Viticulture Application

**[Open the map webapp](https://map-ihv-cenic.nrp-nautilus.io/)** ·
[Field workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture) (sign-in required). See
[WEBAPP.md](WEBAPP.md) for current features and access details.

## Target User

Primary users are vineyard operators and field managers, including viticulturists, agronomists,
and operations staff.

These users:

- Work across multiple vineyard blocks and sites.
- Regularly move between field inspection and office-based analysis.
- Rely on both visual cues, such as imagery, and measured data, such as sensors.
- Need to make localized, time-sensitive decisions around irrigation, disease response,
  harvesting, and similar workflows.

They are not GIS specialists. They need intuitive, map-based tools that surface insight without
requiring technical workflows.

## Core User Needs

At a high level, the system should help users answer:

- What is happening?
- Where is it happening?
- How has it changed over time?
- What should I do about it?

## What the App Should Provide

### 1. A Unified Vineyard Map

A single, interactive map interface should show:

- Vineyard blocks, including boundaries, names, and groupings.
- Sensor locations.
- Available imagery, including RGB, NDVI, drone, satellite, 360, and 3D assets.
- User-created notes and observations.

This map is the primary workspace, not just a visualization.

### 2. Time-Aware Exploration

Users can:

- Move through time using a simple control.
- See imagery update, such as NDVI over the season.
- View historical sensor trends.
- Understand how conditions evolve.

This supports:

- Spotting stress patterns.
- Comparing seasons.
- Tracking interventions.

### 3. Layered Data Views

Users can toggle and combine:

- RGB imagery for visual inspection.
- NDVI for vegetation health.
- GIS layers for blocks, soil zones, and irrigation.
- Sensor overlays for soil moisture, temperature, and similar readings.

The goal is visual and quantitative context together.

### 4. Sensor Interaction in Context

Users can:

- Click a sensor on the map.
- View current readings.
- Open time-series charts.
- Compare across time windows.

This helps translate raw data into actionable understanding:

- Is this block under-irrigated?
- Did yesterday's heat spike impact this area?

### 5. Field-Level and Block-Level Understanding

The system should support multiple spatial scales:

- Point level: individual vine, sensor, or observation.
- Block level: vineyard block.
- Multi-block level: grouped analysis.
- Global level: whole vineyard or operation.

Users should be able to:

- Zoom and drill down.
- Aggregate and compare.

### 6. Notes and Observations

Users need to capture field knowledge, not just consume data.

#### Point-Based Notes

Point-based notes are attached to a specific location.

Examples:

- "Signs of mildew here."
- "Broken irrigation line."

They can include:

- Photos.
- Videos.
- Text.
- Timestamps.

#### Area-Based Notes

Area-based notes apply to a drawn or selected block or region.

They can apply to:

- A single block.
- Multiple blocks.
- A custom polygon.

Examples:

- "Block A showing uneven growth."
- "Test irrigation change across these rows."

#### Global Notes

Global notes are not tied to a location and capture operational context.

Examples:

- "Heatwave week."
- "Fertilizer applied across site."

All notes should be:

- Time-aware.
- Searchable.
- Visible on the map.

### 7. Decision Support, Not Automation

The system does not need to prescribe actions, but it should:

- Surface relevant data clearly.
- Enable comparison across time and space.
- Make anomalies visible.
- Combine imagery, sensors, and notes.

This lets users make decisions such as:

- Adjust irrigation.
- Prioritize scouting.
- Identify disease risk zones.
- Plan harvest timing.

## Desired User Experience

From the user's perspective, the app should feel like:

> A living map of my vineyard that shows me what's happening, lets me explore it over time, and
> helps me capture what I see in the field.

A typical flow:

1. Open the map.
2. Navigate to a block.
3. Scrub time to a recent date.
4. View NDVI and sensor overlays.
5. Notice an anomaly.
6. Click a sensor.
7. Inspect readings.
8. Switch to RGB imagery.
9. Confirm the visual issue.
10. Drop a note with a photo.
11. Revisit later or share with the team.

## Key Experience Principles

- **Map-first:** Everything starts from location.
- **Time is always present:** Past and present are easy to compare.
- **Data is contextual:** Sensors, imagery, and notes reinforce each other.
- **Field-friendly:** The interface is fast, simple, and usable on mobile or tablet.
- **User-generated data matters:** Notes and observations are first-class, not an afterthought.

## Bottom Line

The system should function as a spatiotemporal workspace for vineyard management, combining
imagery, sensors, and human observations to support precision viticulture decisions.

## Current Collected Assets

The plan should start from the data already being captured and organized, not from a blank
future-state system.

Map-specific source and schema notes:

- [ASSET_SOURCES.md](ASSET_SOURCES.md)
- [SCHEMA.md](SCHEMA.md)

### Field and GIS Reference Data

- Typed physical blocks and UgCS route boundaries in live `gis.map_catalog_boundaries` PostGIS
  rows; only `vineyard_block` rows are block assignments.
- Sensor serial number and deployment references in `gis/data/IHV Sensors.csv`.
- QGIS project files for inspecting block polygons, vineyard boundaries, and sensor locations.

### Insta360 Row Video

- Insta360 I360 row-drive video captures, including `.insv` files and duplicate or exported
  video formats where present.
- Embedded capture metadata in `metadata/I360_EMBEDDED.csv`.
- Vendor SDK archives in `metadata/` for future metadata extraction or calibration work.
- Existing sorter support for canonical I360 video sets and GPS/block assignment.

### iPhone Captures

- iPhone videos, stills, and explicit time-lapse exports are map-visible RGB captures.
- `ingestion` normalizes folders such as `iphone16` to the stable `iphone` source and keeps
  `timelapse` as a modality for explicitly labelled time-lapse videos.

### Sony A7CR Captures

- Sony A7CR `.ARW` and `.HIF` stills are map-visible RGB captures under the normalized `a7cr`
  source.
- Matching filename stems remain bundled, and embedded camera time/GPS metadata drives the same
  single-field source/day/block grouping policy used by iPhone and glasses media.

### Drone Video, RGB Imagery, and Multispectral Imagery

- Drone video and still imagery from field flights.
- Multispectral drone captures, including products that can become NDVI or other vegetation
  index layers.
- GPS sidecars and embedded media metadata where available.
- Existing sorter support for drone folder sets and video sets, including M3M-style source
  trees.

### Sensor Time-Series

- Existing InfluxDB sensor readings.
- InfluxDB device inventory export in `metadata/influxdb device query.csv`.
- Sensor locations and serial-number references that should be linked to vineyard blocks,
  capture sessions, and map overlays.

### Immediate Planning Implication

The first backend deliverable should not wait for the full app. It should give the team a way
to sort, categorize, register, and rediscover these captures as they arrive:

- Which block or route does this file belong to?
- What device captured it?
- What time range does it cover?
- Is it I360 row video, drone RGB, drone video, drone multispectral, or sensor data?
- What derived products are available or still needed?

## Stack Overview

### Core Architecture

```text
S3 raw uploads under IHV_UPLOAD/_unsorted/
  -> Dagster-triggered scan, metadata extraction, and sorting/tagging candidates
  -> sorter/organizer writes IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/
  -> set assembly, spatial classification, derivatives, and catalog registration
  -> PostGIS + pgSTAC + InfluxDB for spatial metadata, catalog, and sensor time-series
  -> stac-fastapi + TiTiler for search and raster tiles
  -> MapLibre + deck.gl + Pannellum + Cesium frontend
```

### Storage Layer

#### S3

S3 stores the actual files:

- Raw drone images.
- Raw drone video.
- Multispectral captures.
- COGs.
- NDVI rasters.
- 360 videos.
- Processed panoramas.
- Thumbnails.
- Metadata files.
- 3D assets.

S3 is the media/object storage layer.

It should be organized into areas like:

```text
IHV_UPLOAD/_unsorted/
  <raw upload tree>/
IHV/SORTED/BLOCKS/
  <block>/
    <date>/
      <source>/
        <set>/
        <processed: ndvi, etc>/
```

### Ingestion and Processing Layer

#### Dagster

Dagster is the orchestration layer. It coordinates the processing tools and tracks pipeline
state.

| Service              | Role                                                                      |
| -------------------- | ------------------------------------------------------------------------- |
| ingest-watcher       | Detects new uploads                                                       |
| metadata-extractor   | Extracts metadata from images and videos using ExifTool, GDAL, and ffmpeg |
| asset-organizer      | Uses extracted metadata to write the canonical sorted S3 layout           |
| set-assembler        | Groups sorted files into map-facing logical datasets                      |
| spatial-classifier   | Assigns block/route based on spatial data                                 |
| derivative-generator | Generates COGs, thumbnails, and proxy videos                              |
| stac-registrar       | Creates STAC items                                                        |
| publish-service      | Makes datasets visible                                                    |

#### GDAL

GDAL handles core geospatial processing:

- Raster conversion.
- Reprojection.
- COG creation.
- Georeferencing.
- Spatial metadata extraction.

#### Rasterio

Rasterio is the Python-friendly raster processing layer.

Use it for custom processing around:

- Reading GeoTIFFs.
- Generating derived rasters.
- Inspecting bands.
- Preparing NDVI workflows.

#### ExifTool

ExifTool extracts metadata from images and videos:

- Timestamps.
- GPS.
- Camera model.
- Device serials.
- Embedded capture metadata.

This is important for automatic sorting.

#### ffmpeg

ffmpeg handles video processing:

- Inspect video metadata.
- Generate thumbnails.
- Extract frames.
- Transcode proxies.
- Create preview clips.

For I360, raw `.insv` files should be preserved, but the app should use processed/proxy assets.

#### OpenDroneMap

OpenDroneMap handles drone photogrammetry and derived products:

- Orthomosaics.
- DEMs.
- Point clouds.
- Multispectral outputs.
- Vegetation-index products.

It is the heavy drone-processing component.

### Catalog and Data Layer

#### STAC + pgSTAC

STAC is the catalog model.

pgSTAC stores and indexes that catalog in Postgres.

It answers:

- What data exists?
- Where is it?
- When was it captured?
- What modality is it?
- What files are associated with it?

STAC does not store the files. It points to the files in S3.

#### PostGIS

PostGIS stores spatial entities and relationships:

- Physical vineyard-block polygons.
- UgCS route-boundary envelopes spanning multiple blocks.
- Sensor locations.
- Capture paths.
- Image footprints.
- 360 routes.
- Spatial assignments.

PostGIS is the spatial source of truth.

#### InfluxDB

InfluxDB stores sensor time-series:

- Soil moisture.
- Temperature.
- Humidity.
- Irrigation-related readings.
- Other telemetry.

STAC can reference sensor datasets, but InfluxDB remains the actual sensor data store.

### API and Serving Layer

#### stac-fastapi

stac-fastapi exposes the STAC catalog as an API.

The frontend can ask:

```text
show me datasets for this block, this date range, and this modality
```

#### TiTiler

TiTiler serves raster imagery from COGs in S3 as map tiles.

Use it for:

- RGB orthomosaics.
- NDVI.
- Multispectral-derived rasters.
- Elevation products.
- Other GeoTIFF-based layers.

This is what lets MapLibre display large rasters efficiently.

The first serving slice is deployed as the internal `map-titiler` Service. It accepts the
explicit HTTP(S) COG href from a STAC asset and exposes the WebMercator tile route used by the
frontend. Private S3 credentials stay in the cluster `s3-credentials` Secret; they are never
sent to the browser.

### Frontend Layer

#### MapLibre

MapLibre is the main map interface.

It handles:

- Base maps.
- Physical blocks and separately styled UgCS route boundaries.
- Raster layers.
- Zoom/pan.
- Layer toggles.

The first frontend slice is served by `map-frontend` at
`https://map-ihv-cenic.nrp-nautilus.io`. Nginx proxies the existing STAC API and internal
TiTiler Service under `/stac/` and `/titiler/`, and the UI creates one raster layer per
published COG. Published assets without an explicit HTTP(S) href remain catalog metadata and
are intentionally not offered as browser layers.

This is the primary user workspace.

#### deck.gl

deck.gl adds advanced overlays:

- Sensor markers.
- Heatmaps.
- Time-aware layers.
- Capture paths.
- Aggregation views.
- Dynamic visualizations.

Use it for data-rich overlays on top of MapLibre.

#### Pannellum

Pannellum is the 360 viewer.

Use it for:

- Row-drive inspection.
- Panorama viewing.
- Map-linked 360 context.

Typical flow:

```text
click capture path on map -> open nearest 360 capture -> inspect row visually
```

#### Cesium

Cesium is for future 3D and digital-twin features:

- Point clouds.
- Meshes.
- 3D Tiles.
- Terrain.
- Reconstructed vineyard scenes.
- Digital twin visualization.

This should likely come after the 2D map, imagery, sensors, and 360 workflows are stable.

### Main System Flow

1. Data lands in S3 unsorted folder.
2. Dagster detects or is triggered for the new prefix.
3. Scanner inventories all objects.
4. Metadata is extracted from S3 object metadata, ExifTool, ffmpeg, GDAL/Rasterio, and sidecars
   such as `.SRT`, `.MRK`, `.NAV`, and `.OBS`.
5. Sorter/organizer uses the extracted metadata to copy or tag files into the canonical sorted
   prefix and remove the unsorted tag.
6. Set assembler groups sorted files into logical map datasets.
7. Spatial classifier derives footprints and capture paths, intersects GIS block boundaries,
   and records assignment confidence.
8. Review queue catches missing GPS, ambiguous multi-block assignments, unknown media types,
   and conflicting timestamps.
9. Derivative jobs create COGs, vegetation-index rasters, thumbnails, proxy videos, and ODM
   outputs when needed.
10. Spatial metadata is written to PostGIS.
11. Dataset metadata is registered in STAC/pgSTAC.
12. Raster outputs are served through TiTiler.
13. Sensor readings stay in InfluxDB.
14. Frontend discovers and displays everything through map and time controls.

## Implementation Plan

### Phase 0: Define Data Contracts

**Rough estimate:** ~1 week.

Create shared schemas for:

- Dataset ID, type, modality, time range, bounding box, source, resolution, and storage URI.
- Spatial asset geometry, footprint, altitude, capture path, and related dataset.
- Sensor ID, location, measurement types, InfluxDB tags, and deployment metadata.
- Time query `start_time`, `end_time`, bounding box, modality, and scale.
- Capture source metadata for I360, iPhone, drone RGB/video, drone multispectral, and sensors.
- Processing state: raw, sorted, registered, derived, published, or flagged for review.
- Block/route assignment confidence and the evidence used for assignment.

Core decision: every dataset must be queryable by space, time, and modality.

Initial asset classes:

- `i360_row_video`
- `drone_rgb_image`
- `drone_rgb_video`
- `drone_multispectral`
- `sensor_timeseries`
- `derived_raster`
- `derived_3d_asset`

### Phase 1: MVP Foundation

**Rough estimate:** ~1-3 weeks.

Build:

- S3 prefix conventions for raw uploads, sorted/cataloged media, processed outputs, COGs, 360
  proxies, and 3D assets.
- PostGIS tables for typed vineyard blocks, UgCS route boundaries, sensor locations, capture
  paths, and dataset footprints.
- pgSTAC in the same PostgreSQL/PostGIS database for searchable dataset metadata.
- stac-fastapi for catalog search by block, time, modality, and processing state.
- InfluxDB access for existing sensor time-series, with sensor identity mapped back to PostGIS
  locations.

Deliverable:

- A backend where users can register a dataset in S3/PostGIS/pgSTAC and query through
  stac-fastapi: "What data exists here, during this time range?"

### Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

Build an ingestion CLI/API around the assets already being captured:

- `POST /datasets/register`
- `POST /datasets/{id}/assets`
- `POST /datasets/{id}/process`
- `POST /datasets/{id}/publish`

Dagster should orchestrate the production version of these flows. The first CLI/API can be
thin, but its units should map cleanly to Dagster assets or jobs so source classification,
metadata extraction, derivative generation, catalog registration, and review handling can be
scheduled or retried independently.

For each new dataset:

1. Validate metadata.
2. Land or locate files in S3.
3. Sort and categorize by source, capture date, block or route, and modality.
4. Extract metadata with ExifTool, ffmpeg, GDAL, Rasterio, or existing sorter helpers.
5. Generate COGs, thumbnails, frame samples, proxy videos, panorama assets, or ODM outputs when
   needed.
6. Create or update STAC items in pgSTAC.
7. Write footprints, routes, and capture positions to PostGIS.
8. Link sensor IDs, capture paths, source files, derived products, and related datasets.
9. Publish the dataset to the frontend or mark it as catalog-only while app features catch up.

Initial ingestion targets:

- Insta360 `.insv` and exported video files, using embedded GPS/capture metadata where
  available.
- Drone RGB images and videos, including folder-based flight sets.
- Drone multispectral captures and derived vegetation-index products.
- InfluxDB sensor inventory and time-series references.
- GIS block boundaries and sensor deployment references used for block assignment.

Deliverable:

- New datasets can be sorted, categorized, registered, and discovered while the rest of the
  application is still under development.

### Phase 3: Raster Imagery Pipeline

**Rough estimate:** ~1-4 weeks.

Implement:

1. Drone RGB and multispectral ingestion through the Dagster-aligned ingestion flow.
2. GDAL/Rasterio COG generation for RGB, multispectral, NDVI, and other vegetation-index
   rasters.
3. STAC item creation with S3 COG assets.
4. TiTiler tile endpoints that read COGs directly from S3.
5. MapLibre raster layers backed by TiTiler.

Frontend features:

- Toggle RGB / NDVI.
- Select dataset by time.
- View footprints.
- Inspect metadata.

Deliverable:

- Map UI showing time-selectable RGB and NDVI imagery.

### Phase 4: Sensor Overlay

**Rough estimate:** ~2-4 weeks.

Connect the frontend to:

- InfluxDB device inventory.
- PostGIS sensor locations.
- InfluxDB sensor readings.

Frontend features:

- Sensor markers.
- Sensor popups.
- Time-series charts.
- Heatmap / interpolation layer.
- Global time range control.
- Links from nearby capture sessions to sensor context.

Deliverable:

- Click a sensor or region and see readings over the selected time window.

### Phase 5: 360 POV Mode

**Rough estimate:** ~2-4 weeks.

Add:

- 360 capture locations and paths in PostGIS.
- 360 source files, processed panorama assets, thumbnails, and proxy video in S3.
- 360 metadata in STAC.
- Pannellum viewer.

Frontend flow:

1. Click a map location.
2. Find the nearest 360 capture at the selected time.
3. Open the POV viewer.
4. Navigate along the capture path.

Deliverable:

- Street-view-like mode linked to map position and time.

### Phase 6: Unified Time Controller

**Rough estimate:** ~2-3 weeks.

Add one global time model:

- Time range slider.
- Dataset picker.
- Playback mode.
- Snap-to-capture-time behavior.

Every layer listens to it:

- MapLibre imagery.
- deck.gl sensor layers.
- 360 POV viewer.
- Cesium 3D scene layer.
- Metadata panels.

Deliverable:

- Changing time updates imagery, sensors, 360 assets, and available datasets together.

### Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

Start simple:

- Meshes, point clouds, splats, 3D Tiles, and viewer-ready exports in S3.
- Metadata and footprint in STAC.
- Anchor geometry in PostGIS.
- Cesium for geospatial 3D/digital-twin views, with Three.js only for local 3D panels if a
  lighter non-geospatial viewer is useful.

Frontend options:

- Open a 3D asset in a side panel.
- Overlay a local 3D scene on the map.
- Transition from map to local 3D scene.

Deliverable:

- Users can discover and load 3D reconstructions for a place and time.

## Suggested Milestone Order

1. S3 + PostGIS/pgSTAC + stac-fastapi catalog foundation.
2. Dagster-aligned dataset ingestion pipeline.
3. Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
4. Sensor overlays from InfluxDB.
5. 360 POV mode.
6. Global time slider.
7. 3D / 3DGS / NeRF integration.

## MVP Target

The first useful MVP should support:

- Upload and register I360 row video, iPhone RGB media, drone RGB, drone video, drone
  multispectral, and sensor references.
- View imagery on a map.
- Filter by time.
- Show sensor locations.
- Query InfluxDB readings.
- Click into a 360 POV capture.
- Find captured assets by block, date, source device, and modality.

The estimated MVP through ingestion tooling, raster imagery, sensor overlays, 360 POV, and a
shared time model is roughly 11-23 calendar weeks. Adding basic 3D asset discovery brings the
full roadmap to roughly 14-29 calendar weeks, depending on data cleanliness, deployment
friction, and how polished the first frontend needs to be.
