# Code ConfigMaps archived on 2026-12-09

This archive keeps the old versions of 65 live ConfigMaps that held code. ConfigMaps hold
parameters only. Code ships in images. On 2026-12-09 the live ConfigMaps lost their code keys.
A ConfigMap that held only code was deleted.

The survey found code by file extension. It missed six ConfigMaps, which were archived later on
the same day:

- The SAM3 and Nerfstudio notebook build contexts each held only a `Dockerfile` key. The shared
  image builder replaced them.
- The four `buildctx-*` ConfigMaps each held a `context.tgz` source archive from an earlier
  build-context upload. The uploader now sends the archive to its Job on stdin.

On 2026-12-12 we found four more ConfigMaps that the survey missed. Each held only a
`context.tgz` source archive from a runtime image build on 2026-11-18. No workload used them.
Their entries are in this archive, and the live ConfigMaps are deleted:

- `ihv-haosu-upload-control-e5b05de5f8ba-archive`
- `ihv-layout-failure-runtime-30e972ea-context`
- `ihv-layout-failure-runtime-cbb06176-context`
- `ihv-layout-postgres-tls-1a4a58f3-context`

`index.tsv` lists each ConfigMap with its category, code keys, and parameter keys. The
categories come from the workload survey on the same day:

| Category    | Meaning                                   |
| ----------- | ----------------------------------------- |
| `live`      | A CronJob mounted the ConfigMap.          |
| `helm`      | A Helm chart rendered the ConfigMap.      |
| `job-only`  | Only finished Jobs mounted the ConfigMap. |
| `unmounted` | No workload mounted the ConfigMap.        |

Each `<namespace>/<configmap>/configmap.json` file records the metadata and one entry for each
key. An entry gives the key, its kind (`code` or `parameter`), its size, its SHA-256 checksum,
and its Git blob ID. The archive leaves out the `last-applied-configuration` annotations,
because they repeat the data.

- When Git already held the content, the entry names a `git_path` from the history. Restore it
  with `git cat-file blob <git_blob>`.
- When Git did not hold the content, the entry names a `file` in the `files/` folder. That file
  has the exact bytes of the key.

The `odm-big-sets-activation-b76ca44d248a` folder also keeps the suspended CronJob
`map-direct-odm-big-sets-20261027`. That CronJob never ran. The maintained
[r2 CronJob](../../../../map/k8s/direct-odm-big-sets-resubmitter.yaml) replaced it and takes
its tick script from the operations image.

The archived scripts are records, not maintained code. Lint and format checks skip the
namespace folders. Do not mount these files from a new ConfigMap. Move the code into an image
first.
