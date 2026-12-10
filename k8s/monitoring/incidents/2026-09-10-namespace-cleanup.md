# September 10 namespace cleanup

Audited `ihv-cenic` and `nrp-thingsboard` for stale workloads and related resources. The pass
checked Jobs, CronJobs, Pods, Deployments, StatefulSets, ReplicaSets, Services, Ingresses,
PVCs, autoscalers, disruption budgets, service accounts, RBAC, and network policies. Age and
zero replicas alone were not deletion criteria. Secrets and retained storage were outside the
deletion scope.

## Completed cleanup

Removed 29 objects with UID and resource-version preconditions. Saved their definitions in
private local files under `tmp/namespace-cleanup-20260910/` before deletion.

| Namespace         | Removed objects                                                                                                                            | Count |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ----: |
| `ihv-cenic`       | Completed standalone smoke Pods from August 18                                                                                             |     7 |
| `ihv-cenic`       | Empty, suspended Job `nodeodm-a5789c77` from July 31                                                                                       |     1 |
| `ihv-cenic`       | Nerfstudio viewer Services whose Jobs and Pods no longer existed                                                                           |     7 |
| `nrp-thingsboard` | Retired zero-replica Deployments: `kafka`, `redis`, `tb-core1`, `tb-coap-transport`, `tb-http-transport`, `tb-mqtt-transport`, `zookeeper` |     7 |
| `nrp-thingsboard` | Superseded zero-replica StatefulSets: `thingsboard-native-valkey`, `thingsboard-pg-postgresql`                                             |     2 |
| `nrp-thingsboard` | Empty legacy Services: `tb-core`, `tb-coap-transport`, `tb-http-transport`, `tb-mqtt-transport`, `thingsboard-pg-postgresql`               |     5 |

The retired ThingsBoard controllers had no running Pods or external owner references. Both
StatefulSets had `Retain` PVC policies. The active native stack replaces these controllers.

Repaired live `nodeodm-service` drift: its selector pointed to the retired Job. It now selects
`app: nodeodm` and uses target port `http`, as specified in `map/k8s/nodeodm.yaml`. The bounded
Deployment remains intentionally scaled to zero. The Service has no endpoints until that worker
is started; this pass did not submit a reconstruction task.

The viewer helper previously treated a successful empty Pod list as proof of a viewer and
created Services without Job ownership. It now requires a running Pod and records the Job UID
in `ownerReferences`, so normal Job deletion also collects the Service.

## Retained resources and remaining work

The initial `ihv-cenic` inventory contained 1,812 Jobs. Of these, 1,642 were completed Dagster
step Jobs, and 146 were terminal Dagster run Jobs. They had 24-hour TTLs and were still useful
as recent execution evidence. The large step batch belongs to the run investigated in the
[alert report](2026-09-10-alert-causes.md). It is not an old active workload leak. Recent
failed CronJobs in both namespaces also retain their diagnostic window.

Retained all 64 PVCs, intentional on-demand workers, active-controller ReplicaSet history,
RBAC, Secrets, and ConfigMaps. Unmounted PVCs can contain archives, prior databases, notebook
homes, or recovery data. They need a separate data-retention decision before deletion.

Pod `nrp-thingsboard/thingsboard-native-gateway-55b4cbc68b-xdlvv` has been terminating since
August 30 on `nautilus1.sox.net`, with `DeletionByTaintManager` and no finalizers. The current
gateway has two ready replicas. Do not infer that the old process has stopped from API state.
Confirm node shutdown or process termination with the platform operator before force removal.

Local evidence includes `actions.json`, object snapshots, audit scripts, and
`verification.json` in `tmp/namespace-cleanup-20260910/`. Raw definitions may contain
environment configuration; keep them private and do not commit them.

## Verification and extended namespace scope

Fresh API reads confirmed that all 29 selected objects were absent. Garbage collection also
removed 30 dependent ReplicaSets. All 64 PVC names and UIDs in the two main namespaces were
unchanged, and every Deployment and StatefulSet met its desired ready replica count. Three
expired Job samples disappeared without manual deletion, which confirms TTL collection. Briefly
unready scheduled watchdog Pods were excluded from any deletion list.

`ihv-cenic-coder` contains a ready three-replica PostgreSQL StatefulSet, three bound PVCs, and
four Services. It has no Jobs, CronJobs, or Deployments. This matches the documented Coder stop
workflow, which retains the database for the next deployment. No resources were removed.

Inventory requests for `ihv-jupyterlab` and `ihv-llm` returned HTTP 403 for Pods, Jobs,
CronJobs, Deployments, StatefulSets, Services, and PVCs. Those namespaces remain unaudited; an
account with namespace read access is required to complete that scope.

At our request, repeated the access check at 17:04 UTC after a successful forced OIDC refresh.
Both kubeconfig contexts use the same `oidc` login. The API identified CILogon user
`http://cilogon.org/serverE/users/415358`; its refreshed group claims include the three audited
namespaces but exclude `ihv-jupyterlab` and `ihv-llm`. Direct Pod listing still returned HTTP
403, and authorization checks denied Pod listing and RoleBinding reads. Access remains
unresolved after credential refresh; namespace membership or RBAC needs inspection by an
identity that can read those bindings.

Validation passed:
`INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all`, with
3,157 main tests and 122 Dagster tests. The two new viewer lifecycle cases also passed in the
focused 17-test run. The new audit record passed Markdown checks.

## Diagnostic commands

The `k8s/diagnostics/namespace_cleanup/` scripts made this cleanup. Commit `4c176d03` holds
them and their tests:

- `resource_selection.py` chose each resource from its owners, active Pods, replicas, and
  volume-retention rules. It also selected the `nodeodm-service` repair that this record
  describes.
- `cleanup_journal.py` saved a private snapshot of each resource. Then it requested deletion
  with the observed UID and resource version, and it recorded success only after the request
  returned.
- `cleanup.py` and `cleanup-remaining.py` ran the two passes.
- `check.py`, `verify.py`, `summarize.py`, `job-details.py`, and `other-namespaces.py` read the
  state before and after. `refresh-auth.py` renewed the cached cluster login.

The scripts named their resources directly. A later cleanup needs its own review of each
object.
