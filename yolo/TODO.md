<!-- working-on: i launched the yolo-jupyterhub container and the notebooks aren't visible in the jupyterhub interface; investigate and fix -->
# YOLO - Tasklist

## Priority Tasks

- [x] make Insta360 `.insv` source files task-ready in CVAT: register the MP4 container MIME type
      and expose the authoritative IHV CephFS source hierarchy read-only to the server and workers

- [x] i launched the yolo-jupyterhub container and the notebooks aren't visible in the
      jupyterhub interface; investigate and fix
  - The rebuilt and published image packages all three tracked workflows in
    `/usr/local/share/ihv-notebooks`; its single-user startup command links that directory to
    `/home/jovyan/ihv-notebooks` for JupyterLab. The live baseline-resource smoke Pod verified
    every notebook, required package, `jupyterhub-singleuser`, and both data mounts.
  - There was no live single-user YOLO Pod to stop and respawn. Existing user servers should be
    respawned once to pick up the immutable image contents; the profile always pulls `latest`.

- [ ] Add a CVAT source-stream selection and deterministic extraction workflow for multi-stream
      MP4 and Insta360 inputs.
  - Keep CVAT upstream: provide a companion ingest wizard that lists `ffprobe` video streams,
    previews a selected stream, and creates one reproducible CVAT task per selected output.
  - Run extraction in a bounded Kubernetes Job from the read-only
    `/home/django/share/IHV_UPLOAD/...` source mount to CVAT-owned writable storage. Record the
    source identity, stream index, ffprobe metadata, command profile, output digest, and CVAT
    task ID in a manifest so the derived video is auditable and safely reusable.

- [x] Reduce CVAT's idle resource footprint without weakening active annotation capacity.
  - Helm revision 21 keeps the server and persistent chunk/export workers at the 1-CPU/2-GiB
    baseline. The singular import worker uses 1 CPU/8 GiB because the default two concurrent
    36-frame chunks for a 3840x3840 I360 video OOM-killed its former 2-GiB process. The server's
    colocated nginx sidecar is budgeted so the full Pod requests 1 CPU/2 GiB and limits itself to
    1.2 CPU/2.4 GiB; the `.insv` startup hook uses the standard MIME registry without importing
    CVAT before Django is ready; and SAM3 stays at zero until explicitly scaled for an annotation
    session.

- [x] Keep task pages readable while a large CVAT video import is still assigning its media type.
  - CVAT 2.69's `data/meta` handler left its local `media` variable undefined during this transient
    state, returning HTTP 500 even though the import RQ worker remained healthy. The tracked
    startup hook now returns valid empty metadata only for that exact state and preserves DRF
    action routing; server-only Helm revision 21 rolled the API without interrupting the active
    import worker.

- [x] deploy CVAT to cluster in ihv-cenic namespace; see
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      and
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      for reference

- [x] mirror sam3 from <https://huggingface.co/facebook/sam3> to s3:/ihv-cenic/_cvat/models/sam3 and
      wire into cvat deployment; refer to
      <https://docs.cvat.ai/docs/administration/community/advanced/installation_automatic_annotation/>
  - [x] mirrored SAM3 in-cluster to `s3://ihv-cenic/_cvat/models/sam3/`
  - [x] installed standalone `cvat-nuclio` Helm release in `ihv-cenic` with dashboard API
        running
  - [x] kept the deployed CVAT/SAM3 workaround as the active annotation path
  - [x] closed the native Nuclio cutover follow-up; revisit it only if cluster support is added
  - [x] moved the canonical model prefix to `s3://ihv-cenic/_cvat/models/sam3/` and retained
        versioned delete markers at the former `models/sam3/` keys
  - [x] restored the tracked shim source, image Dockerfile, deployment manifest, and CVAT
        serverless endpoint configuration
  - [x] mounted `ihv-data-cephfs` and `cvat-backend-data` read-only in the shim, synchronized the
        model directly from S3 to node-local storage, and excluded incompatible pre-sm_75 GPUs
  - [x] validated CVAT-to-shim discovery and a live box-prompt SAM3 mask invocation

- [x] create a YOLO container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [x] configured it to mount the CVAT and IHV CephFS volumes for data access
  - [x] built and published `yolo-jupyterhub:latest` in-cluster
  - [x] deployed the profile through the live `jhub` Helm release
  - [x] validated the image packages and mounted paths with `pod/yolo-jh-env-check`
  - [x] referred to
        <https://docs.ultralytics.com/integrations/jupyterlab#how-do-i-handle-common-issues-when-working-with-jupyterlab-and-yolo26>
        and update/enhance the notebook with anything useful for training and inference
  - [x] added this notebook <train-yolov8-object-detection-on-custom-dataset.ipynb> to the
        JupyterHub deployment; confirm all dependencies are installed and the notebook runs
        successfully
  - [x] added this notebook
        <https://www.kaggle.com/code/glennjocherultralytics/ultralytics-yolov8-notebook> to the
        JupyterHub deployment; confirm all dependencies are installed and the notebook runs
        successfully

- [x] create a SAM3 container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [x] configured it to mount the CVAT and IHV CephFS data paths for data access
  - [x] mounted the namespace `huggingface-token` Secret for gated
        <https://huggingface.co/facebook/sam3> access
  - [x] built and published `sam3-jupyterhub:latest` in-cluster
  - [x] deployed the profile through the live `jhub` Helm release
  - [x] validated the image packages, AutoModel/AutoProcessor imports, mounted paths, and token
        file with `pod/sam3-jh-env-check`
