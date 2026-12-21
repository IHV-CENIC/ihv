"""Load DA3 Metric Large for the scripts that prepare training overlays.

``depth_prior_prepare.py`` reads its depth output and ``sky_mask_prepare.py`` its sky output.
The runtime image has no Depth Anything 3, so both scripts run in the sky worker image, which
keeps DA3 and its weights in ``/opt/splat/sky-foundation``. Import this module flat, from the
folder of the script that uses it.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import os
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

MODEL = "da3metric-large"


def da3_predictor(
    weights: Path, output: Literal["depth", "sky"]
) -> Callable[[Image.Image], np.ndarray]:
    """Load DA3 Metric Large and return a predictor of one output map for each image.

    On a CPU, ``DA3_THREADS`` sets the thread count, which is 1 by default.

    Args:
        weights: Folder that holds ``model.safetensors``.
        output: Key of the DA3 prediction to return, ``depth`` or ``sky``.

    Returns:
        A function that maps one RGB image to a float32 array of its height and width. It
        raises ``ValueError`` when DA3 gives no ``output``.
    """
    import torch  # type: ignore[import-not-found]
    import torchvision.transforms.functional as tv  # type: ignore[import-not-found]
    from depth_anything_3.cfg import create_object, load_config  # type: ignore[import-not-found]
    from depth_anything_3.registry import MODEL_REGISTRY  # type: ignore[import-not-found]
    from safetensors.torch import load_file  # type: ignore[import-not-found]

    model = create_object(load_config(MODEL_REGISTRY[MODEL]))
    state = load_file(weights / "model.safetensors")
    model.load_state_dict({key.removeprefix("model."): value for key, value in state.items()})
    del state
    # PyTorch counts the cores of the host, not the limit of the container.
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(int(os.environ.get("DA3_THREADS", "1")))
    print(f"DA3_DEVICE {device} threads {torch.get_num_threads()}", flush=True)
    model = model.to(device).eval()

    def predict(rgb: Image.Image) -> np.ndarray:
        tensor = tv.normalize(tv.to_tensor(rgb), [0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        autocast = (
            torch.autocast("cuda", dtype=torch.float16)
            if device == "cuda"
            else contextlib.nullcontext()
        )
        with torch.inference_mode(), autocast:
            prediction = model(tensor[None, None].to(device))
        if output not in prediction:
            raise ValueError(f"DA3 gave no {output}, only {sorted(prediction)}")
        width, height = rgb.size
        return prediction[output].float().reshape(height, width).cpu().numpy()

    return predict
