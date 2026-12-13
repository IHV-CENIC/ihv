"""Load the qualified prebuilt gsplat CUDA extension, and refuse a run-time compile.

The trainer worker calls this before training, and the image build calls it without a GPU.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from pathlib import Path
from typing import Any

# The CUDA library of the v1.4.0 release wheel gsplat-1.4.0+pt21cu118 for cp310.
QUALIFIED_EXTENSION_SHA256 = "90505a67373880ca6d265616d8643bd0b48b992bb7be42ad34cbd7aff79a84e6"


class UnqualifiedExtensionError(RuntimeError):
    """The importable gsplat lacks the prebuilt extension, compiles one, or has another."""


def _deny_jit(*args: object, **kwargs: object) -> None:
    raise UnqualifiedExtensionError("Qualified gsplat wheel must not invoke JIT compilation")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load_qualified_extension() -> Path:
    """Import gsplat with JIT compilation denied, and return its verified CUDA library."""
    extension: Any = importlib.import_module("torch.utils.cpp_extension")
    extension.load = _deny_jit
    backend = importlib.import_module("gsplat.cuda._backend")
    if backend._C is None:
        raise UnqualifiedExtensionError("gsplat has no compiled CUDA extension")
    library = Path(backend._C.__file__)
    found = _file_sha256(library)
    if found != QUALIFIED_EXTENSION_SHA256:
        raise UnqualifiedExtensionError(
            f"gsplat extension {library} has SHA-256 {found}, "
            f"not the qualified {QUALIFIED_EXTENSION_SHA256}"
        )
    return library


def check_forward_backward() -> None:
    """Rasterize two Gaussians on the GPU and require finite pixels and gradients."""
    import gsplat  # type: ignore[import-not-found]
    import torch  # type: ignore[import-not-found]

    means = torch.tensor([[0.0, 0.0, 3.0], [0.2, 0.0, 3.0]], device="cuda", requires_grad=True)
    quats = torch.tensor([[1.0, 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0]], device="cuda")
    scales = torch.full((2, 3), 0.1, device="cuda")
    opacities = torch.full((2,), 0.8, device="cuda")
    colors = torch.tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], device="cuda")
    viewmats = torch.eye(4, device="cuda")[None]
    intrinsics = torch.tensor(
        [[[30.0, 0.0, 16.0], [0.0, 30.0, 16.0], [0.0, 0.0, 1.0]]], device="cuda"
    )
    rgb, alpha, _ = gsplat.rasterization(
        means, quats, scales, opacities, colors, viewmats, intrinsics, 32, 32
    )
    if not (torch.isfinite(rgb).all() and alpha.max() > 0):
        raise UnqualifiedExtensionError("gsplat rasterization gave no finite visible pixels")
    rgb.sum().backward()
    if means.grad is None or not torch.isfinite(means.grad).all():
        raise UnqualifiedExtensionError("gsplat rasterization gave no finite gradients")
    torch.cuda.synchronize()


def main(argv: list[str] | None = None) -> None:
    """Print the loaded extension, after one GPU pass when asked."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--gpu", action="store_true", help="also run one forward and backward pass on the GPU"
    )
    args = parser.parse_args(argv)
    library = load_qualified_extension()
    import gsplat

    result: dict[str, object] = {
        "status": "qualified_extension_loaded_without_jit",
        "gsplat": gsplat.__version__,
        "library": str(library),
        "extension_sha256": _file_sha256(library),
    }
    if args.gpu:
        check_forward_backward()
        import torch

        result.update(
            status="gpu_forward_backward_passed",
            device=torch.cuda.get_device_name(0),
            capability=list(torch.cuda.get_device_capability(0)),
        )
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
