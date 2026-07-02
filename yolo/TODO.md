# YOLO - Tasklist

<!-- working-on: Priority Tasks - mirror sam3 from https://huggingface.co/facebook/sam3 to s3:/ihv-cenic/models/sam3 and wire into cvat deployment -->

## Priority Tasks

- [x] deploy CVAT to cluster in ihv-cenic namespace; see
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      and
      <https://docs.cvat.ai/docs/administration/community/advanced/k8s_deployment_with_helm/#deployment>
      for reference

- [/] mirror sam3 from <https://huggingface.co/facebook/sam3> to s3:/ihv-cenic/models/sam3 and
      wire into cvat deployment; refer to
      <https://docs.cvat.ai/docs/administration/community/advanced/installation_automatic_annotation/>
  - [x] mirrored SAM3 in-cluster to `s3://ihv-cenic/models/sam3/`
  - [x] installed standalone `cvat-nuclio` Helm release in `ihv-cenic` with dashboard API running
  - [x] added a custom `cvat-sam3-shim` service that exposes CVAT's Nuclio-compatible
        function API and runs SAM3 directly from the mirrored S3 model cache
  - [x] wired CVAT serverless annotation to `cvat-sam3-shim` and verified CVAT's
        `LambdaGateway` can list and invoke `pth-facebookresearch-sam3` in-cluster
  - [/] live CVAT Nuclio rollout is blocked until a cluster admin applies the CRDs from
        `yolo/scripts/render_nuclio_crds.sh`

- [ ] create a YOLO container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [ ] configure it to mount the cvat and ihv-cenic cephfs volumes for data access

- [ ] create a SAM3 container and jupyter notebook for training and inference; add to the
      ihv-cenic jupyterhub deployment
  - [ ] configure it to mount the cvat and ihv-cenic/IHV_UPLOAD s3 for data access (or
        corresponding cephfs volumes if necessary)
  - [ ] use hf credentials to access model <https://huggingface.co/facebook/sam3>
