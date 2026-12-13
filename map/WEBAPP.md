# IHV-CENIC Map Web Application

- **[Open the map webapp](https://map-ihv-cenic.nrp-nautilus.io/)**
- [Open the field workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture). Sign in to
  use it.

## Purpose and audience

The IHV-CENIC map is the day-to-day spatial workspace for vineyard operators, field managers,
viticulturists, agronomists, and operations staff. It brings published imagery, vineyard
boundaries, sensor locations, and deliberately shared field observations into one map so a user
can answer four practical questions:

- What is happening in this part of the vineyard?
- Where is it happening and which block, sensor, or capture does it involve?
- How does the available imagery differ by capture date or rendering?
- What should be recorded or shared with the field team?

It is designed for people who need to investigate a location, not for people who need to
operate GIS services. The public map is a read-only exploration surface. The linked field
workspace is an account-scoped capture surface for notes, tracks, and media.

## Entry points and access

| Surface         | Route                                                                 | Sign-in | What it is for                                                         |
| --------------- | --------------------------------------------------------------------- | ------- | ---------------------------------------------------------------------- |
| Public map      | [Open map](https://map-ihv-cenic.nrp-nautilus.io/)                    | No      | Explore published layers and Scout records shared publicly.            |
| Field workspace | [Open workspace](https://map-ihv-cenic.nrp-nautilus.io/field-capture) | Yes     | Create and manage your field notes, Scout sessions, tracks, and media. |

The public map never needs a field-workspace account. If an expired or stale sign-in session is
present in the browser, public catalog, imagery, boundary, and sensor requests still load
without using that session. A user can return to the public map at any time from the field
workspace.

The field workspace supports a native email/password account and, when the configured identity
provider is available, CILogon. A new native account needs email verification before its first
sign-in. Password recovery sends a one-time reset link without revealing whether the entered
address has an account.

## Public map

### Start with a place and a layer

On first load, the map obtains its current published imagery, boundaries, and sensor locations.
It fits to available imagery when there is imagery to display, otherwise to the available
boundaries. Pan, zoom, and choose one of three base maps with the map button:

- **Street** for roads and place context.
- **Topo** for terrain context.
- **Satellite** for a recent broad-area reference image.

The map remembers the chosen base map, map view, selected layers, browsing preferences,
selected capture date, and active-layer order in the browser. Saved choices are restored only
when they still match the current catalog. A stale or malformed saved state is discarded
instead of hiding newly published data. To start from a fresh map state, clear the site's local
storage in the browser.

### Imagery layers

Open **Imagery** in the top bar to see catalog-backed raster imagery. The status line reports
how many published raster layers, typed boundaries, and sensor points were loaded. A warning
names a source that could not be loaded without suppressing the other available sources.

Use the **Selection** actions to enable all layers, disable all layers, or invert the current
selection. The browser can group the layers by type, block, or date, and sort them by type,
block, or date in either direction. A group checkbox changes every layer in that group. An
individual checkbox changes only that capture.

Enabled imagery renders fully opaque. To compare captures, use the capture timeline or change
the draw order instead of relying on a partially transparent overlay.

Each entry identifies its capture timestamp in `YYYY-MM-DD HH:MM` UTC and offers the rendering
appropriate to the product:

| Product                             | Available presentation                                | How to use it                                                                                                                   |
| ----------------------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| RGB imagery                         | RGB. VARI when the registered orthomosaic supports it | Use RGB to inspect visible canopy and ground detail. Use VARI to emphasize visible-band vegetation variation in an RGB product. |
| Multispectral imagery               | NDVI, NDRE, GNDVI, MSAVI, EVI, or NDWI                | Pick an index to render the corresponding source bands on demand. NDVI is the initial selection for a multispectral capture.    |
| Registered vegetation-index product | Its registered index                                  | View the cataloged product directly. Its type is inferred from its catalog metadata.                                            |

Use the round **?** in the **Vegetation index** legend beside the map scale to open the
vegetation-index guide. It lists each available multispectral and visible-band index with its
intended comparison use and a reminder that the red-to-green scale is contextual, not a
prescription.

The current index choices are visualization tools, not automated prescriptions. Compare a
result with the underlying RGB or multispectral capture, its acquisition date, and field
observations before making an irrigation, disease, or harvest decision. The map excludes
extremely small orthomosaic COGs that are not useful at vineyard scale.

### Compare dates and layer order

When more than one imagery layer is enabled, **Active Layers** appears on the map. Drag a layer
in this card to change the image draw order. A single enabled layer has no ordering decision,
so the card stays out of the way. Boundary, sensor, and Scout reference features remain above
imagery so they stay legible during a comparison.

The **Capture timeline** appears when enabled imagery has a known capture date. It contains the
dates represented by the enabled layers and selects the latest valid date initially. Choosing a
date shows only enabled imagery from that date. Choose another marked date to compare it. The
selected date is shown beside the timeline control.

### Boundaries and sensors

Open **Boundaries** to show or hide physical vineyard blocks and UgCS route boundaries. The
control separates the multi-block UgCS mission envelopes from the regular block list using
their canonical `boundary_type`, while retaining the same selection actions used for imagery.
Boundary labels and outlines stay visible above imagery.

Open **Sensors** to select individual sensor locations, organized by block. Use **Show selected
sensors** to hide or show the selected locations without losing the selection. Sensor labels
are shown only at a useful close map scale to avoid a dense, unreadable map. Their points
remain visible while the sensor layer is enabled.

Choose a measurement in **Color by** to color the sensor markers by public readings from the
last 24 hours. Select **Latest reading**, **Mean**, **Minimum**, or **Maximum**. The scale runs
from the lowest to the highest value among all map sensors, so hidden sensors do not change it.
The legend shows five values with their unit. A gray marker has no reading in the window. Gray
also marks a device name that more than one inventory device uses. Where sensors share a
position, a colored marker draws above a gray marker. Each vineyard block shows the selected
statistic across its sensors on the same scale: the lowest minimum, the highest maximum, or the
mean of the device values. Each device counts once, so a node with probe markers does not weigh
more. Hidden sensors still count. A block without a reading turns faint gray. The basemap also
turns gray, so its green land use does not read as a scale color. A table lists each shaded
block with its value and the number of its devices that have readings. Select **Reload** to
read the current window again. After the sensor history panel sets a different window, the
panel shows that window. Select **Use the last 24 hours** to go back to the default window.

### 3D splats

Open **3D splats** in the top bar to list the published Gaussian splats by block, with the
newest capture first. Each entry shows its capture date and a short description. Select an
entry to open it in the shared 3D viewer in a new tab. Hover over an entry to see the SHA-256
of its published file, which does not change. Experiments stay in the viewer's own catalog and
do not appear in this menu. If the viewer catalog cannot load, the menu says so, and the other
layers still work.

### Sensor history

Open **Sensors**, then **Open sensor history** to compare public readings without signing in.
Choose a measurement with its displayed unit. Set **Start (UTC)** and **Stop (UTC)**, then
select **Load history**. The initial window covers the previous 24 hours. A query can cover up
to 31 days.

While **Color by** shows a measurement, the panel opens with the map measurement, window, and
statistic. A map that shows **Latest reading** opens the chart with **Mean**. Each load, and
each statistic change after a load, moves the map to the chart measurement, window, and
statistic. A map that shows **Latest reading** keeps it. A load of the window that the map
shows keeps the map on the last 24 hours. With **No reading**, the chart does not change the
map.

Select a sensor marker on the map to open the panel for the sensors at that point. While
**Color by** shades the vineyard blocks, select a block to open the panel for its sensors. The
pointer shows each marker and block that opens the panel. While **Color by** shows a
measurement, the panel loads it at once. Otherwise, select **Load history**.

A ring in the chart line color marks each charted device on the map. The rings stay after you
close the panel. Select **Clear the rings** in **Sensors** to remove them. When the map colors
the loaded measurement and window, the panel also shows the map color scale. A map column then
gives the map value and marker color of each charted device.

Choose an **Interval** of 5 or 15 minutes, or 1, 6, or 24 hours. Select **Mean**, **Minimum**,
or **Maximum** for each interval. After loading, compare up to eight public sensor aliases.
Each alias keeps a stable chart color. Changing the interval, statistic, or alias selection
updates the loaded chart. Select **Load history** again to query a different measurement,
window, or earlier window.

Choose **Compare with** to overlay the same sensors 1, 7, or 28 days earlier. The panel loads
that earlier window after the loaded window, with the same measurement, length, and interval.
Dashed lines in the same colors show it on the loaded window's times. A second table summarizes
the earlier readings. If the earlier window does not load, the chart keeps the loaded window.

Empty intervals remain gaps. The API summarizes the readings of each interval, so every window
of up to 31 days loads in full. A longer **Interval** merges the loaded intervals without a new
read. A shorter **Interval** reads the window again. One chart shows at most 20,000 intervals
for all aliases together, empty intervals included. For a larger chart, the panel asks for a
longer interval or a shorter window.

The observation table shows reading counts, the observed range, the latest selected statistic,
and the latest source timestamp. The panel also shows the loaded window and fetch time. **No
reading in the final interval** identifies an empty final bucket. Check the source time before
treating a value as current.

Each alias shows its public inventory label and block when the API sensor list has them. The
PurpleAir alias is not in that list, so its chart shows no label or block, and the map has no
marker for it. The panel reads that list once and then requests summaries without inventory
metadata. The history button beside a sensor or a sensor group opens the panel for those map
sensors. The panel links them to aliases through their inventory device names. After a load, it
selects only the matching aliases, up to eight. If the measurement has no reading from those
sensors in the window, the panel says so. Choose a measurement that the sensors report.

### Public Scout layer

The **Scout** panel displays only field records that their owner explicitly made public. It
does not expose an account's private notes, GPS tracks, attachments, or media. Its expandable
**Filters** section contains the public-point visibility switch, a clear action, and filters
for:

- From and to date.
- Public owner ID.
- Source.
- Event type: note or Scout observation.
- Severity: info, low, medium, high, or critical.

Turn **Show public Scout points** on or off to control the severity-colored map points. Select
a record from the list or its point on the map to inspect its note, coordinate, source,
severity, public owner-ID fragment, and available route context. A record can offer a photo,
audio, or video player and a completed transcript. Each playback request uses a fresh,
short-lived URL. Media that is still awaiting upload cannot be played.

Making a record public is meaningful: it shares its note, exact location, display metadata,
processed attachments, and bounded nearby route context with anyone who can open the map. The
public owner ID exists so users can filter shared observations. It is not presented as a
person's display name.

## Field workspace

### Account-scoped data

The field workspace is intentionally separate from the public map. After sign-in, its records
are scoped to the current account. A user may create a **standalone field note** without a
Scout session. Start a **Scout session** only when a GPS track, route context, or
browser-recorded audio/video is useful.

The workspace always shows the note form. Starting a session does not force every following
note to belong to it: the form lets the user save a standalone note or attach the record to the
active session.

### Capture a field note

To create a note:

1. Open **Workspace** from the public-map header and sign in.
2. Leave the form as a standalone note, or start a Scout session and select the active-session
   record scope when route context is needed.
3. Select **Note** or **Scout observation**, choose a severity, and choose private or public
   visibility.
4. Enter a title/source and either a note or an editable transcript. At least one of those text
   fields is required.
5. Use **Use current GPS**, drag the GPS-picker marker (or click its map), or enter latitude
   and longitude manually. The picker keeps catalog imagery off while showing vineyard blocks
   and sensor points for location context. A valid location is required for every field record.
6. Optionally attach one or more photos, audio files, or video files, then save the record.

For each attachment, the form shows whether it is ready, uploading, queued for processing, or
failed. The browser uploads to a server-issued, short-lived destination. It never selects an S3
object key or receives reusable storage credentials. Photos, audio, and video are the supported
attachment classes.

Records are private by default. Selecting **Public** shows an in-form warning because it makes
the note, location, attachments, and bounded nearby route available on the public Scout layer.

### Scout sessions, GPS, and recording

A Scout session owns optional continuous field capture. Starting the session alone creates its
private session. It does not begin GPS collection. Start **Scout mode** to request browser GPS.
After the first high-accuracy position, the workspace saves a private track point no more than
once every five seconds and uses the most recent point for session-scoped form records.

While Scout mode is active and a first location is available, a user can record audio or video.
The workspace creates a geolocated Scout observation before recording, retains the media
locally until the recording is stopped, then securely uploads it through the normal attachment
flow. Audio and video are queued for asynchronous processing and transcription after upload.
Stop Scout mode and allow an in-progress upload to finish before signing out.

The browser asks separately for location, microphone, and camera permission. If a permission is
denied or the device cannot supply it, the workspace reports the problem and preserves manual
coordinate entry and the draggable GPS picker for ordinary field notes.

### Review, playback, and sharing

The **Scout records** panel shows only the signed-in user's records. It supports the same date,
source, event-type, and severity filters as the public panel, with the user fixed to the
signed-in account. Select a record to inspect its note, transcript, coordinate, attachments,
and, when the record belongs to a session, its saved route context.

Use a record's visibility control to publish or withdraw that one record. Withdrawing it
removes the record from the public Scout path. It does not affect any other account's records.
Private playback URLs are obtained only after the workspace verifies that the signed-in owner
is entitled to the media.

## Practical workflows

### Investigate an imagery anomaly

1. Navigate to the block and enable its boundary.
2. Open **Imagery**, group by block or date, and select the relevant capture.
3. Use the capture timeline to inspect a different date, or enable a second layer and arrange
   the draw order in **Active Layers**.
4. Compare a vegetation rendering with RGB/VARI where available.
5. Check nearby sensor locations and relevant public Scout observations.
6. Open the field workspace to save a private note, photo, or observation with the inspected
   location.

### Record a field observation without tracking a route

1. Sign in to the field workspace.
2. Do not start a Scout session.
3. Enter a note or transcript, choose severity and visibility, add a valid location, and attach
   any media.
4. Save the record. It remains private unless the user deliberately selected public visibility.

### Record a Scout observation with route context

1. Sign in and start a Scout session.
2. Start Scout mode and grant location access.
3. Wait for the first GPS point, then either use the note form or start an audio/video
   recording.
4. Stop the recording, wait for its secure upload to queue, and stop Scout mode when the survey
   is complete.
5. Inspect the private record and its route context in **Scout records**. Publish only if
   sharing the note, media, coordinate, and route window is appropriate.

## Current boundaries of the product

The map supports published imagery, boundary and sensor locations, public sensor-history
charts, links to published 3D splats, and public or account-scoped Scout observations. The
following product goals remain planned or are only partially available:

- Named sensor or block links to chart history, reading overlays, and shared map/chart time
  controls.
- A dedicated 360-degree point-of-view viewer for I360 captures.
- Map browsing for every raw capture type, including full video and capture-set discovery.
- Area or multi-block drawing tools and global notes.
- 3D views inside the map, NeRF, and digital-twin views. Published Gaussian splats open in the
  separate 3D viewer.
- Automated recommendations or prescriptions from imagery, sensor data, or Scout observations.

Those gaps are tracked in [TODO.md](TODO.md). For catalog, ingestion, spatial-data, and
operator-runbook details, use [README.md](README.md), [SCHEMA.md](SCHEMA.md),
[SORTING.md](SORTING.md), and [MAP.md](MAP.md) rather than this user-facing guide.
