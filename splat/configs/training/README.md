# Native training profiles

These YAML files contain reusable training-flag overlays. They are not complete scene requests.
Production capture scenes remain under `../scenes/`, with their immutable images and scene
inputs. Keep training profiles out of that production scene inventory.

Load a profile through the existing environment loader before calling a native training owner:

```bash
source splat/scripts/load_yaml_env.sh
load_yaml_env splat/configs/training/fast-patch-quality.yaml
```

`fast-patch-diagnostic.yaml` defines the short half-resolution comparison. The quality profile
defines the accepted full-resolution 4k recipe. Geometry, frame membership, masks, placement
and resource admission remain separate inputs.

For a prepared scoped scene, append `--masks-path input/masks` to `NS_TRAIN_ARGS`. This flag
belongs to the `colmap` parser options, after the trainer options. To continue training, set
the total iteration target and restore the verified checkpoint and optimizer. Preserve the
remaining refinement schedule. Do not interpret an 8k total target as 8,000 additional steps.
