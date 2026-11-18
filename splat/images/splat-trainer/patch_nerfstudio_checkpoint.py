"""Preserve native checkpoint bindings and the total resumed iteration target.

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
import textwrap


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


def patch_nerfstudio_iteration_bound(target: Path) -> bool:
    """Keep a resumed native run within its configured total training steps."""
    source = target.read_text(encoding="utf-8")
    tree = ast.parse(source)
    methods = [
        method
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Trainer"
        for method in node.body
        if isinstance(method, ast.FunctionDef) and method.name == "train"
    ]
    if len(methods) != 1:
        raise ValueError("unrecognized native trainer iteration implementation")
    method = methods[0]
    lines = source.splitlines(keepends=True)
    body = "".join(lines[method.lineno - 1 : method.end_lineno])
    legacy = "range(self._start_step, self._start_step + num_iterations)"
    fixed = "range(self._start_step, num_iterations)"
    guard_source = """if self._start_step > self.config.max_num_iterations:
    raise ValueError("Saved checkpoint exceeds configured total iteration target")
if self._start_step == self.config.max_num_iterations:
    self.step = self._start_step - 1
    self._after_train()
    return
"""
    first = method.body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        first = method.body[1]
    prefix = re.match(r"[ \t]*", lines[first.lineno - 1])
    assert prefix is not None
    indent = prefix.group()
    guard = textwrap.indent(guard_source, indent)
    if body.count(fixed) == 1 and legacy not in body and guard in body:
        return False
    if body.count(legacy) != 1 or fixed in body or guard in body:
        raise ValueError("unrecognized native trainer iteration bound")
    insertion = sum(len(line) for line in lines[method.lineno - 1 : first.lineno - 1])
    changed_body = body[:insertion] + guard + body[insertion:]
    changed = (
        "".join(lines[: method.lineno - 1])
        + changed_body.replace(legacy, fixed)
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
    installed = target is None
    if installed:
        spec = importlib.util.find_spec("nerfstudio")
        if spec is None or spec.origin is None:
            raise RuntimeError("Nerfstudio must be installed before checkpoint repair")
        target = Path(spec.origin).parent / "models" / "splatfacto.py"
    changed = patch_nerfstudio_checkpoint(target)
    print(f"Nerfstudio checkpoint restore: {'patched' if changed else 'already compatible'}")
    if installed:
        trainer = target.parent.parent / "engine" / "trainer.py"
        changed = patch_nerfstudio_iteration_bound(trainer)
        status = "patched" if changed else "already compatible"
        print(f"Nerfstudio total iteration bound: {status}")


if __name__ == "__main__":
    main()
