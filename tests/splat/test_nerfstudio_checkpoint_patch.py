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


ITERATION_SOURCE = """class Trainer:
    def train(self):
        num_iterations = self.config.max_num_iterations
        for step in range(self._start_step, self._start_step + num_iterations):
            self.seen.append(step)
        self.final_step = step
"""


def patch_iterations(target):
    return runpy.run_path(str(PATCH))["patch_nerfstudio_iteration_bound"](target)


@pytest.mark.parametrize("start", [0, 3])
def test_resumed_training_stops_at_total_target_without_changing_config(tmp_path, start):
    """Fresh and resumed native loops must end on the same final checkpoint step."""
    target = tmp_path / "trainer.py"
    target.write_text(ITERATION_SOURCE)
    assert patch_iterations(target)
    scope = {}
    exec(compile(target.read_text(), str(target), "exec"), scope)
    trainer = scope["Trainer"]()
    trainer.config = SimpleNamespace(max_num_iterations=5)
    trainer._start_step = start
    trainer.seen = []
    trainer.train()
    assert trainer.seen == list(range(start, 5))
    assert trainer.final_step == 4
    assert trainer.config.max_num_iterations == 5
    changed = target.read_text()
    assert not patch_iterations(target)
    assert target.read_text() == changed


@pytest.mark.parametrize(
    "source",
    [
        ITERATION_SOURCE.replace("Trainer", "OtherTrainer"),
        ITERATION_SOURCE.replace("def train", "def other"),
        ITERATION_SOURCE.replace("self._start_step + num_iterations", "num_iterations + 1"),
    ],
)
def test_unknown_iteration_bound_fails_without_source_changes(tmp_path, source):
    """Different native loop bounds require explicit qualification."""
    target = tmp_path / "trainer.py"
    target.write_text(source)
    with pytest.raises(ValueError, match="unrecognized"):
        patch_iterations(target)
    assert target.read_text() == source


@pytest.mark.parametrize("start", [5, 6])
def test_completed_resume_preserves_final_step_or_rejects_over_target(tmp_path, start):
    """A final checkpoint retry must not perform another optimizer step or relabel progress."""
    target = tmp_path / "trainer.py"
    target.write_text(ITERATION_SOURCE)
    assert patch_iterations(target)
    scope = {}
    exec(compile(target.read_text(), str(target), "exec"), scope)
    trainer = scope["Trainer"]()
    trainer.config = SimpleNamespace(max_num_iterations=5)
    trainer._start_step = start
    trainer.seen = []
    final_steps = []
    trainer._after_train = lambda: final_steps.append(trainer.step)
    if start == 5:
        trainer.train()
        assert final_steps == [4]
    else:
        with pytest.raises(ValueError, match="exceeds configured total"):
            trainer.train()
        assert final_steps == []
    assert trainer.seen == []
    assert trainer.config.max_num_iterations == 5
