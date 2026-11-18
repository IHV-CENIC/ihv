"""Preserve Gaussian parameter references during native checkpoint restoration.

The pinned Nerfstudio model replaces Parameter objects when it restores a larger
Gaussian set. Optimizers already reference the original objects at that point.
Resize their data instead, so native optimizer-state loading keeps the binding.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
from pathlib import Path
import re


LEGACY = re.compile(
    r"^([ \t]+)self\.gauss_params\[name\] = "
    r"torch\.nn\.Parameter\(torch\.zeros\(new_shape, device=self\.device\)\)[ \t]*$",
    re.M,
)
REPLACEMENT = (
    r"\1self.gauss_params[name].grad = None\n"
    r"\1self.gauss_params[name].data = torch.zeros(new_shape, device=self.device)"
)


def patch_nerfstudio_checkpoint(target: Path) -> bool:
    """Repair the qualified restore method and reject unknown native variants."""
    source = target.read_text(encoding="utf-8")
    tree = ast.parse(source)
    methods = [
        method
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "SplatfactoModel"
        for method in node.body
        if isinstance(method, ast.FunctionDef) and method.name == "load_state_dict"
    ]
    if len(methods) != 1:
        raise ValueError("unrecognized Gaussian checkpoint restore implementation")
    method = methods[0]
    lines = source.splitlines(keepends=True)
    body = "".join(lines[method.lineno - 1 : method.end_lineno])
    compatible = re.compile(
        r"^([ \t]+)self\.gauss_params\[name\]\.grad = None\n"
        r"\1self\.gauss_params\[name\]\.data = "
        r"torch\.zeros\(new_shape, device=self\.device\)[ \t]*$",
        re.M,
    )
    if len(compatible.findall(body)) == 1 and not LEGACY.search(body):
        return False
    if len(LEGACY.findall(body)) != 1 or compatible.search(body):
        raise ValueError("unrecognized Gaussian checkpoint parameter replacement")
    changed = (
        "".join(lines[: method.lineno - 1])
        + LEGACY.sub(REPLACEMENT, body)
        + "".join(lines[method.end_lineno :])
    )
    ast.parse(changed)
    target.write_text(changed, encoding="utf-8")
    return True


def main() -> None:
    """Patch installed Nerfstudio or an explicit qualified source file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, nargs="?")
    target = parser.parse_args().target
    if target is None:
        spec = importlib.util.find_spec("nerfstudio")
        if spec is None or spec.origin is None:
            raise RuntimeError("Nerfstudio must be installed before checkpoint repair")
        target = Path(spec.origin).parent / "models" / "splatfacto.py"
    changed = patch_nerfstudio_checkpoint(target)
    print(f"Nerfstudio checkpoint restore: {'patched' if changed else 'already compatible'}")


if __name__ == "__main__":
    main()
