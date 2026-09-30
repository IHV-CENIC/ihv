# SAM3 node exclusion review, September 30, 2026

Seven maintained SAM3 Job manifests and the semantic launcher exclude
`hcc-nrp-shor-c5809.unl.edu` and `hcc-nrp-shor-c6017.unl.edu`. Both nodes currently report
`Ready=True`, have `NVIDIA-A10` GPUs, and carry the `us-central` compute label. Each has a
`nvidia.com/gpu=Exists:PreferNoSchedule` taint. A Ready status does not verify SAM3 inference.

The SAM3 dirt Job also excludes `node-1-1.sdsc.optiputer.net`. That node currently reports
`Ready=True` with an `NVIDIA-A100-SXM4-80GB` GPU in `us-west`. The checked-in manifests and
their original commits do not record why any of these nodes were excluded. No current IHV Pod
on them provides a SAM3 or dirt Job check. Keep the existing exclusions while their causes and
workload behavior remain unknown. The node registry now owns the eight YAML lists. The semantic
launcher has the two A10 names in its Job template.

Review by October 7. Before removing a name, run a bounded SAM3 Job with the maintained image
and model on that node. Verify model load, GPU memory, output checksums, and Job completion.
Then compare the result with a healthy control node. Record the result and update the registry
and launcher together. This review did not run a GPU Job or change live SAM3 placement.
