# Gateway terrain screening

Use `gateway_siting.py` to compare proposed sites, rank sites within mapped blocks, or search a
band outside block edges. The tool uses terrain elevation, projected sensor coordinates, sensor
weights, and antenna heights. Trees, buildings, and radio interference are outside this terrain
model.

Supply a data directory with `terrain-info.json` (GDAL JSON with `size` and `geoTransform`), a
little-endian Float32 `terrain.bin`, `blocks-utm.geojson`, and `sensors-utm.geojson`. All
inputs must use the same projected coordinate system in meters. Sensor features require
`sensor_name`; block features require `block_id`. Supply a separate JSON object that maps
sensor names to positive weights. The tool rejects polygon holes, NoData cells, and coordinates
outside the raster footprint.

```sh
python GIS/planning/gateway_siting.py \
  --data-dir /path/to/terrain-data \
  --weights /path/to/sensor-weights.json \
  --output-dir tmp/gateway-screening \
  --mode interior --heights 3 6 10
```

Use `--mode perimeter` with `--bounds XMIN YMIN XMAX YMAX` to search outside blocks. Set
`--edge-range` for the minimum and maximum distance from block edges. Use `--spacing`,
`--separation`, and `--count` to control the candidate grid and selection. `--center X Y`
supplies a distance tie-breaker.

Use `--mode sites --sites /path/to/sites.json` to compare named coordinates. The site file is a
JSON object whose values are `[x, y]` pairs. Use `--interpolation nearest` to reproduce the
original cell-based screening; the default is bilinear interpolation. Reports include the
ordered sensor names, rankings, scores, clearances, distances, and a terrain plot.

`download_gateway_terrain.py` downloads a GeoTIFF and service metadata for a block GeoJSON
extent. Its `--crs`, `--resolution`, and `--padding` options must match the input coordinate
system and desired raster. Convert the downloaded GeoTIFF to the analysis input formats with
the GIS raster tools before screening.

Historical inputs, plots, and recommendations remain under `tmp/gateway-siting/`. They are
evidence from that study and are not current sensor measurements.
