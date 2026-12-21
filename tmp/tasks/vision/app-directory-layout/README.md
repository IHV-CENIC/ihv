# CVAT and Label Studio directory layout

Move CVAT server and UI adaptations, launcher and gateway code, the YOLO26 adapter, CVAT label
profiles, manifests, and operator scripts under
[vision/cvat](../../../../vision/cvat/README.md). Move Label Studio configs, manifests, and
tools under [vision/label-studio](../../../../vision/label-studio/README.md). Keep the common
workflow and training profiles in the [vision guide](../../../../vision/README.md).

The two annotation apps share the SAM3 shim. The CVAT launcher keeps the CPU job module path
that run-pinned launcher images provide. New launcher images link that module path to the
canonical source package. The Label Studio source lives in the app directory. The
`vision/label_studio` link keeps its Python module name and lets the Dagster builder stage
normal files at the same package path.

All 311 vision tests, 292 Dagster tests, and seven TiTiler cases passed. Dagster used
`PYTHONCASEOK=1` to import `gis` from the checkout's `GIS` folder. The image checks also
covered the run-pinned launcher commands and the tile tool import from a staged Dagster
context. All 18 moved YAML manifests retain the same parsed Kubernetes values. All 63 local
README links resolve.

The broad test run passed 9,080 tests. A follow-up run with `PYTHONCASEOK=1` passed 323 tests
across the modules that had GIS import errors and the project layout tests. The two PostGIS
tests also fail on the upstream revision because the local PostgreSQL 18 lacks PostGIS. Mypy
passed for all 41 changed Python sources. The repository-wide check still reports errors in the
existing GIS, queue archive, and splat tooling.
