"""Check the depth-map and fusion phases of the patched ODM openmvs stage inside the image.

The image build runs this script after patch_odm.py, from /code so that the ODM stages import.
It runs ``ODMOpenMVSStage.process`` of the image in a temporary project. A stub takes the place
of each OpenMVS command, records it, and writes the files that OpenMVS would write. The build
stops when a phase runs other commands than these:

- Without ``IHV_OPENMVS_PHASE``, the stage runs DensifyPointCloud and the filter as before.
- ``depthmaps`` runs DensifyPointCloud once with ``--fusion-mode 1``, writes the marker of
  complete depth maps, and runs no filter. A second run finds the marker and runs nothing.
  An OOM exit stops the phase without the tiled fusion.
- ``fusion`` runs DensifyPointCloud with no geometric pass and no depth-map filter, once each,
  and then the filter. Without the marker, or with another phase name, the stage stops.

Usage: cd /code && python3 openmvs_selftest.py
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

PHASE = "IHV_OPENMVS_PHASE"
MARKER = "ihv-depthmaps-complete"
OOM_EXIT = 137


class _Run:
    """Record each command of the stage and write the files that OpenMVS would write."""

    def __init__(self, system: Any, openmvs: Path, *, oom: bool = False) -> None:
        """Keep the opendm system module, the OpenMVS folder, and whether to fail as OOM."""
        self.system = system
        self.openmvs = openmvs
        self.oom = oom
        self.commands: list[str] = []

    def __call__(self, command: str, *args: object, **kwargs: object) -> None:
        """Take the place of opendm.system.run for one command."""
        self.commands.append(command)
        if "--filter-point-cloud" in command:
            return
        if self.oom:
            raise self.system.SubprocessException("killed", OOM_EXIT)
        if "--fusion-mode 1" in command:
            (self.openmvs / "depthmaps" / "depth0000.dmap").write_bytes(b"")
        for name in ("scene_dense.ply", "scene_dense.mvs"):
            (self.openmvs / name).write_bytes(b"")


@contextmanager
def _stage_run(
    module: Any, root: Path, phase: str | None, *, oom: bool = False
) -> Iterator[_Run]:
    """Yield the command record of a stage run in root, with the phase set.

    Root may hold an earlier run. The stubs take the place of each OpenMVS command.
    """
    openmvs = root / "openmvs"
    (root / "opensfm").mkdir(exist_ok=True)
    openmvs.mkdir(exist_ok=True)
    (openmvs / "scene.mvs").write_bytes(b"")
    run = _Run(module.system, openmvs, oom=oom)
    module.system.run = run
    module.OSFMContext = lambda path: SimpleNamespace(
        run=run, path=lambda *parts: os.path.join(path, *parts)
    )
    module.get_depthmap_resolution = lambda args, photos: 640
    module.has_gpu = lambda args: False
    if phase is None:
        os.environ.pop(PHASE, None)
    else:
        os.environ[PHASE] = phase
    try:
        yield run
    finally:
        os.environ.pop(PHASE, None)


def _process(module: ModuleType, root: Path, *, skip_geometric: bool = False) -> None:
    """Run ODMOpenMVSStage.process of the module on the project in root."""
    stage = module.ODMOpenMVSStage.__new__(module.ODMOpenMVSStage)
    stage.rerun = lambda: False
    stage.update_progress = lambda progress: None
    args = SimpleNamespace(
        max_concurrency=4,
        pc_skip_geometric=skip_geometric,
        pc_filter=5,
        pc_quality="medium",
        optimize_disk_space=False,
    )
    tree = SimpleNamespace(
        opensfm=str(root / "opensfm"),
        openmvs=str(root / "openmvs"),
        openmvs_model=str(root / "openmvs" / "scene_dense_dense_filtered.ply"),
    )
    outputs = {
        "tree": tree,
        "reconstruction": SimpleNamespace(photos=["shot"]),
        "undist_image_max_size": 2000,
    }
    stage.process(args, outputs)


def _densify(commands: list[str]) -> str:
    """Return the one DensifyPointCloud run that is not the filter, or an empty string."""
    runs = [command for command in commands if "--filter-point-cloud" not in command]
    return runs[0] if len(runs) == 1 else ""


def _stops(call: Callable[[], None], error: type[BaseException]) -> bool:
    """Return whether call raises error."""
    try:
        call()
    except error:
        return True
    return False


def check(name: str, ok: bool, detail: str) -> bool:
    """Print one result line and return whether it passed."""
    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return ok


def check_phases(module: ModuleType) -> list[bool]:
    """Run each phase of the openmvs stage in module and return one result for each check."""
    results = []
    with (
        tempfile.TemporaryDirectory() as folder,
        _stage_run(module, Path(folder), None) as run,
    ):
        _process(module, Path(folder))
        densify = _densify(run.commands)
        plain = (
            len(run.commands) == 2
            and bool(densify)
            and "--fusion-mode" not in densify
            and "--postprocess-dmaps" not in densify
        )
        results.append(check("no phase", plain, f"{run.commands}"))
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        marker = root / "openmvs" / "depthmaps" / MARKER
        with _stage_run(module, root, "depthmaps") as run:
            _process(module, root)
            estimated = (
                len(run.commands) == 1
                and run.commands[0].count("--fusion-mode 1") == 1
                and marker.is_file()
            )
            results.append(check("depth maps", estimated, f"{run.commands}"))
        with _stage_run(module, root, "depthmaps") as run:
            _process(module, root)
            results.append(check("depth maps again", run.commands == [], f"{run.commands}"))
        with _stage_run(module, root, "fusion") as run:
            _process(module, root)
            densify = _densify(run.commands)
            fused = (
                len(run.commands) == 2
                and densify.count("--geometric-iters 0") == 1
                and densify.count("--postprocess-dmaps 0") == 1
                and "--fusion-mode" not in densify
                and "--postprocess-dmaps" not in run.commands[-1]
            )
            results.append(check("fusion", fused, f"{run.commands}"))
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "openmvs" / "depthmaps").mkdir(parents=True)
        (root / "openmvs" / "depthmaps" / MARKER).write_text("done\n")
        with _stage_run(module, root, "fusion") as run:
            _process(module, root, skip_geometric=True)
            once = _densify(run.commands).count("--geometric-iters 0") == 1
            results.append(check("fusion without geometric", once, f"{run.commands}"))
    for phase, name in (("fusion", "fusion without depth maps"), ("fuse", "other phase")):
        with (
            tempfile.TemporaryDirectory() as folder,
            _stage_run(module, Path(folder), phase) as run,
        ):
            stopped = _stops(
                lambda: _process(module, Path(folder)), module.system.ExitException
            )
            results.append(check(name, stopped and run.commands == [], f"{run.commands}"))
    with (
        tempfile.TemporaryDirectory() as folder,
        _stage_run(module, Path(folder), "depthmaps", oom=True) as run,
    ):
        stopped = _stops(
            lambda: _process(module, Path(folder)), module.system.SubprocessException
        )
        results.append(
            check(
                "depth maps out of memory",
                stopped and len(run.commands) == 1,
                f"{run.commands}",
            )
        )
    return results


def main() -> int:
    """Check the openmvs stage of the image and return 1 when any check fails."""
    results = check_phases(importlib.import_module("stages.openmvs"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
