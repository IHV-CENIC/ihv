"""Train splat opacity against verified sky masks, with an optional silhouette trimap.

The sky term pulls the accumulated opacity of each training view toward zero on its verified
sky pixels. The silhouette terms act beside the sky edge. One pulls opacity toward zero in a
band inside the sky mask. The other pushes opacity up to a minimum on safe foreground near the
sky. A thin band just outside the sky mask leaves the RGB loss, because its pixels mix sky and
foliage. A silhouette weight of zero turns its term off, and an uncertain band of zero pixels
keeps the whole RGB mask.

``SPLAT_SKY_LOSS_JSON`` turns the losses on for ``ns-train``. It names the mask overlay and the
image root of the scene, and it can change any value of ``DEFAULT_POLICY``. A relative path is
in the scene folder, so a profile can name ``input/sky`` and ``input/images_2``. The overlay's
``ready.json`` binds each training view to a binary sky mask by SHA-256, and binds the scene
manifest. The training cache must already keep the sky pixels out of the RGB loss mask.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from common.io.file_hashes import sha256_file

READY_STATUS = "sky_loss_masks_prepared"
DEFAULT_POLICY: dict[str, Any] = {
    "sky_weight": 0.05,
    "edge_weight": 0.08,
    "foreground_weight": 0.06,
    "foreground_minimum": 0.9,
    "edge_pixels": 8,
    "uncertain_pixels": 3,
    "near_pixels": 15,
    "blue_margin": 10,
}
MASK_KEYS = ("sky", "edge", "foreground")
TRAIN_MODULE = "nerfstudio.scripts.train"


def sky_policy(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the complete policy for a run, or raise ValueError for an invalid setting."""
    unknown = set(config) - set(DEFAULT_POLICY) - {"overlay", "image_root"}
    if unknown:
        raise ValueError(f"unknown sky loss settings: {sorted(unknown)}")
    if not config.get("overlay") or not config.get("image_root"):
        raise ValueError("the sky loss needs an overlay and an image_root")
    policy = {**DEFAULT_POLICY, **config}
    # The sky term and the opacity floor must be on. A silhouette weight of zero is off.
    for key, optional in (
        ("sky_weight", False),
        ("foreground_minimum", False),
        ("edge_weight", True),
        ("foreground_weight", True),
    ):
        value = policy[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number")
        if not (0 <= value < 1 if optional else 0 < value <= 1):
            raise ValueError(f"{key} is out of range: {value}")
    for key in ("edge_pixels", "uncertain_pixels", "near_pixels", "blue_margin"):
        if type(policy[key]) is not int or policy[key] < (1 if key == "edge_pixels" else 0):
            raise ValueError(f"{key} must be a whole number of pixels")
    if policy["near_pixels"] <= policy["uncertain_pixels"]:
        raise ValueError("near_pixels must reach past the uncertain band")
    return policy


def grow(mask: np.ndarray, radius: int) -> np.ndarray:
    """Dilate a binary mask by a square of side ``2 * radius + 1``, with replicated borders."""
    width = radius * 2 + 1
    for _ in range(2):
        padded = np.pad(mask, ((0, 0), (radius + 1, radius)), mode="edge")
        prefix = padded.cumsum(axis=1, dtype=np.int32)
        mask = (prefix[:, width:] != prefix[:, :-width]).T
    return np.ascontiguousarray(mask)


def silhouette_masks(
    sky: np.ndarray, valid: np.ndarray, rgb: np.ndarray, policy: Mapping[str, Any]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the sky-edge band, the uncertain band and the safe foreground near the sky.

    Safe foreground lies in the RGB mask near the sky, outside the uncertain band, and is not
    bright blue, so a sky pixel that the mask missed gets no push toward full opacity.
    """
    interior = ~grow(~sky, policy["edge_pixels"])
    uncertain = grow(sky, policy["uncertain_pixels"]) & ~sky
    near = grow(sky, policy["near_pixels"])
    color = rgb.astype(np.int16)
    blue = color[..., 2] > color[..., :2].max(axis=-1) + policy["blue_margin"]
    return sky & ~interior, uncertain, valid & near & ~uncertain & ~blue


def read_overlay(overlay: Path, manifest: Path) -> dict[str, Path]:
    """Return the sky mask of each training view, checked against the overlay receipt."""
    proof = json.loads((overlay / "ready.json").read_text())
    if proof.get("status") != READY_STATUS:
        raise ValueError("the sky mask overlay is not prepared")
    if proof.get("manifest_sha256") != sha256_file(manifest):
        raise ValueError("the sky masks belong to another scene manifest")
    frames = json.loads(manifest.read_text())["frames"]
    train = {frame["image"] for frame in frames if frame["split"] == "train"}
    records = {row["image"]: row for row in proof["frames"] if row["split"] == "train"}
    if set(records) != train:
        raise ValueError("the sky masks do not cover the training views")
    masks = {}
    for name, record in records.items():
        path = overlay / record["sky"]
        if sha256_file(path) != record["sha256"]:
            raise ValueError(f"the sky mask differs from its record: {name}")
        masks[name] = path
    return masks


def sky_row_masks(
    path: Path, rgb: np.ndarray, valid: np.ndarray, policy: Mapping[str, Any]
) -> dict[str, np.ndarray]:
    """Return the sky, RGB, sky-edge and foreground masks of one cached training view."""
    height, width = rgb.shape[:2]
    with Image.open(path) as frame:
        mask = frame.convert("L").resize((width, height), Image.Resampling.NEAREST)
        values = np.asarray(mask)
    if not np.isin(values, (0, 255)).all():
        raise ValueError(f"the sky mask is not binary: {path}")
    sky = values == 255
    if (sky & valid).any():
        raise ValueError(f"sky pixels lie inside the RGB loss mask: {path}")
    edge, uncertain, foreground = silhouette_masks(sky, valid, rgb, policy)
    keep = valid & ~uncertain
    if not keep.any():
        raise ValueError(f"the uncertain band leaves no RGB pixel: {path}")
    return {"sky": sky, "rgb": keep, "edge": edge, "foreground": foreground}


def _masked_mean(values: Any, weights: Any) -> Any:
    """Average values over the weights, and give zero for an empty mask, without a branch."""
    return (values * weights).sum() / weights.sum().clip(min=1)


def sky_loss_terms(alpha: Any, masks: Mapping[str, Any], policy: Mapping[str, Any]) -> dict:
    """Weight the opacity terms of one rendered view. Accepts NumPy arrays and tensors."""
    terms = {"sky_alpha_loss": policy["sky_weight"] * _masked_mean(alpha, masks["sky"])}
    if policy["edge_weight"]:
        terms["sky_silhouette"] = policy["edge_weight"] * _masked_mean(alpha, masks["edge"])
    if policy["foreground_weight"]:
        missing = (policy["foreground_minimum"] - alpha).clip(min=0)
        terms["foreground_silhouette"] = policy["foreground_weight"] * _masked_mean(
            missing, masks["foreground"]
        )
    return terms


def install(scene: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    """Add the sky masks to the cached training rows and the terms to the Splatfacto loss.

    Install it after the native cache loader, so it wraps the cached rows. Returns the number
    of bound training views and the policy.
    """
    import torch  # type: ignore[import-not-found]
    from nerfstudio.data.datamanagers.full_images_datamanager import (  # type: ignore[import-not-found]
        FullImageDatamanager,
    )
    from nerfstudio.models.splatfacto import SplatfactoModel  # type: ignore[import-not-found]

    policy = sky_policy(config)
    masks = read_overlay(scene / policy["overlay"], scene / "manifest.json")
    image_root = scene / policy["image_root"]
    load_images = FullImageDatamanager._load_images
    loss_dict = SplatfactoModel.get_loss_dict

    def load(manager, split, cache_images_device):
        rows = load_images(manager, split, cache_images_device)
        if split != "train":
            return rows
        totals = dict.fromkeys(MASK_KEYS, 0)
        filenames = manager.train_dataset.image_filenames
        for row, filename in zip(rows, filenames, strict=True):
            if "mask" not in row:
                raise ValueError("the sky loss needs the RGB loss masks of the training cache")
            name = Path(filename).relative_to(image_root).as_posix()
            bound = sky_row_masks(
                masks[name], row["image"].numpy(), row["mask"].numpy()[..., 0], policy
            )
            row["mask"] = torch.from_numpy(bound.pop("rgb")).unsqueeze(-1).pin_memory()
            for key, mask in bound.items():
                row[f"sky_loss_{key}"] = torch.from_numpy(mask).unsqueeze(-1).pin_memory()
                totals[key] += int(mask.sum())
        print("SKY_LOSS_BOUND", json.dumps({"views": len(rows), **totals}), flush=True)
        return rows

    def fit(model, mask, alpha):
        if mask.shape[:2] != alpha.shape[:2]:
            mask = model._downscale_if_required(mask)
        if mask.shape[:2] != alpha.shape[:2]:
            raise ValueError("a sky mask does not match the rendered view")
        return mask.to(alpha.device, non_blocking=True)

    announced = False

    def loss(model, outputs, batch, metrics_dict=None):
        nonlocal announced
        losses = loss_dict(model, outputs, batch, metrics_dict)
        if model.training:
            alpha = outputs["accumulation"]
            fitted = {key: fit(model, batch[f"sky_loss_{key}"], alpha) for key in MASK_KEYS}
            terms = sky_loss_terms(alpha, fitted, policy)
            losses.update(terms)
            if not announced:
                # One record shows that the first training step carries each term's gradient.
                active = {key: float(value) for key, value in terms.items()}
                active["alpha_has_gradient"] = bool(getattr(alpha, "requires_grad", False))
                print("SKY_LOSS_ACTIVE", json.dumps(active), flush=True)
                announced = True
        return losses

    FullImageDatamanager._load_images = load
    SplatfactoModel.get_loss_dict = loss
    record = {"views": len(masks), "policy": policy}
    print("SKY_LOSS_INSTALLED", json.dumps(record), flush=True)
    return record


def install_for_command(
    module: str, scene: Path, environ: Mapping[str, str]
) -> dict[str, Any] | None:
    """Install the sky losses for ``ns-train`` when ``SPLAT_SKY_LOSS_JSON`` asks for them."""
    config = environ.get("SPLAT_SKY_LOSS_JSON", "")
    if module != TRAIN_MODULE or not config:
        return None
    return install(scene, json.loads(config))
