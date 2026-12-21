# Label Studio

[Open Label Studio](https://labelstudio-ihv-cenic.nrp-nautilus.io/user/login/) and sign in with
your Label Studio email and password. Use **Organization → Add Members** to get an invitation
link for another user.

The [vision guide](../README.md) links to the training profiles and shared workflow.

## Label Studio pilot

Label Studio 1.23.2 runs from [`label-studio/k8s/label-studio.yaml`](k8s/label-studio.yaml) at
<https://labelstudio-ihv-cenic.nrp-nautilus.io>, next to CVAT for a comparison on the same
images. Open sign-up is off. The admin login is in the `label-studio-admin` Secret. Label
Studio reads images only through the read-only S3 gateway in the same manifest, which shows
`IHV/SORTED` as bucket `sorted`, `_cvat/seed` as bucket `seed`, and
`IHV_UPLOAD/_dagster_artifacts/label-studio/tiles` as bucket `tiles`. Import task lists that
name `s3://sorted/...`, `s3://seed/...`, or `s3://tiles/...` images. Do not sync the storages.

| Project                          | Label config                                                          | Use                                                               |
| -------------------------------- | --------------------------------------------------------------------- | ----------------------------------------------------------------- |
| 1 `IHV seed pilot`               | [`leaf-cluster-instances.xml`](config/leaf-cluster-instances.xml)     | One polygon per leaf or grape cluster, with SAM3 prompts          |
| 2 `IHV leaf-crop classification` | [`leaf-crop-classification.xml`](config/leaf-crop-classification.xml) | One condition per reviewed leaf crop, never whole vineyard scenes |

### SAM3 in Label Studio

The `cvat-sam3-shim` Deployment also serves the Label Studio ML backend protocol (`/health`,
`/setup`, `/versions`, and `/predict`). Project 1 connects to it at
`http://cvat-sam3-shim:8070` as an interactive backend. It is the same Pod that CVAT uses, so
start and stop it with the commands in
[Start and stop the shared SAM3 shim](../cvat/README.md#start-and-stop-sam3-for-cvat). While it
runs, it holds one GPU, 4 CPUs, and 24 GiB of memory. Scale it to zero after each session.

To annotate with SAM3 in project 1:

1. Start the shim and wait for its rollout.
2. Open a task and turn on **Auto-Annotation** below the image.
3. Choose the smart point or box tool and a label.
4. Click or drag on one object. SAM3 returns one polygon with that label.
5. Accept the polygon, or edit its points.

To ask for a concept, type it in the prompt box before the click or box, for example
`grape cluster`. A prompt that equals a label name also sets the label. The backend keeps the
largest part of each mask and fills its holes, because a YOLO segmentation polygon has one
outline.

The backend reads each task image from its CephFS mount, not through S3.
`LABEL_STUDIO_BUCKET_ROOTS` maps each bucket name to a mounted folder: `sorted` to
`/data/ihv/IHV/SORTED` and `tiles` to the CephFS copy of the tiles prefix. A task from the
`seed` bucket gets an error, because that bucket has no mounted copy.

### Leaf and cluster tiles

Leaf and grape cluster instances use tiles, not whole frames. SAM3 resizes each image to 1,008
px, so on a 5,280 × 3,956 M3M frame a click outlines a canopy patch, not one leaf. At a
training size of 640 px, a small cluster shrinks to one mask pixel.
`vision/label-studio/tools/tiles.py` cuts a frame into 1,024 px tiles with 256 px overlap, 35
for an M3M frame. Each tile name holds its frame stem and pixel offset, for example
`DJI_0062_D_point35_x4256_y0768.jpg`.

Tiles go to `IHV_UPLOAD/_dagster_artifacts/label-studio/tiles/` under the frame's `IHV/SORTED`
folder. The nightly S3-to-CephFS sync at 02:00 UTC copies them to the claim that the shim
mounts. SAM3 can answer prompts on a new tile only after that sync.

The tile stage `vision/label-studio/tools/cut_tiles.py` runs in the Dagster image as
`python -m vision.label_studio.cut_tiles`. The `vision/label_studio` link gives the tools the
same Python package name in the checkout and the Dagster image. It reads frame keys from the
command line or from a JSON list (`--frames-file`). A list entry can be an object with `key`
and `region` (`[x, y, width, height]`), and the stage then cuts only that region. With
`--size 512 --overlap 128` this splits a 1,024 px tile into 9 sub-tiles. Each tile keeps the
JPEG tables of its frame. The stage never overwrites an object. It skips a tile key that
exists, and it stops before any write when the `--manifest` key exists. It writes the manifest
last. `--dry-run` writes nothing and prints the manifest, so the tiles of a new image can be
compared with an earlier manifest.

Label Studio checks every storage and ML backend address against its banned networks, and
10.0.0.0/8 holds both the gateway and the shim. Each of their Services pins its address, and
the app's `USER_ADDITIONAL_BANNED_SUBNETS` leaves out only those two addresses.
`tests/vision/test_label_studio_manifest.py` checks the list against the defaults of Label
Studio 1.23.2. Check it again at each upgrade.

### Export instance labels

Do not use the COCO or YOLO export of Label Studio for project 1. Its config has a
`KeyPointLabels` tag for the SAM3 smart click. Label Studio 1.23.2 (label-studio-sdk 2.1.2)
then treats the project as a keypoint project. COCO puts both classes in one `default`
category, and YOLO writes empty label files. Export JSON instead, and convert it:

```sh
python -m vision.label_studio.export_instances export.json \
  vision/label-studio/config/leaf-cluster-instances.xml OUTPUT_DIR
```

The converter reads only the polygon results of the latest annotation of each task, so the
click, box, and text prompt regions stay out. It writes `yolo/labels/<image>.txt` in YOLO
segmentation format and `yolo/classes.txt` in config order (`leaf` 0, `grape_cluster` 1). It
also writes `coco/annotations.json`, with category IDs from 1, so Ultralytics `convert_coco`
gives the same labels. Put the images in `images/` next to `labels/` before training.
