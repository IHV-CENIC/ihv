# YOLO - Tasklist

## Priority Tasks

- [ ] investigate the source of this error: Create Task Task #1 Started by ordingj on Jul 2nd
      26, 14:00 ValueError: No media data found

- [ ] i launched the yolo-jupyterhub container and the notebooks aren't visible in the
      jupyterhub interface; investigate and fix

- [x] deploy CVAT to cluster in ihv-cenic namespace; see
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      and
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      for reference

- [x] mirror sam3 from <https://huggingface.co/facebook/sam3> to s3:/ihv-cenic/models/sam3 and
      wire into cvat deployment; refer to
      <https://docs.cvat.ai/docs/administration/community/advanced/installation_automatic_annotation/>
  - [x] mirrored SAM3 in-cluster to `s3://ihv-cenic/models/sam3/`
  - [x] installed standalone `cvat-nuclio` Helm release in `ihv-cenic` with dashboard API
        running
  - [x] added a custom `cvat-sam3-shim` service that exposes CVAT's Nuclio-compatible function
        API and runs SAM3 directly from the mirrored S3 model cache
  - [x] wired CVAT serverless annotation to `cvat-sam3-shim` and verified CVAT's
        `LambdaGateway` can list and invoke `pth-facebookresearch-sam3` in-cluster
  - [x] documented that live CVAT Nuclio rollout remains blocked until a cluster admin applies
        the CRDs from `yolo/scripts/render_nuclio_crds.sh`; CVAT currently uses the SAM3 shim
        path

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
