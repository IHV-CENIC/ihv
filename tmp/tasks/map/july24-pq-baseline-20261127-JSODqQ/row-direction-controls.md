# Block P row-direction controls

Five fixed windows use the existing 20 cm grid and the same Block P boundary as the coverage
check. The July 27 Big 3 raster supplies the reference direction in each window. The
measurement uses near-infrared gradients in patches with a clear local direction and valid
surrounding pixels. Both saved rasters cover all Block P pixels in the five windows.

| Window                   | Pixel bounds      | Original within 20° | Big 3 within 20° |
| ------------------------ | ----------------- | ------------------: | ---------------: |
| Central-west break       | `120,272,350,445` |              79.75% |           98.87% |
| Central-east fan         | `355,205,520,450` |              73.15% |           98.59% |
| South row break          | `175,775,285,900` |              89.90% |           99.53% |
| North intact rows        | `210,120,350,215` |              97.69% |           99.19% |
| Lower-middle intact rows | `345,520,475,668` |              98.32% |           98.68% |

Bounds give left column, top row, exclusive right column, and exclusive bottom row. The
90th-percentile angles also distinguish the three damaged areas. The original raster gave the
same values when supplied as the candidate. A positive linear change in near-infrared intensity
gave the same values.

The private trial still needs to finish. A local observer will measure the five windows after
the coverage check verifies the raster identity. Use the values with the coverage result and a
visual check of row continuity before any publication.

- [Fixed windows](row-review-windows.json) and
  [control results](block-p-row-direction-controls.json)
- [Measurement script](compare-block-p-row-direction.py) and
  [control log](row-direction-control-check.log)
- [Private raster comparison status](field-local-private-comparison-status.json)
