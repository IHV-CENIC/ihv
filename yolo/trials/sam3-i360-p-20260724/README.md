# Exact July 24 SAM3 trial scripts

These three files are the exact scripts that the July 24 SAM3 i360 trial Jobs loaded. Git held
no copy of these versions. The trial Jobs read them from ConfigMaps. On December 9 those
ConfigMaps were removed, because ConfigMaps carry only parameters.

| File          | ConfigMap and key                           | Maintained script                                                              |
| ------------- | ------------------------------------------- | ------------------------------------------------------------------------------ |
| `worker.py`   | `sam3-semantic-i360-p-worker`, `worker.py`  | [`sam3_dense_semantic_i360_p.py`](../../scripts/sam3_dense_semantic_i360_p.py) |
| `refine.py`   | `sam3-semantic-i360-p-refine`, `refine.py`  | [`refine_sam3_i360_canopy.py`](../../scripts/refine_sam3_i360_canopy.py)       |
| `v2_pilot.py` | `sam3-semantic-i360-p-v2-pilot`, `pilot.py` | [`sam3_i360_p_v2_pilot.py`](../../scripts/sam3_i360_p_v2_pilot.py)             |

The files are records, so lint and type checks skip this folder. Do not edit or run them. A
rerun of a trial needs its worker in a container image.
