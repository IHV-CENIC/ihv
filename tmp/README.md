# Logs and historical data

Keep logs, results, and audit data here. Keep all code outside `tmp/`. This rule includes
notebooks, edit scripts, and diagnostic tools.

Use these source locations:

- `dev/`: general development tools.
- `ingestion/`: ingestion and sorter code.
- `ingestion/dagster/`: Dagster code.
- `sensors/`: sensor integrations.
- `sensors/dashboard/`: dashboard content.
- `k8s/`: general Kubernetes code and manifests.
- `storage/`: storage tools.

Delete a scratch copy when maintained code covers its function. Otherwise, move the unique
code to its owner. Give reusable commands explicit inputs. Keep useful results here.

Keep maintained manifests in the owner's `k8s/` directory. Keep captured manifests here as
historical data. Store credentials in the ignored private credential directory.
