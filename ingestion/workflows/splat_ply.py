"""Audit standard uncompressed SH3 Gaussian PLY files without loading their payloads."""

from __future__ import annotations
from pathlib import Path
import numpy as np
from common.io.file_hashes import sha256_file


def gaussian_ply(path: Path) -> np.memmap:
    """Return a named-column memory map after checking the complete SH3 payload contract."""
    path = Path(path)
    names = []
    count = None
    with path.open("rb") as f:
        if (
            f.readline() != b"ply\n"
            or f.readline().strip() != b"format binary_little_endian 1.0"
        ):
            raise ValueError("Expected an uncompressed little-endian Gaussian PLY")
        while True:
            line = f.readline()
            if not line or f.tell() > 65536:
                raise ValueError("Missing bounded PLY header")
            parts = line.decode("ascii").strip().split()
            if parts[:2] == ["element", "vertex"]:
                count = int(parts[2])
            elif parts[:1] == ["element"]:
                raise ValueError("Unexpected non-Gaussian PLY element")
            elif parts[:1] == ["property"]:
                if len(parts) != 3 or parts[1] != "float":
                    raise ValueError("Expected float32 Gaussian columns")
                names.append(parts[2])
            elif parts == ["end_header"]:
                break
        offset = f.tell()
    required = {
        "x",
        "y",
        "z",
        "opacity",
        *[f"f_dc_{i}" for i in range(3)],
        *[f"f_rest_{i}" for i in range(45)],
        *[f"scale_{i}" for i in range(3)],
        *[f"rot_{i}" for i in range(4)],
    }
    if (
        count is None
        or count <= 0
        or len(set(names)) != len(names)
        or not required <= set(names)
    ):
        raise ValueError("Missing positive-count SH3 Gaussian schema")
    if set(names) - required not in [set(), {"nx", "ny", "nz"}]:
        raise ValueError("Unexpected Gaussian columns")
    if path.stat().st_size != offset + count * len(names) * 4:
        raise ValueError("Truncated or trailing Gaussian payload")
    return np.memmap(
        path, dtype=[(n, "<f4") for n in names], mode="r", offset=offset, shape=(count,)
    )


def audit_gaussian_ply(path: Path) -> dict:
    """Check finite geometry, orientation and color and return a hash-bound file receipt."""
    data = gaussian_ply(path)
    names = data.dtype.names
    assert names is not None
    for name in names:
        if not np.isfinite(data[name]).all():
            raise ValueError("Nonfinite Gaussian column: " + name)
    norms = np.zeros(len(data), dtype="f8")
    for i in range(4):
        norms += data[f"rot_{i}"].astype("f8") ** 2
    if not (norms > 1e-12).all():
        raise ValueError("Gaussian orientation cannot be normalized")
    return {
        "path": str(path),
        "bytes": Path(path).stat().st_size,
        "sha256": sha256_file(Path(path)),
        "gaussians": len(data),
        "sh_degree": 3,
        "orientation_unit_length": bool(np.allclose(norms, 1, atol=2e-4, rtol=0)),
        "orientation_norm_range": [float(np.sqrt(norms.min())), float(np.sqrt(norms.max()))],
        "opacity_logit_range": [float(data["opacity"].min()), float(data["opacity"].max())],
    }
