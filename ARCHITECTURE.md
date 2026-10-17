# IHV architecture

## Ownership

Project folders own their runtime code, manifests, and maintained guides. `dev/` owns shared
development tools. `k8s/` owns shared Kubernetes tools and build contracts. `tmp/tasks/`
retains task records and cited evidence. See [the repository guide](README.md) for project
entry points. The Map application has [its own architecture guide](map/ARCHITECTURE.md).

## Review image publication

The root `.gitlab-ci.yml` starts publication jobs after default-branch pushes. One GitLab
resource group serializes image builds across pushes. `dev/image_push_pipeline.py` owns the
image catalog, input hashes, tag reuse, and review receipts. It calls the runtime, Dagster,
frontend, MCP, and CVAT builders. Each builder owns its context selection and native Kubernetes
build sequence.

The planner exports the canonical context before it selects a content tag. It hashes context
paths, bytes, modes, links, builder recipes, native templates, and supported overrides. An
authenticated registry manifest permits reuse of an existing tag. Only a manifest 404 permits a
new build. The builder uploads the context through the AWS CLI and runs the existing Kaniko and
publisher Jobs. The planner then reads the registry digest and writes a receipt for review. It
leaves application deployment to the existing project deployment commands.

The project-owned runner uses two namespace service accounts. Its manager creates CI job Pods.
Those Pods submit native build Jobs with mounted credentials. The builders use the namespace's
existing S3 and registry Secrets. The prepared [runner configuration](k8s/ci/README.md)
includes namespace Roles and a paused project registration. Installing the runner remains a
separate operation. See [setup and catalog limits](dev/README.md#review-image-pipeline) and
[the qualification record](tmp/tasks/dev/image-push-pipeline-2026-10-16/README.md).
