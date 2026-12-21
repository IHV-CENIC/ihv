# Vision and annotation architecture

The vision subsystem combines CVAT human review, interactive model adapters, dense video
candidate generation, and notebook-based training workflows. It reads selected project media
without replacing the source objects. [The project architecture](../ARCHITECTURE.md) describes
its relationships with storage, ingestion, notebooks, and the Map application.

[The operator guide](README.md) owns commands, deployment, scaling, and troubleshooting.
[TRIALS.md](TRIALS.md) retains dated experiments and their limits. This guide describes the
maintained architecture without qualifying a particular model or dataset.

## System boundaries

```mermaid
flowchart LR
    Sources[Selected S3 source media] --> Launcher[Authenticated CVAT launcher]
    Launcher --> Controls[Persisted run specification and controls]
    Controls --> Prepare[CPU preparation]
    Prepare --> GPU[Indexed GPU inference]
    GPU --> Derive[Dirt derivation]
    Derive --> Verify[Verification and CVAT import]
    Verify --> Review[Human review tasks]
    GPU --> Masks[S3 candidate masks]
    CVAT[CVAT interactive annotation] --> Gateway[Serverless gateway]
    Gateway --> Adapters[SAM3 and YOLO adapters]
    Review --> Training[Reviewed exports and notebook training]
```

| Component          | Responsibility                                                                                   | Boundary                                                                     |
| ------------------ | ------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| CVAT               | Users, organizations, source storage, annotation tasks, and review.                              | Its account/role checks guard operator actions and dataset edits.            |
| Semantic launcher  | Admit a source selection, retain run identity, reconcile stages, and expose progress/controls.   | Kubernetes/S3 operations remain separate from manifest construction.         |
| Batch workers      | Prepare media, run GPU inference, derive candidates, verify artifacts, and import review frames. | Stage results and attempts retain separate durable evidence.                 |
| Serverless gateway | Present CVAT-compatible interactive function discovery and requests.                             | Interactive adapters are separate from the launcher's batch Jobs.            |
| Model adapters     | Serve SAM3 interactions or YOLO detections from qualified staged model artifacts.                | Semantic and instance roles retain different label/checkpoint contracts.     |
| Notebook profiles  | Train, inspect, and export models and reviewed datasets.                                         | Interactive analysis does not silently approve a model or candidate dataset. |

## Dense video workflow

The source object identity, selected streams, and profile revision identify a run. Repeating
the same selection reopens its progress, including after a deployment update. The launcher
retains active runs on their pinned worker, prompt, label, and image versions. After a run
finishes, **Run a new pass** starts a separate run when the model, runtime, image, or profile
revision changed. If the revision is unchanged, it reopens the finished run. A new pass never
starts while the selection has an active run.

Results go under `s3://ihv-cenic/_cvat/semantic/selfservice/runs/RUN_ID/`, where `RUN_ID` is
the identifier shown by the launcher. Source media stays in its original location. Preparation
records source counts and checksums, produces 1536-by-1536 inference proxies, and splits them
into approximately 30-second segments. These lossy proxies do not replace the original media.

The launcher shows preparation, GPU propagation, dirt derivation, verification, import, and
review-task links. It checks every decoded mask, frame count, checksum, task label, frame
order, and sampled pixel readback. Each selected stream gets one CVAT review task after the
checks pass. CVAT receives up to three editable review frames per segment. The full-frame S3
masks remain `unreviewed_candidate` data. **Ready for review** confirms transfer and storage,
not label accuracy. Correct the review masks before any training export.

### Stage transitions

| Stage             | Input and result                                                            | Resource and state boundary                                                                              |
| ----------------- | --------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Inspect           | Bind source key, ETag, size, and available streams.                         | An inspection manifest precedes the selected run.                                                        |
| Prepare           | Verify media and publish the segment/stream manifest.                       | CPU work and shared scratch precede GPU admission.                                                       |
| GPU propagation   | Produce packed candidate arrays and completion markers.                     | Indexed GPU workers process bounded shards. Parallelism limits capacity, not source identity.            |
| Dirt derivation   | Subtract ground-cover candidates from bare-soil candidates.                 | The derived class retains its source masks and geometry checks.                                          |
| Verify and import | Validate prepared media and masks, then create or resume CVAT review tasks. | Verification precedes CVAT writes. Final result identity and task counts establish readiness for review. |

The controller does not infer success from an expired Job alone. It checks the prepared or
result manifest, records terminal attempts durably, and retains failed-attempt details. Pause
stops GPU scheduling and active shard Pods while completed masks remain in S3. Resume fills
missing work. Retry creates another attempt under the same run and retains completed masks and
review tasks. Operator actions and allowed capacity choices remain in
[GPU controls](cvat/README.md#scale-dense-sam3-video-runs-from-cvat).

Run controls pin the active worker, prompt, label profile, and image versions. A deployment
update cannot silently change the contract of an existing run. The run ID and persisted stage
attempt are separate identities.

## Interactive inference

CVAT uses [cvat/k8s/cvat-serverless-gateway.yaml](cvat/k8s/cvat-serverless-gateway.yaml) as its
one Nuclio-dashboard-compatible endpoint. The gateway exposes the SAM3 interactor at
`cvat-sam3-shim:8070` when its Pod is ready. Its upstream request timeout is 120 seconds to
allow full-resolution SAM3 prompts to finish.

Its init container reads `_cvat/models/sam3/` through the namespace `s3-credentials` Secret
into node-local ephemeral storage. This avoids an RBD model-cache bottleneck during cross-node
startup. The running SAM3 process retains those S3 credentials and has read-only CephFS access
to `ihv-data-cephfs-west-v1` at `/data/ihv` and `cvat-backend-data-west-v1` at `/data/cvat`.

The interactive SAM3 interactor, semantic YOLO detector, and instance YOLO detector have
separate runtime and model contracts. Starting an interactive adapter is not required for dense
video batch inference. A staged checkpoint and matching metadata precede model activation.
Reviewed model status is independent of whether a service is healthy or can produce masks.

## Durable state and review boundary

| State                                   | Owner                                      | Meaning                                                                                      |
| --------------------------------------- | ------------------------------------------ | -------------------------------------------------------------------------------------------- |
| Original media                          | Project S3 prefixes                        | Immutable source identity for inspection and processing.                                     |
| Run specification and controls          | Per-run Kubernetes ConfigMap               | Selected streams/profile, runtime pins, pause/capacity controls, and terminal attempt state. |
| Prepared manifests and candidate arrays | Run-specific S3 prefix                     | Resumable inputs and outputs with hashes, counts, and completion markers.                    |
| Working files                           | Stage scratch storage                      | Disposable work that cannot replace verified S3 artifacts.                                   |
| Review tasks and corrected labels       | CVAT and its backing stores                | Editable human review linked to verified imported frames.                                    |
| Training exports and model metadata     | Explicit export and staged model artifacts | Separate provenance and approval from unreviewed candidates.                                 |

Full-frame masks remain `unreviewed_candidate` even after successful import. Ready for review
proves transfer and storage, not agronomic accuracy, exclusive class assignment, or training
fitness. Human corrections and reviewed exports are separate steps. M3M image seed imports use
their own source/storage/label contracts rather than the dense-video run lifecycle.

## Implementation boundaries

`cvat/semantic_launcher/jobs.py` owns the five stage manifests and runtime input settings. It
constructs commands, resources, mounts, credentials, and indexed work without client
operations. `cvat/semantic_launcher/kubernetes_runtime.py` owns Kubernetes clients, guarded Job
writes, status reads and required resource metadata. Routes, run reconciliation and YOLO
controls use that owner directly. `cvat/semantic_launcher/controller.py` owns S3 reads, stage
ordering, persisted controls and terminal attempt state. It is the only reader of the
`semantic-run-<id>` ConfigMaps, so the run list route and the reconciler use its
`run_identifiers`. The launcher routes and YOLO controls read runtime settings from the Job
owner directly.

`cvat/semantic_launcher/candidates.py` owns candidate markers, packed-array reads, dirt
derivation, and complete pre-import verification. `cvat/semantic_launcher/postprocess.py`
dispatches derivation and owns verification and completion publication.
`cvat/semantic_launcher/review_tasks.py` owns CVAT task readiness, safe empty-task recovery and
frame contracts. `cvat/semantic_launcher/review_masks.py` binds each stream for missing-mask
preparation and sampled pixel readback. The workflow verifies all prepared inputs before
publishing its verification summary and making CVAT writes. Both media and candidate stages
hash files through `common/io/file_hashes.py`. The launcher Dockerfile and maintained build
context include that shared owner.

The launcher composes the [run identity contract](cvat/semantic_launcher/contracts.py),
[Job builder](cvat/semantic_launcher/jobs.py), and
[controller](cvat/semantic_launcher/controller.py). The
[candidate dataset schema](config/vineyard-semantic-v2.dataset.yaml) and
[prompt profile](cvat/config/vineyard-semantic-launcher.prompts.json) own label and prompt
data. Architecture changes do not replace those executable contracts.

## Packages and deployment

CVAT Community uses Helm plus project-owned server adaptations. Its PostgreSQL, Redis,
ClickHouse, and Kvrocks stores retain separate deployment and recovery concerns. The
[CVAT operations guide](cvat/README.md#cvat-cluster-deployment) owns exact chart values, source
storage, SMTP, and replica handling.

FastAPI adapters expose SAM3/YOLO runtimes. PyTorch, Transformers, OpenCV, and Ultralytics
supply model execution. [SAM3 requirements](sam3_shim/requirements.txt),
[YOLO requirements](cvat/yolo26_shim/requirements.txt), and component Dockerfiles own package
sets. Each shim takes its model packages from a [constraints file](../dev/install/constraints/)
that the matching JupyterHub image also installs. JupyterHub images supply the separate
training and exploration environments.

GPU Jobs release devices when they finish. Persistent controls and artifact markers survive
individual Job lifetimes. Shared Kubernetes tools own image building, registry publication,
node policy, and diagnostics. The import-worker autoscaler uses the operations image and has
its own scheduled lifecycle. [The operations image procedure](cvat/README.md#operations-image)
owns its build and rollout commands.

## Related guides

- [Operator commands, deployment, scaling, and troubleshooting](README.md)
- [Dated trials and qualification limits](TRIALS.md)
- [Proposed capture-to-report workflow](WORKFLOW_PLAN.md)
- [Notebook profiles](../notebooks/README.md)
- [Media ingestion architecture](../ingestion/ARCHITECTURE.md)
