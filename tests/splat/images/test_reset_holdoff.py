"""Set the Splatfacto refinement pause after each opacity reset in the trainer runtime."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = ROOT / "splat/images/splat-trainer/runtime"


@pytest.fixture
def holdoff():
    """Load the image-owned module from the runtime folder."""
    spec = importlib.util.spec_from_file_location(
        "image_reset_holdoff", RUNTIME / "reset_holdoff.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def splatfacto(monkeypatch):
    """Stand in for the pinned Splatfacto model and its gsplat refinement strategy."""

    class Model:
        """Build a strategy like Splatfacto: pause after reset for views plus refine steps."""

        def __init__(self, views=207, refine_every=200, reset_alpha_every=5):
            self.num_train_data = views
            self.config = types.SimpleNamespace(refine_every=refine_every)
            self.reset_alpha_every = reset_alpha_every

        def populate_modules(self):
            self.strategy = types.SimpleNamespace(
                pause_refine_after_reset=self.num_train_data + self.config.refine_every,
                reset_every=self.reset_alpha_every * self.config.refine_every,
            )

    module = types.ModuleType("nerfstudio.models.splatfacto")
    module.SplatfactoModel = Model
    monkeypatch.setitem(sys.modules, "nerfstudio.models.splatfacto", module)
    return Model


def test_install_replaces_the_pause_after_each_reset(holdoff, splatfacto, capsys):
    """Apply the requested pause in place of the views-plus-refine default and log both."""
    holdoff.install(379)
    model = splatfacto()
    model.populate_modules()
    assert model.strategy.pause_refine_after_reset == 379
    assert '"default": 407' in capsys.readouterr().out


def test_install_rejects_a_pause_outside_the_reset_period(holdoff, splatfacto):
    """Refuse a pause that reaches the next reset, because refinement would never resume."""
    holdoff.install(1000)
    with pytest.raises(ValueError, match="reset period"):
        splatfacto().populate_modules()


def test_install_rejects_a_strategy_with_another_default(holdoff, splatfacto):
    """Refuse a Nerfstudio whose default pause differs from the qualified views-plus-refine."""

    class Changed(splatfacto):
        """Build the strategy with a pause the runtime does not expect."""

        def populate_modules(self):
            super().populate_modules()
            self.strategy.pause_refine_after_reset = 50

    sys.modules["nerfstudio.models.splatfacto"].SplatfactoModel = Changed
    holdoff.install(379)
    with pytest.raises(ValueError, match="default pause"):
        Changed().populate_modules()


@pytest.mark.parametrize("value", ["0", "-3", "1.5", " 379", "+379", "abc"])
def test_command_install_rejects_a_value_that_is_not_a_positive_integer(holdoff, value):
    """Accept only plain decimal digits above zero for the pause."""
    with pytest.raises(ValueError, match="SPLAT_RESET_HOLDOFF"):
        holdoff.install_for_command("nerfstudio.scripts.train", {"SPLAT_RESET_HOLDOFF": value})


def test_command_install_runs_only_for_training_with_a_value(holdoff, monkeypatch):
    """Install for ns-train when the variable is set, and never for eval or export."""
    calls = []
    monkeypatch.setattr(holdoff, "install", calls.append)
    setting = {"SPLAT_RESET_HOLDOFF": "379"}
    assert holdoff.install_for_command("nerfstudio.scripts.eval", setting) is None
    assert holdoff.install_for_command("nerfstudio.scripts.train", {}) is None
    assert holdoff.install_for_command("nerfstudio.scripts.train", setting) == 379
    assert calls == [379]


def test_entrypoint_installs_the_holdoff_before_the_command_starts():
    """Patch Splatfacto after the command is known and before its entrypoint runs."""
    source = (RUNTIME / "shared_cached_entrypoint.py").read_text()
    pop = source.index("module = sys.argv.pop(1)")
    install = source.index("install_reset_holdoff(module, os.environ)")
    start = source.index("import_module(module).entrypoint()")
    assert pop < install < start
