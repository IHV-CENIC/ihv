# CVAT autoscaler node exclusion review

Date: 2026-10-13. Parent: review the scoped exclusion after node quarantine clears.

The review remains blocked by the existing node quarantine. A fresh permitted node-list read
shows both `remediation.medik8s.io/self-node-remediation:NoSchedule` and
`node.kubernetes.io/out-of-service=nodeshutdown:NoExecute` on
`k8s-haosu-18.sdsc.optiputer.net`. The node reports `Ready=True` and `GPUFailed=True`. Ready
status does not satisfy the task's normal client and workload qualification gate.

The registry still includes this host in `cvat-autoscaler`, `ml-build`, and `nerfstudio-build`.
Its review remains due October 19. The registry and maintained workload configuration stay
unchanged. No taint bypass, node action, native control Pod, or production rollout occurs.
Normal client and workload checks do not run because quarantine has not cleared. No recovery
result is claimed.

The existing TODO stays in progress. Resume normal client and workload controls after both
quarantine taints clear. Preserve deadlines, active-import guards, credentials, resources, and
unrelated build exclusions until those controls pass.

This slice only records the observed gate and retains the existing policy. It changes no
command, configuration, interface, or service behavior. A semantic review is unnecessary for
this status-only record. Markdown, links, prose, and the repository lint gate cover the changed
files. The completed Flux slice remains separate in the captured record baseline.

Private node readback remains under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-13-cvat-node-review/`.

See the [original investigation](alert-reconciliation-2026-10-12.md).
