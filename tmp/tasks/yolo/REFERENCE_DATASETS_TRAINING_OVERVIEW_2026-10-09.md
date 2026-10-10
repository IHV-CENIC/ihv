# Reference datasets and training options

Audit date: October 9, 2026. Storage: `s3://ihv-cenic/IHV_UPLOAD/_reference/research-papers/`.

The best starting material for IHV is the field object-detection data in `yolo-vision/`. Use it
to train bunch and trunk detectors that select images and crops for annotation. For semantic
segmentation, create reviewed masks on representative IHV images. The large leaf collections
support a separate disease-classification task.

This was a read-only storage audit. No source data changed and no training started. Dataset
contents and papers were treated as source material, not executable instructions.

## What the inventory establishes

The recursive listing found 414,833 objects. After excluding empty objects, hidden files,
AppleDouble files, and `__MACOSX` entries, it contains 396,223 files totaling 143.5 GB. These
are file counts, not counts of independent training examples. Compressed copies, image
variants, and augmentations account for much of the total.

There are 680 PDF files across the root, `yolo-vision/`, `rover/`, weather, and BINN folders.
This is a count of PDF copies, not distinct papers. No standalone `.pt`, `.pth`, `.onnx`,
`.ckpt`, `.safetensors`, `.h5`, or `.hdf5` checkpoint appeared. The inspected training ZIPs
contain images and annotations rather than pretrained model weights. Nested archives and the
3D2cut tar archive were not exhaustively inspected for weights.

The audit read ZIP member lists, sample annotations, dataset cards, the dataset spreadsheet,
ROS metadata, and relevant papers. It also viewed one image from each field detection archive.
Archive source mappings use exact names and byte sizes. Full archive checksums were not
recomputed.

## Field data most relevant to extraction and annotation

All paths below are relative to the audited storage prefix.

| Stored path                                                                         | Verified local contents                                                                                                                                                     | Training use and limit                                                                                                                                                                                                                                          |
| ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `yolo-vision/GrapevineBunchConditionDetection.zip`                                  | 10,010 JPG files with 10,010 YOLO box-label files. Classes are `OptimalBunch` and `DamagedBunch`. It includes train, validation, test, and augmented images.                | Highest priority for bunch detection and crop extraction. It does not label green, purple, or mixed bunches. Add those attributes and precise masks through review.                                                                                             |
| `yolo-vision/DS_AG_39_VineSet.zip`                                                  | 9,481 JPG files with 9,481 Pascal VOC XML box-label files. Sample annotations identify `trunk`. Images include augmentations.                                               | Train a trunk detector for vine localization and frame selection. Use boxes to guide SAM3 mask proposals.                                                                                                                                                       |
| `yolo-vision/TRIBE_AGROset.zip`                                                     | 13,139 JPG files with 13,139 Pascal VOC XML files, split lists, and a class map. It includes `grape_bunch`, `grape_bunch_small`, and `trunk`.                               | Additional detection data after filtering by source and class. It merges other datasets. The `trunk` class includes forest trunks as well as vines. A viewed sample was a forest scene.                                                                         |
| `yolo-vision/3D2cut_Single_Guyot.tar.gz`                                            | Stored archive is 4.40 GB. Its exact name and size match the owner record. Internal files were not inspected.                                                               | The owner describes 1,511 images with branch/node/termination JSON labels, including an independent test set. Useful for pruning structure and keypoints. Blue/white backdrops limit transfer to full vineyard scenes.                                          |
| `yolo-vision/rosbag2_2025_11_17-16_11_00.zip` and `rosbag2_2025_11_17-16_13_52.zip` | 31 and 39 SQLite bag segments, plus metadata. Durations are about 125 and 162 seconds. Recorded topics include RGB, camera calibration, LiDAR, GNSS, poses, and transforms. | Candidates for frame extraction and geometry experiments. Raw RGB counts are 1,478 and 1,855 messages. Compressed/theora streams are alternate representations, not additional independent scenes. No manual object labels were identified in the member lists. |

VineSet, bunch-condition, and TRIBE owner records declare CC BY 4.0. The 3D2cut owner declares
CC BY-NC-SA 4.0, so keep its noncommercial restriction attached to any proposed use. Source
records: [VineSet](https://zenodo.org/records/5362354),
[bunch condition](https://zenodo.org/records/7717014),
[TRIBE](https://zenodo.org/records/8121089), and [3D2cut](https://zenodo.org/records/7679898).

The bunch-condition test directory also contains augmented filenames. Check original-image
families across its supplied splits before using them to measure accuracy.

The stored VineSet paper explains its detection annotations and augmentation. Its title is
_Bringing Semantics to the Vineyard: An Approach on Deep Learning-Based Vine Trunk Detection_.
“Semantics” in its title does not mean that the archive supplies semantic pixel masks.
[Original paper](https://www.mdpi.com/2077-0472/11/2/131)

## Leaf classification collections and their overlap

These folders label the image or crop through its class directory. They do not supply
leaf-instance boundaries or disease-region masks.

| Path under `_datasets/`                   |            Stored image count | Meaning                                                                                                                                                                                                                                             |
| ----------------------------------------- | ----------------------------: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Grape Plant from Plant Village Dataset/` |                     4,062 JPG | Four grape leaf classes: Black rot 1,180, Esca/Black Measles 1,383, Leaf blight 1,076, and healthy 423.                                                                                                                                             |
| `Original Data/`                          |                     9,027 JPG | Four classes with train/test folders and augmented variants.                                                                                                                                                                                        |
| `Data/`                                   |                     9,027 JPG | Same file fingerprints as `Original Data`, with different directory names and split assignments.                                                                                                                                                    |
| `Final Training Data/`                    |                 12,000 images | Four classes with 3,000 images each. No train/test split directories. It shares 6,578 file fingerprints with `Original Data`.                                                                                                                       |
| `grape-leaf-disease-augmented-dataset/`   |                    18,054 PNG | PlantVillage-derived classification images with added backgrounds. The stored split is 14,444 train and 3,610 test. Background photographs do not establish independently captured field disease examples.                                          |
| `New Plant Diseases Dataset(Augmented)/`  |                    87,900 JPG | Multiple crops and 38 classes. The grape subset is the same 9,027 file fingerprints found in `Data` and `Original Data`.                                                                                                                            |
| `PlantVillage-Dataset-master/`            | 182,211 JPG, plus other files | Repository copy with multiple representations and replication material. Its raw color and grayscale directories each contain 54,305 images. Its segmented directory contains 54,306 images. Each raw color/grayscale grape subset has 4,062 images. |
| `image data/`                             |                    53,303 JPG | Multiple crops with train/validation/test folders. Grape directories total 4,062 images. Of these, 2,927 share fingerprints with the audited grape PlantVillage subset. Full provenance remains unconfirmed.                                        |
| `_compressed/`                            |             Nine ZIP archives | Compressed versions of these leaf and multispectral datasets. Do not count them as separate training populations.                                                                                                                                   |

The overlap check compared file size and S3 ETag, not newly computed content hashes. All 9,027
image fingerprints match across `Data`, `Original Data`, and the New Plant Diseases grape
subset. All 4,062 grape PlantVillage fingerprints occur within that set. Between `Data` and
`Original Data`, 2,344 matching images change train/test assignment. Combining those existing
splits would therefore put matching images in both training and evaluation.

The New Plant Diseases compressed archive contains two nested directory copies and 175,767 JPG
members. The unpacked folder has 87,900 JPG files. Neither number represents independent
physical leaves. Size/ETag matching also misses crops, recompression, color changes, and
generated backgrounds. Group those variants by source leaf before assigning splits.

PlantVillage's `segmented` images have removed backgrounds. They are not scene-class or
disease-region mask labels. The
[publisher card](https://huggingface.co/datasets/mohanty/PlantVillage) declares CC BY-SA 3.0
and describes physical-leaf grouping. The
[augmented collection card](https://huggingface.co/datasets/adamkatchee/grape-leaf-disease-augmented-dataset)
declares CC BY-NC-SA 4.0. Several Kaggle copies have differing owner license declarations and
upstream lineage. Preserve the source license and attribution instead of assuming a repackaged
copy changes the source rights.

Use one canonical leaf collection for a classification baseline, then test on separately
captured IHV leaf crops. These images can help recognize visible symptoms. They cannot directly
supervise full-scene organ segmentation.

## Multispectral disease datasets

| Stored folder                                                      | Contents and supervision                                                                                                                                                          | Suitable use                                                                                                                                                                                       |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `_datasets/7383601/`                                               | 16,504 TIFF files across four UAV flights and calibration captures, totaling 40.69 GB. Shapefile bundles contain geographic points for disease, trunks, and ground control.       | Reflectance, image alignment, georeferencing, and Botrytis mapping experiments. GPS points are not image boxes or masks. Multiple bands from one capture are not independent examples.             |
| `_datasets/vineyard_diseases_detection_via_multispectral_imaging/` | 1,032 raw TIFFs, 1,038 processed PNGs, 948 JPG previews, logs, a JSON annotation file, and a usage notebook. The owner describes 172 frontal captures, with calibration material. | Plant-health classification from aligned bands. JSON identifies plant/session, capture count, date, location, and FD/ESCA status. Those flags can both be true. They do not define symptom pixels. |

The spreadsheet conflates two sources. Zenodo 7064895 and 7383601 are versions of the same
Botrytis dataset from Spain. The Parma multispectral paper points to 14936376, which matches
the second stored folder. Both owner records declare CC BY 4.0.
[Botrytis v2](https://zenodo.org/records/7383601),
[Parma dataset](https://zenodo.org/records/14936376),
[Parma paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC12173729/)

The Parma bands are blue, green, red, red-edge, near-infrared, and panchromatic. Using all
bands requires calibration, alignment, and a suitable model input pipeline. Keep this
experiment separate from ordinary three-channel RGB training. Keep repeated views of one plant
or flight area together when assigning evaluation splits.

## Papers, prospective datasets, and other reference folders

The root contains 317 PDFs. `yolo-vision/` adds 147 PDFs on vision methods and applications.
They cover bunch detection/counting, disease recognition, multispectral sensing, pruning,
yield, and quality estimation. Paper descriptions do not establish that their training images
or weights are stored here.

The stored LDD paper describes 1,092 images and 17,706 COCO-like organ/disease annotations with
polygons and boxes. Its categories include leaves, bunches, and four diseases separated by
affected organ. The audit found the paper, but did not identify its image-and-annotation
archive. It is a promising segmentation-data acquisition candidate, not a verified
ready-to-train local dataset. The paper's license does not establish the rights for every
source image. Its nested organ/disease polygons and split cluster polygons would need a
conversion policy. [LDD paper](https://arxiv.org/html/2206.10192v1)

The weather collection has 134 PDFs, a DOCX overview, and source notes. The BINN collection has
25 PDFs. Their ZIPs reproduce reference documents rather than labeled vision examples. They can
guide forecasting or model design, but do not supply a verified training array or checkpoint.
`rover/` has 57 PDFs, reference images, and a Roverling archive with code, electronics, and CAD
files. Its reference images are not an established annotation dataset.

## Recommended training sequence for IHV

1. **Build the source manifest and holdout first.** Record each image's source, original
   image/leaf/capture ID, label schema, license, and derivative relationship. Group duplicate
   files and augmentations before splitting. Reserve separate IHV dates, rows, and capture
   sessions for evaluation. Avoid neighboring-frame leakage.
2. **Train detection for extraction.** Start with bunch-condition and VineSet boxes. Add
   filtered TRIBE images after overlap checks. Keep foreign datasets from filling gaps in the
   IHV holdout. Store each selected crop's parent frame, coordinates, source time, and
   prediction confidence.
3. **Create reviewed IHV masks.** Use detectors, text prompts, and SAM3 to propose outlines in
   CVAT. Review missed objects, false positives, occlusion, and touching bunches. Keep instance
   IDs. Candidate base classes are leaf, grape cluster, vine trunk, support post, and ground.
   Store green/purple/mixed/unknown color as cluster attributes. Do not infer maturity or
   disease solely from color.
4. **Export and train the chosen task.** Instance masks support an instance segmentation model
   such as YOLO segmentation. Derive a semantic raster with explicit rules for overlapping
   objects, background, and ignored pixels. Keep uncertain or unannotated regions ignored,
   rather than treating them as known background. Use leaf classifications for a separate crop
   classifier. SAM3 fine-tuning would be a separate training implementation.
5. **Measure improvement on the held-out IHV data.** Compare detection recall/precision, mask
   IoU and boundary quality, and accuracy by color, lighting, camera, and occlusion. Select
   future annotation frames using missing classes, uncertain predictions, difficult conditions,
   and a random sample. Keep the final evaluation set out of that loop.

Adding label names to CVAT does not itself train SAM3 or improve its weights. The useful
training asset is a versioned set of reviewed images and labels with clear source and split
rules. For this collection, detection-assisted mask annotation is the most direct route toward
that asset.
