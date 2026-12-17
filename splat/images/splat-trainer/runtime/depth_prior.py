"""Train splat depth against a verified monocular depth prior, such as DA3 Metric Large.

The term is one minus the Pearson correlation of the rendered depth and the prior, over the
RGB loss mask of each training view and the pixels that the splat already covers. Pearson
correlation ignores scale and shift, so a prior with a wrong scale still shapes the surfaces.

``SPLAT_DEPTH_PRIOR_JSON`` turns the term on for ``ns-train``. It names the prior overlay and
the image root of the scene, and it can change any value of ``DEFAULT_POLICY``. The overlay's
``ready.json`` binds each training view to a float16 depth array by SHA-256, and binds the
scene manifest. Splatfacto renders depth during training only with
``--pipeline.model.output-depth-during-training True``.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from common.io.file_hashes import sha256_file

READY_STATUS = "depth_prior_prepared"
DEFAULT_POLICY: dict[str, Any] = {"weight": 0.05, "alpha_minimum": 0.5, "min_pixels": 64}
TRAIN_MODULE = "nerfstudio.scripts.train"
EPSILON = 1e-12


def depth_policy(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the complete policy for a run, or raise ValueError for an invalid setting."""
    unknown = set(config) - set(DEFAULT_POLICY) - {"overlay", "image_root"}
    if unknown:
        raise ValueError(f"unknown depth prior settings: {sorted(unknown)}")
    if not config.get("overlay") or not config.get("image_root"):
        raise ValueError("the depth prior needs an overlay and an image_root")
    policy = {**DEFAULT_POLICY, **config}
    for key, low, high in (("weight", 0, 1), ("alpha_minimum", 0, 1)):
        value = policy[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number")
        inside = low < value <= high if key == "weight" else low <= value < high
        if not inside:
            raise ValueError(f"{key} is out of range: {value}")
    if type(policy["min_pixels"]) is not int or policy["min_pixels"] < 1:
        raise ValueError("min_pixels must be a whole number above zero")
    return policy


def read_overlay(overlay: Path, manifest: Path) -> dict[str, Path]:
    """Return the depth prior of each training view, checked against the overlay receipt."""
    proof = json.loads((overlay / "ready.json").read_text())
    if proof.get("status") != READY_STATUS:
        raise ValueError("the depth prior overlay is not prepared")
    if proof.get("manifest_sha256") != sha256_file(manifest):
        raise ValueError("the depth priors belong to another scene manifest")
    frames = json.loads(manifest.read_text())["frames"]
    train = {frame["image"] for frame in frames if frame["split"] == "train"}
    records = {row["image"]: row for row in proof["frames"] if row["split"] == "train"}
    if set(records) != train:
        raise ValueError("the depth priors do not cover the training views")
    priors = {}
    for name, record in records.items():
        path = overlay / record["depth"]
        if sha256_file(path) != record["sha256"]:
            raise ValueError(f"the depth prior differs from its record: {name}")
        priors[name] = path
    return priors


def row_prior(path: Path, shape: tuple[int, int]) -> np.ndarray:
    """Return one prior resized to a cached view, with zero where it has no usable depth."""
    values = np.load(path).astype(np.float32)
    usable = np.isfinite(values) & (values > 0)
    if not usable.any():
        raise ValueError(f"the depth prior has no usable depth: {path}")
    height, width = shape
    image = Image.fromarray(np.where(usable, values, 0).astype(np.float32), mode="F")
    resized = np.asarray(image.resize((width, height), Image.Resampling.BILINEAR))
    return np.ascontiguousarray(resized, dtype=np.float32)


def pearson_loss(depth: Any, prior: Any, weights: Any, min_pixels: int = 16) -> Any:
    """Return one minus the Pearson correlation over the weighted pixels.

    Accepts NumPy arrays and tensors. A view with fewer than ``min_pixels`` pixels gives zero.
    """
    count = weights.sum()
    total = count.clip(min=1)
    depth_mean = (depth * weights).sum() / total
    prior_mean = (prior * weights).sum() / total
    depth_centered = (depth - depth_mean) * weights
    prior_centered = (prior - prior_mean) * weights
    covariance = (depth_centered * prior_centered).sum()
    spread = ((depth_centered**2).sum() * (prior_centered**2).sum()).clip(min=EPSILON) ** 0.5
    return (1 - covariance / spread) * (count >= min_pixels)


def _detached(value: Any) -> Any:
    """Return a tensor without its gradient, or a NumPy array unchanged."""
    detach = getattr(value, "detach", None)
    return detach() if detach else value


def install(scene: Path, config: Mapping[str, Any]) -> dict[str, Any]:
    """Add the depth priors to the cached training rows and the term to the Splatfacto loss.

    Install it after the native cache loader, so it wraps the cached rows. Returns the number
    of bound training views and the policy.
    """
    import torch  # type: ignore[import-not-found]
    from nerfstudio.data.datamanagers.full_images_datamanager import (  # type: ignore[import-not-found]
        FullImageDatamanager,
    )
    from nerfstudio.models.splatfacto import SplatfactoModel  # type: ignore[import-not-found]

    policy = depth_policy(config)
    priors = read_overlay(Path(policy["overlay"]), scene / "manifest.json")
    image_root = scene / policy["image_root"]
    load_images = FullImageDatamanager._load_images
    loss_dict = SplatfactoModel.get_loss_dict

    def load(manager, split, cache_images_device):
        rows = load_images(manager, split, cache_images_device)
        if split != "train":
            return rows
        usable = 0
        filenames = manager.train_dataset.image_filenames
        for row, filename in zip(rows, filenames, strict=True):
            if "mask" not in row:
                raise ValueError("the depth prior needs the RGB loss masks of the cache")
            name = Path(filename).relative_to(image_root).as_posix()
            prior = row_prior(priors[name], tuple(row["image"].shape[:2]))
            row["depth_prior"] = torch.from_numpy(prior).unsqueeze(-1).pin_memory()
            usable += int((prior > 0).sum())
        bound = {"views": len(rows), "pixels": usable}
        print("DEPTH_PRIOR_BOUND", json.dumps(bound), flush=True)
        return rows

    def fit(model, value, rendered):
        if value.shape[:2] != rendered.shape[:2]:
            value = model._downscale_if_required(value)
        if value.shape[:2] != rendered.shape[:2]:
            raise ValueError("a depth prior does not match the rendered view")
        return value.to(rendered.device, non_blocking=True)

    announced = False

    def loss(model, outputs, batch, metrics_dict=None):
        nonlocal announced
        losses = loss_dict(model, outputs, batch, metrics_dict)
        if model.training:
            rendered = outputs.get("depth")
            if rendered is None:
                raise ValueError(
                    "the depth prior needs --pipeline.model.output-depth-during-training True"
                )
            prior = fit(model, batch["depth_prior"], rendered)
            mask = fit(model, batch["mask"], rendered) * 1.0 > 0.5
            covered = _detached(outputs["accumulation"]) > policy["alpha_minimum"]
            weights = mask & covered & (prior > 0)
            term = policy["weight"] * pearson_loss(
                rendered, prior, weights, policy["min_pixels"]
            )
            losses["depth_prior_loss"] = term
            if not announced:
                # One record shows that the first training step carries the term's gradient.
                active = {
                    "depth_prior_loss": float(term),
                    "pixels": int(weights.sum()),
                    "depth_has_gradient": bool(getattr(rendered, "requires_grad", False)),
                }
                print("DEPTH_PRIOR_ACTIVE", json.dumps(active), flush=True)
                announced = True
        return losses

    FullImageDatamanager._load_images = load
    SplatfactoModel.get_loss_dict = loss
    record = {"views": len(priors), "policy": policy}
    print("DEPTH_PRIOR_INSTALLED", json.dumps(record), flush=True)
    return record


def install_for_command(
    module: str, scene: Path, environ: Mapping[str, str]
) -> dict[str, Any] | None:
    """Install the depth prior for ``ns-train`` when ``SPLAT_DEPTH_PRIOR_JSON`` asks for it."""
    config = environ.get("SPLAT_DEPTH_PRIOR_JSON", "")
    if module != TRAIN_MODULE or not config:
        return None
    return install(scene, json.loads(config))
