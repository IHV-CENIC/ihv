"""Set the Splatfacto refinement pause after each opacity reset for ``ns-train``.

After each opacity reset, Splatfacto pauses densification for the number of training views
plus the refinement interval. ``SPLAT_RESET_HOLDOFF`` replaces that pause with a number of
steps. The value must be a positive whole number below the reset period. The skyline control
``bnorthi360compactskysil2k`` used 379 steps with 207 training views. Without the variable the
trainer keeps the Nerfstudio default.
"""

import json

TRAIN_MODULE = "nerfstudio.scripts.train"
VARIABLE = "SPLAT_RESET_HOLDOFF"


def install(steps):
    """Wrap ``SplatfactoModel.populate_modules`` so each new model uses ``steps``."""
    from nerfstudio.models.splatfacto import SplatfactoModel  # type: ignore[import-not-found]

    populate = SplatfactoModel.populate_modules

    def configure(model):
        populate(model)
        strategy = model.strategy
        default = model.num_train_data + model.config.refine_every
        if strategy.pause_refine_after_reset != default:
            raise ValueError("The Splatfacto default pause differs from the qualified runtime")
        if not 0 < steps < strategy.reset_every:
            raise ValueError("The reset holdoff must fit within the reset period")
        strategy.pause_refine_after_reset = steps
        record = {"training_views": model.num_train_data, "default": default, "applied": steps}
        print("reset_holdoff", json.dumps(record), flush=True)

    SplatfactoModel.populate_modules = configure


def install_for_command(module, environ):
    """Install the holdoff for ``ns-train`` when ``SPLAT_RESET_HOLDOFF`` is set."""
    value = environ.get(VARIABLE, "")
    if module != TRAIN_MODULE or not value:
        return None
    if not value.isdecimal() or not value.isascii() or int(value) <= 0:
        raise ValueError(f"{VARIABLE} must be a positive whole number of steps")
    steps = int(value)
    install(steps)
    return steps
