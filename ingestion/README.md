# Ingestion

Keep media intake, classification, sorting, spatial assignment, and review workflows here.
Dagster orchestration lives in `dagster/`. Sensor HTTP intake lives in `sensors/`. The map
application and its frontend remain in `map/` at the repository root.

## Unsorted Media Sorter

The sorter implementation and behavior notes live in [sorter/README.md](sorter/README.md). The
common manual cluster launch from the repo root is:

```bash
NAMESPACE=ihv-cenic \
S3_BUCKET=ihv-cenic \
CEPHFS_SOURCE_PATH=IHV_UPLOAD/_unsorted \
S3_OUTPUT_PREFIX=_test \
SAMPLE_DENSITY=10 \
FOLDER_DENSITY=10 \
bash ingestion/trigger_sort_unsorted_job.sh
```

The launcher expects the Job template to mount the `ihv-data-cephfs` PVC. It reads unsorted
media from the configured CephFS path.

## Retry a direct-ODM processor

`retry_direct_odm_batch.py`: requeues one explicitly selected failed direct-ODM processor. The
requeue uses a fresh Job name, preserved failed-job evidence, its retained CephFS workspace,
and a durable batch-manifest audit. Run it with
`PYTHONPATH=mcp/src ./.venv/bin/python -m ingestion.retry_direct_odm_batch`.
