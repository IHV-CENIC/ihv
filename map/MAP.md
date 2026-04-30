# IHV-CENIC Precision Viticulture Application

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

- Vineyard block boundaries in `GIS/BLOCKS/` and current vineyard KMZ exports.
- Sensor serial number and deployment references in `GIS/IHV Sensors - Sheet1.csv`.
- QGIS project files for inspecting block polygons, vineyard boundaries, and sensor locations.

### Insta360 Row Video

- Insta360 I360 row-drive video captures, including `.insv` files and duplicate or exported
  video formats where present.
- Embedded capture metadata in `metadata/I360_EMBEDDED.csv`.
- Vendor SDK archives in `metadata/` for future metadata extraction or calibration work.
- Existing sorter support for canonical I360 video sets and GPS/block assignment.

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

## Proposed Stack Overview

```text
                         +------------------------------+
                         |           Frontend           |
                         |------------------------------|
                         |  MapLibre GL JS              |
                         |  (2D map / basemap UI)       |
                         |                              |
                         |  deck.gl                     |
                         |  (sensor overlays, time viz) |
                         |                              |
                         |  360 Viewer                  |
                         |  (Pannellum / Marzipano)     |
                         |                              |
                         |  Three.js                    |
                         |  (3DGS / NeRF / meshes)      |
                         +--------------+---------------+
                                        |
                                        | API / tile requests
                                        v
        +----------------------------------------------------------+
        |                         Backend                          |
        |----------------------------------------------------------|
        |                                                          |
        |   +----------------------+       +--------------------+  |
        |   |   stac-fastapi       |<----->|     STAC + pgSTAC   |  |
        |   | (search API layer)   |       | (dataset catalog)   |  |
        |   +----------+-----------+       +--------------------+  |
        |              |                                           |
        |              | dataset discovery                         |
        |              v                                           |
        |   +----------------------+                               |
        |   |       TiTiler        |                               |
        |   | (RGB / NDVI tiles)   |                               |
        |   +----------+-----------+                               |
        |              |                                           |
        |              v                                           |
        |   +----------------------+                               |
        |   |    Object Storage    |                               |
        |   | (COGs, video, 3D)    |                               |
        |   +----------------------+                               |
        |                                                          |
        |   +----------------------+                               |
        |   |       PostGIS        |                               |
        |   | (geometry, metadata) |                               |
        |   +----------+-----------+                               |
        |              |                                           |
        |              v                                           |
        |   +----------------------+                               |
        |   |      InfluxDB        |                               |
        |   | (sensor time-series) |                               |
        |   +----------------------+                               |
        |                                                          |
        +----------------------------------------------------------+
```

### Frontend

- **MapLibre GL JS:** 2D and tilted map UI.
- **deck.gl:** Sensor overlays, heatmaps, tracks, and time layers.
- **Pannellum or Marzipano:** 360 POV and street-view-style viewer.
- **Three.js:** 3DGS, NeRF-derived assets, meshes, and local 3D scenes.

### Backend

- **STAC + pgSTAC:** Catalog for all spatial and temporal datasets.
- **stac-fastapi:** API for searching datasets by time, bounding box, and modality.
- **TiTiler:** RGB, NDVI, and raster tile server.
- **PostGIS:** Geometries, footprints, sensor locations, and routes.
- **InfluxDB:** Existing time-series sensor readings.
- **Object storage:** Imagery, videos, COGs, 3D assets, and panoramas.

## What Each Part Does

- **MapLibre GL JS** is the main map interface. It handles panning, zooming, basemaps,
  raster/vector layers, and switching between satellite, drone, RGB, and NDVI layers.
- **deck.gl** sits on top of the map for dynamic data visualization: sensor points,
  time-varying heatmaps, tracks, coverage areas, alerts, and aggregated spatial views.
- **Pannellum or Marzipano** powers the street-view-like 360 POV mode. A user clicks a location
  or path on the map, then enters a 360 video or panorama view for that place and time.
- **Three.js** handles experimental or advanced 3D views: Gaussian splats, NeRF-derived meshes,
  point clouds, or local reconstructed scenes.
- **STAC + pgSTAC** is the catalog layer. It answers: "What datasets exist for this place,
  time, scale, and modality?" This is where RGB imagery, NDVI products, 360 captures, 3D
  assets, and sensor deployments are registered.
- **stac-fastapi** exposes that catalog through a searchable API.
- **TiTiler** serves imagery as map tiles, especially Cloud Optimized GeoTIFFs for RGB, NDVI,
  orthomosaics, DEMs, and similar products.
- **PostGIS** stores spatial metadata: field boundaries, sensor locations, camera paths, image
  footprints, drone flight paths, and 360 capture positions.
- **InfluxDB** remains the source of truth for live and time-series sensor readings.
- **Object storage** holds the heavy files: COGs, MP4s, panoramas, point clouds, meshes,
  splats, and derived products.

## Core Workflow

1. New dataset arrives.
2. Store raw and processed files in object storage.
3. Register metadata in STAC.
4. Store spatial features in PostGIS.
5. Serve imagery through TiTiler.
6. Query sensors from InfluxDB.
7. Display everything through shared map and time controls.

## Key Design Principle

Use a shared space-time model across everything:

location + time range + modality + scale

The same UI time slider can control:

- RGB imagery.
- NDVI imagery.
- 360 POV video.
- 3D reconstruction.
- Sensor readings.

## Recommended MVP

Start with:

- MapLibre GL JS.
- deck.gl.
- Pannellum or Marzipano.
- STAC + pgSTAC.
- TiTiler.
- PostGIS.
- InfluxDB.
- S3/MinIO object storage.

Add Three.js, 3DGS, and NeRF support after the 2D imagery, 360 POV, and sensor-time model are
working.

## Implementation Plan

### Phase 0: Define Data Contracts

**Rough estimate:** ~1 week.

Create shared schemas for:

- Dataset ID, type, modality, time range, bounding box, source, resolution, and storage URI.
- Spatial asset geometry, footprint, altitude, capture path, and related dataset.
- Sensor ID, location, measurement types, InfluxDB tags, and deployment metadata.
- Time query `start_time`, `end_time`, bounding box, modality, and scale.
- Capture source metadata for I360, drone RGB/video, drone multispectral, and sensors.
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

- PostGIS sensor locations.
- Field and site boundaries.
- Capture paths.
- Dataset footprints.
- Object storage for COGs, 360 imagery/video, and 3D assets.
- InfluxDB for existing sensor time-series.
- STAC + pgSTAC searchable catalog of datasets.

Deliverable:

- A backend where users can register a dataset and query: "What data exists here, during this
  time range?"

### Phase 2: Ingestion Tooling

**Rough estimate:** ~2-4 weeks.

Build an ingestion CLI/API around the assets already being captured:

- `POST /datasets/register`
- `POST /datasets/{id}/assets`
- `POST /datasets/{id}/process`
- `POST /datasets/{id}/publish`

For each new dataset:

1. Validate metadata.
2. Upload files.
3. Sort and categorize by source, capture date, block or route, and modality.
4. Generate COGs, tiles, thumbnails, frame samples, or proxy assets when needed.
5. Create a STAC item.
6. Write footprints, routes, and capture positions to PostGIS.
7. Link sensor IDs, capture paths, and related datasets.
8. Publish the dataset to the frontend or mark it as catalog-only while app features catch up.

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

1. Drone RGB and multispectral ingestion.
2. STAC item creation.
3. TiTiler tile endpoint.
4. MapLibre raster layer.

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
- 360 assets in object storage.
- 360 metadata in STAC.
- Pannellum or Marzipano viewer.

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
- 3D scene layer.
- Metadata panels.

Deliverable:

- Changing time updates imagery, sensors, 360 assets, and available datasets together.

### Phase 7: 3D Assets

**Rough estimate:** ~3-6 weeks.

Start simple:

- Meshes, point clouds, and splats in object storage.
- Metadata and footprint in STAC.
- Anchor geometry in PostGIS.
- Three.js viewer layer.

Frontend options:

- Open a 3D asset in a side panel.
- Overlay a local 3D scene on the map.
- Transition from map to local 3D scene.

Deliverable:

- Users can discover and load 3D reconstructions for a place and time.

## Suggested Milestone Order

1. PostGIS + object storage + STAC catalog.
2. Dataset ingestion pipeline.
3. Drone RGB, multispectral, and vegetation-index map tiles through TiTiler.
4. Sensor overlays from InfluxDB.
5. 360 POV mode.
6. Global time slider.
7. 3D / 3DGS / NeRF integration.

## MVP Target

The first useful MVP should support:

- Upload and register I360 row video, drone RGB, drone video, drone multispectral, and sensor
  references.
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
