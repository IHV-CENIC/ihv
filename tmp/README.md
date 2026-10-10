# Task documents, logs, and historical data

Keep task documents, logs, results, and audit data here. Keep executable code outside `tmp/`.
This rule includes notebooks, edit scripts, and diagnostic tools.

## Task documents

Start task plans, migration checklists, investigation notes, trial results, and meeting notes
under `tmp/tasks/<owner>/<task>/`. Use the project owner path, such as `storage` or `map`. The
[task record index](tasks/README.md) lists the records moved from project folders.

Update maintained project guides when a task changes supported behavior, setup, architecture,
or recovery steps. Create a new project guide when a feature needs its own reference. Keep
dated trials and execution history in the task folder. Link retained evidence from the guide or
TODO when it explains a decision, limitation, or open gate.

At closeout, record the result and remaining work in the project TODO and changelog. Promote
reusable guidance before closing the task. Retain evidence that those records cite. Delete a
draft only after you preserve its useful content and no reference depends on it.

Track task Markdown when it preserves cited evidence. Keep reviewed reports, research captures,
and task media in the task's `evidence/` directory. Git tracks these retained files. Formatters
leave their bytes intact. Other logs, captured files, and scratch artifacts remain ignored.
Keep immutable before-state captures in a task `baseline/` directory. Git and Prettier ignore
those captured bytes. Maintained task Markdown remains checked. Existing incident history can
stay in a dedicated project `incidents/` archive. Keep task documents out of the main project
file listing.

## Code and artifacts

Use these source locations:

- `dev/`: general development tools.
- `ingestion/`: ingestion and sorter code.
- `ingestion/dagster/`: Dagster code.
- `sensors/`: sensor integrations.
- `sensors/dashboard/`: dashboard content.
- `k8s/`: general Kubernetes code and manifests.
- `storage/`: storage tools.

Delete a scratch copy when maintained code covers its function. Otherwise, move the unique code
to its owner. Give reusable commands explicit inputs. Keep useful results here.

Keep maintained manifests in the owner's `k8s/` directory. Keep captured manifests here as
historical data. Store credentials in the ignored private credential directory.

Keep maintained configuration, source datasets, test fixtures, and reference catalogs with
their project owners. A dated filename alone does not make a file task evidence. New report
commands must write task outputs here. If an image needs a retained report, copy it into the
image's established data path during the build.
