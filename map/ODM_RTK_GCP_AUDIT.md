# ODM position evidence audit

On September 25, 2026, a read-only audit checked the RGB headers in four physical M3M capture
folders. It also checked the saved ODM statistics for four June products. The audit does not
establish the products' absolute accuracy. It found no independent ground check for any of the
four products.

## Source and product scope

`exiftool -fast2 -j -n` read `GpsStatus`, `AltitudeType`, `RtkFlag`, `RtkStdLon`, `RtkStdLat`,
`RtkStdHgt`, and `RtkDiffAge` from every `*_D_*.JPG` in these Mac Studio folders. Each local
RGB filename set matched the current S3 sorted-source filename set. This was a filename check,
not a byte comparison of all source photos.

| Physical capture                     | RGB headers read | RGB shots in saved ODM `images.json` | `RtkDiffAge` range | Age above 10 s | `RtkStdHgt` range |
| ------------------------------------ | ---------------: | -----------------------------------: | -----------------: | -------------: | ----------------: |
| June 1 Big 1 `DJI_202606011251_001`  |              561 |                                  561 |         1.6–64.4 s |             95 | 0.01971–0.08270 m |
| June 1 Big 2 `DJI_202606011327_002`  |              798 |                                1,387 |          1.6–3.0 s |              0 | 0.03458–0.04095 m |
| June 8 Big 2 `DJI_202606081122_001`  |              886 |                                1,258 |          1.0–3.0 s |              0 | 0.03751–0.05475 m |
| June 17 Big 2 `DJI_202606171244_002` |              803 |                                1,288 |          1.6–3.4 s |              0 | 0.03430–0.03898 m |

All 3,048 inspected headers report `GpsStatus=RTK`, `AltitudeType=RtkAlt`, and `RtkFlag=50`.
All have numeric RTK standard-deviation and correction-age fields. The June 1 Big 1 capture has
95 photos with correction age above 10 seconds. Three of those ages exceed 60 seconds. The
table reports uncertainty values from the drone. It does not measure ground error.

The June 1 Big 1 RGB filename set exactly matches the saved ODM `images.json` RGB set. Each Big
2 physical set is a subset of the combined product RGB set. This header scan did not cover the
other 589, 372, and 485 RGB inputs in those products. Trace those source folders and inspect
their position metadata before making a product-wide RTK claim.

## Ground control and accuracy limit

Each saved ODM `stats.json` reports `has_gcp=false`. A bounded listing of each product ODM
derivatives found no filename containing `gcp`, `checkpoint`, or `control`. The four physical
folders contain PPK `.nav`, `.obs`, `.bin`, and `.MRK` sidecars. They have no control-named
file. Sidecar presence does not prove a processed PPK trajectory. The audit found no
independent surveyed checkpoints.

The ODM camera-to-GPS error and reprojection error measure internal agreement. The RTK header
fields are sensor reports. Neither is an independent check of orthomosaic absolute position. Do
not state an absolute horizontal or vertical accuracy for these products until suitable
surveyed checkpoints and their residuals are available.

## Evidence

The per-photo header JSON and a summary are archived at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-rtk-audit-20260925/evidence.tgz`.
The archive SHA-256 is `18df7a41d778835c3745fa9c00e9b21e90e972594d0365d11c99cf72b4d6ccf9`. S3
readback matched it. The saved ODM report keys and hashes are in
`ODM_SHOT_COMPLETENESS_GATE.md`. The header archive holds values read from the Mac Studio
mirror; it does not contain photo bytes.
