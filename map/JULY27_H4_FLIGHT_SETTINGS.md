# July 27 H4 flight-settings review

This review covers `DJI_202607271353_004` under
`s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-07-27/m3m/`. It does not approve another
reconstruction or a change to the published H4 layer.

On September 25, a read-only S3 listing found 339 direct source objects: 67 RGB JPEGs, 268
spectral TIFFs, and four PPK or timestamp support files. Frame indexes `0001` through `0067`
each have one RGB image and Green, NIR, Red Edge, and Red TIFFs. Frame `0017` has an RGB
filename timestamp of `13:56:54` and spectral timestamps of `13:56:55`. Count families by frame
index and band, not by an exact filename timestamp.

ExifTool read the first 256 KiB of each of the 67 RGB objects. The image timestamps run from
`13:56:06` to `13:58:43` on July 27. All headers report an M3M camera, 5280 × 3956 pixels, a
12.29 mm focal length, and a gimbal pitch of -90.0° or -89.9°. All exposures are 1/2000 s. ISO
is 100 for 51 frames and 110 for 16 frames. Aperture ranges from f/2.8 to f/4.0.

All 67 RGB headers report `GpsStatus=RTK`, `AltitudeType=RtkAlt`, and `RtkFlag=50`. Their
reported vertical RTK standard deviations range from 0.03432 to 0.03572 m, and RTK differential
ages range from 1.6 to 2.6 s. These are camera metadata, not independent accuracy checks.

Reported relative altitude ranges from 9.088 to 19.032 m, with a 14.822 m median. Eleven frames
report less than 12 m and 36 report less than 15 m. Relative altitude uses the flight reference
and does not measure the gap above the canopy. The available source headers and repository
records contain no independent canopy-height or terrain survey for this flight. The PPK support
files do not establish canopy clearance by themselves. **Canopy clearance remains
unconfirmed.**

Before another salvage test, obtain the flight log or an independent terrain and canopy-height
survey. Compare the image positions and camera heights with that evidence. Inspect optical
overlap and geometry before selecting an RGB-guided or alternate-primary reconstruction. Keep
each run's RGB and multispectral artifacts separate by asset class and run ID. Keep the
published layer while a candidate is reviewed. The prior high point-cloud experiment retained
59 of 67 positions and did not produce a publishable improvement; see `map/ODM_QUALITY.md`.

The read-only S3 listing and extracted headers are saved locally as
`tmp/july27-h4-current-list.json` (SHA-256
`d69d883f863c8850cecf364234b1f06159ef29ed7570c63c59ecc7c333215e8a`),
`tmp/july27-h4-rgb-headers.json` (SHA-256
`d4d94e6fb8b23e1cb8e9e09d18da18ec02c01c99523c1305e2bb6309541c4e51`), and
`tmp/july27-h4-rgb-flight-tags.json` (SHA-256
`7269fb40e7f07449824e690e09c1f29ae40d917925670936e3f4bb9aab7ca1ec`). The listing verifies names
and sizes at read time. It does not verify the full bytes of all source objects.
