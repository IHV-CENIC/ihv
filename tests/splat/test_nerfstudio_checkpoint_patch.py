"""Verify checkpoint patch behavior before native Torch/Gaussian qualification."""

from __future__ import annotations

from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest


PATCH = (
    Path(__file__).resolve().parents[2]
    / "splat/images/splat-trainer/patch_nerfstudio_checkpoint.py"
)
SOURCE = """class SplatfactoModel(Base):
    def load_state_dict(self, state, **kwargs):
        newp = state["means"][0]
        for name, param in self.gauss_params.items():
            new_shape = (newp,) + param.shape[1:]
            NATIVE_RESET
        return super().load_state_dict(state, **kwargs)
"""
SOURCE = SOURCE.replace(
    "NATIVE_RESET",
    "self.gauss_params[name] = torch.nn.Parameter(torch.zeros(new_shape, device=self.device))",
)


def patch(target):
    return runpy.run_path(str(PATCH))["patch_nerfstudio_checkpoint"](target)


def test_checkpoint_resize_keeps_optimizer_references_and_restored_values(tmp_path):
    """Existing optimizer references must address the restored trainable parameters."""
    target = tmp_path / "splatfacto.py"
    target.write_text(SOURCE)
    assert patch(target)

    class Parameter:
        def __init__(self, data):
            self.data = data
            self.grad = object()

        @property
        def shape(self):
            return self.data

    class Base:
        def load_state_dict(self, state, **kwargs):
            for name, data in state.items():
                self.gauss_params[name].data = data
            return kwargs

    scope = {
        "Base": Base,
        "torch": SimpleNamespace(
            nn=SimpleNamespace(Parameter=Parameter), zeros=lambda shape, **kw: shape
        ),
    }
    exec(compile(target.read_text(), str(target), "exec"), scope)
    model = scope["SplatfactoModel"]()
    model.device = "cpu"
    model.gauss_params = {"means": Parameter((2, 3)), "opacities": Parameter((2, 1))}
    optimizer_references = dict(model.gauss_params)
    values = {"means": (5, 3), "opacities": (5, 1)}
    assert model.load_state_dict(values, strict=False) == {"strict": False}
    for name, parameter in optimizer_references.items():
        assert model.gauss_params[name] is parameter
        assert parameter.data == values[name]
        assert parameter.grad is None


def test_checkpoint_patch_is_idempotent_and_preserves_other_methods(tmp_path):
    """Repeated runtime checks must leave the qualified source unchanged."""
    target = tmp_path / "splatfacto.py"
    suffix = '\nclass Unrelated:\n    def untouched(self):\n        return "unchanged"\n'
    target.write_text(SOURCE + suffix)
    assert patch(target)
    changed = target.read_text()
    assert changed.endswith(suffix)
    assert not patch(target)
    assert target.read_text() == changed


@pytest.mark.parametrize(
    "source",
    [
        SOURCE.replace("[name] = torch.nn.Parameter", "[name] = OtherParameter"),
        SOURCE.replace("SplatfactoModel", "OtherModel"),
        SOURCE.replace("    def load_state_dict", "    def another_method"),
    ],
)
def test_unknown_restore_implementation_fails_before_source_changes(tmp_path, source):
    """A different native implementation requires a new qualification."""
    target = tmp_path / "splatfacto.py"
    target.write_text(source)
    with pytest.raises(ValueError, match="unrecognized"):
        patch(target)
    assert target.read_text() == source
