---
mainfont: EB Garamond
monofont: Courier New
---

# IHV directory reorganization roadmap

This proposal keeps one shared codebase for precision agriculture. Iron Horse Vineyard (IHV)
would serve as the reference site. Other teams would start with a small example they can run
and adapt.

A new team should be able to plot sensor readings on its first day. It should then be able to
use its own inventory and field names without editing shared code.

The [README](README.md) describes the current checkout. Start with the
[six migration phases](#migration-plan) for the work ahead, or browse the
[proposed layout](#proposed-layout).

## Start with a task

Open the README with a short project description and a diagram of how field data reaches a map
or report. Offer four ways to start.

| Goal    | First result                                      | Where to start today                                                                                                  |
| ------- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| Use     | Find a vineyard block and view its imagery        | [Map user guide](map/WEBAPP.md)                                                                                       |
| Learn   | Download readings and plot a measurement          | [Public sensor export](sensors/sensor-exports/README.md) and [sensor notebooks](notebooks/sensor-notebooks/README.md) |
| Adapt   | Identify the inputs that describe a research site | [GIS inventory](gis/README.md) and [site proposal](#one-configuration-per-research-site)                              |
| Develop | Change one workflow and run its tests             | [Architecture](ARCHITECTURE.md), [development tools](dev/README.md), and [tests](tests/README.md)                     |

Label each task with its prerequisites and expected result. The public map needs only a
browser. The public exporter needs Python 3.11 or later and uses the standard library. The
[shared notebook server](notebooks/README.md) requires an approved account.

Link to [access instructions](ACCESS.md) where sign-in is necessary. Give operators a separate
route to [administration](ADMIN.md) and [recovery](storage/README.md). Someone who wants a
chart should be able to skip cluster setup.

## Proposed layout

Keep familiar technical paths. Add places for tutorials, runnable examples, and site settings.
This tree omits build files and local tools.

```text
ihv/
├── README.md
├── CONTRIBUTING.md
├── REORG.md
├── ARCHITECTURE.md
├── ACCESS.md
├── ADMIN.md
├── SECURITY.md
├── CHANGELOG.md
├── TODO.md
├── docs/
│   ├── getting-started/
│   ├── tutorials/
│   ├── architecture/
│   ├── administration/
│   ├── research/
│   └── glossary.md
├── examples/
│   ├── explore-sensor-data/
│   ├── create-a-map/
│   ├── process-drone-imagery/
│   ├── train-a-model/
│   └── reconstruct-a-scene/
├── sites/
│   ├── README.md
│   ├── example/
│   └── iron-horse/
├── notebooks/
│   ├── sensors/
│   ├── mapping/
│   ├── computer-vision/
│   ├── reconstruction/
│   └── administration/
├── sensors/
├── gis/
├── ingestion/
├── map/
├── vision/
├── splat/
├── metadata/
├── sage/
├── storage/
├── k8s/
├── security/
├── common/
├── dev/
├── tests/
└── tmp/
```

### Where work belongs

| If you are adding…                           | Put it here                                                                                                     |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| A guide that spans several areas             | `docs/`. Keep the root guides short and link to the detailed sections.                                          |
| A small exercise with a known result         | `examples/<task>/`. Include the sample inputs and expected output.                                              |
| A site's inventory, field names, or settings | `sites/<site>/`. Keep private values outside Git.                                                               |
| An interactive analysis                      | `notebooks/<topic>/`. Keep reusable calculations in the module that owns them.                                  |
| A change to one workflow                     | Its existing directory, such as `sensors/reporting/` or `ingestion/sorting/`.                                   |
| A helper that several areas already use      | `common/`. Keep site and workflow decisions with their owners.                                                  |
| A test or fixed test input                   | Mirror the production path under `tests/`. Keep shared inputs in `tests/fixtures/`.                             |
| A local report, log, or experiment           | Follow the [temporary file policy](dev/TEMPORARY_FILES.md). Keep required inputs available in a fresh checkout. |

Keep Coder, MCP, and the device projects in their
[existing repositories](ARCHITECTURE.md#related-gitlab-repositories). Link to them by project
URL so the links also work when a team checks out IHV alone.

### Make each area predictable

Start each area's README with its purpose, the smallest useful task, and the expected result.
Add the following files and folders only where they help.

- `ARCHITECTURE.md` explains how the parts fit together. `TODO.md` lists planned work.
- `docs/` holds detailed guides for that area. Keep each procedure in one place and link to it
  from other guides.
- `config/` holds settings that teams can share. `k8s/` holds Kubernetes deployment files.
- `diagnostics/` holds tools for investigating problems.

For example, lead [the map README](map/README.md) with the [user guide](map/WEBAPP.md) and
local setup. Move database recovery details into `map/docs/database-recovery.md`. Keep a link
to that guide beside the deployment instructions.

Use task names in navigation. Link “Process drone imagery” to [ingestion](ingestion/README.md),
“Train a model” to [YOLO](vision/README.md), and “Build a 3D reconstruction” to
[splat](splat/README.md). Explain unfamiliar terms in the glossary.

## A first exercise with sensor data

Start with a small sample that works offline after setup. A reader can open the CSV in a
spreadsheet or run the notebook.

```text
examples/explore-sensor-data/
├── README.md
├── readings.csv
├── analysis.ipynb
├── requirements.txt
└── expected-output/
    └── soil-moisture.png
```

1. Open the sample and identify the time, sensor, measurement, and value columns.
2. Plot soil moisture for one probe. Compare the units and time range with the reference chart.
3. Select a second probe. Check that a missing reading appears as a gap.
4. Try the [public exporter](sensors/sensor-exports/README.md) with a short date range.
5. Use the [reporting guide](sensors/reporting/README.md) to compare longer periods.

Document the CSV format that each step accepts. The public export and raw telemetry files have
different columns. Show how to select the right input before asking someone to substitute their
own file.

Use this pattern for mapping, drone imagery, vision, and reconstruction. For work that needs a
GPU or cluster, include a small result that readers can inspect locally. List the extra
requirements beside the step that needs them.

Group full notebooks by subject. Move generators, image recipes, and server setup under
`notebooks/administration/`. Verify that new users receive the right notebooks and returning
users keep their saved analyses.

## One configuration per research site

Several teams can share a site. A team can also work at several sites. Give each site one
folder and keep the processing code shared.

```text
sites/iron-horse/
├── README.md
├── site.yaml
├── sensors/
│   ├── inventory.csv
│   ├── probe-depths.json
│   └── exclusions.yaml
├── boundaries/
│   ├── blocks.geojson
│   └── aliases.json
├── imagery/
├── models/
└── deployment/
```

A team would copy `sites/example/`, give the folder a new name, and replace the sample inputs.
The example below shows a proposed `site.yaml`. Paths are relative to that file.

```yaml
name: Iron Horse Vineyard
timezone: America/Los_Angeles
units: metric
sensors:
  inventory: sensors/inventory.csv
  probe_depths: sensors/probe-depths.json
  exclusions: sensors/exclusions.yaml
boundaries:
  blocks: boundaries/blocks.geojson
  aliases: boundaries/aliases.json
```

Keep the example independent of IHV accounts and storage. Validate only the settings a workflow
needs. If a required input is missing, identify the site and file in the error. Never silently
use Iron Horse data for another site.

### Which settings would move

| Current source                                                                                                                   | Proposed change                                                                                                                              |
| -------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| [GIS inventories](gis/README.md) and [probe depths](sensors/data/probe_depths.json)                                              | Keep approved inputs in the site’s `sensors/` folder. Generate the [device map](sensors/data/device_block_map.json) from its source records. |
| [Device exclusions](sensors/inventory/sensor_inventory_policy.py)                                                                | Move the site-specific list into the site folder. Keep identity matching in the sensor module.                                               |
| [Block and route aliases](ingestion/config/boundary_aliases.json)                                                                | Give the map and ingestion code the same site file for names and paths.                                                                      |
| [Public export client](sensors/sensor-exports/api_capture.py) and [inventory client](sensors/sensor-exports/device_inventory.py) | Select both addresses from the same site configuration.                                                                                      |
| [Vision settings](vision/config/)                                                                                                | Keep shared model code in `vision/`. Move site-specific labels and dataset references into the site’s `models/` folder.                      |
| Cluster and storage settings                                                                                                     | Keep shared deployment files with each area. Put site domains, bucket names, and namespaces in the site's `deployment/` folder.              |

Keep large datasets in storage. Record their locations and versions with the site. Follow the
[security guide](SECURITY.md) for credentials. Review inventories and coordinates before
sharing them.

## Migration plan

Each phase should leave a usable checkout. Keep imports and deployment paths stable during the
first two phases.

### 1. Navigation

Shorten the README. Add a contributor guide, task links, and a glossary. Check setup
instructions against tracked files. For example, the README refers to `.env.example`, which Git
ignores. Provide a tracked template with placeholders or link to the applicable setup guide.

**Done when** a new reader can find the map, export instructions, and a first contribution from
a fresh checkout.

### 2. Learning

Build the [sensor exercise](#a-first-exercise-with-sensor-data) first. Add the other examples
as their inputs become available. For each exercise, name the files a learner can edit and show
what should change.

**Done when** a reader can reproduce the sample chart offline after setup, without credentials,
and explain the gap in the second series.

### 3. Organization

Split long guides by task, starting with the map. Group notebooks by topic and separate server
administration. Update notebook generators, startup scripts, and image source lists with each
move.

**Done when** links reach the right guides and local and hosted notebooks open with the
expected files. Verify that saved analysis copies survive a server restart.

### 4. Portability

Introduce the example and Iron Horse configurations. Migrate one set of inputs at a time. Start
with block aliases. [Ingestion](ingestion/spatial/spatial_boundary_labels.py), the
[map frontend](map/frontend/src/mapBoundaryPresentation.ts), and the
[frontend image build](map/k8s/Dockerfile.frontend) all use the same file.

Test two sites that give the same block identifier different display names. Confirm that each
map label and output directory matches the selected site.

**Done when** the original Iron Horse inputs still produce the same block names, inventory
matches, and report values. The example uses only its own inputs.

### 5. Independent use

Ask another team to configure a second site from the example. Record each step that needs help
from an IHV maintainer. Use those findings to improve the template and instructions.

**Done when** the team can map its blocks and plot its readings without changing shared code or
contacting IHV systems.

### 6. Cleanup

Review old paths, duplicate files, and historical records. Preserve unique evidence. Check
stored catalog paths and references in other repositories before retiring a path. Keep each
move small enough to reverse independently.

**Done when** all callers use the new paths, the [project checks](README.md#common-commands)
pass, and the affected images build from a fresh checkout.
