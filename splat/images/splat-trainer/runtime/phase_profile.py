"""Time the checkpoint, render, metric, PNG and export phases of one Nerfstudio command.

The guarded worker runs its training, evaluation and export commands through
``shared_cached_entrypoint.py``, which installs this profile first. At exit the command logs
one ``phase_profile`` record. Each phase keeps its call count and seconds. Checkpoint writes
also keep their bytes. ``checkpoint_read`` is the read and the parse of a ``.ckpt`` file, and
``checkpoint_restore`` adds the state load into the pipeline. ``render`` and ``metrics``
synchronize CUDA when they end, so GPU work counts in the phase that queued it. An owner that
the pinned Nerfstudio no longer has is listed as unavailable, and the command still runs.
``gpu_memory`` keeps the device and the peak bytes that the CUDA allocator held for tensors and
reserved, which a GPU selection by memory needs. It is ``None`` when the command never started
CUDA. The allocator peaks leave out the CUDA context, and the ``gpu_allocation`` record of the
guard keeps the peak of the whole device.
"""

import atexit
import functools
import importlib
import inspect
import json
import os
import time


def _path_argument(args, kwargs, position, keyword):
    """Return the file argument of ``torch.load`` or ``torch.save`` as text."""
    value = args[position] if len(args) > position else kwargs.get(keyword)
    return os.fspath(value) if isinstance(value, (str, os.PathLike)) else ""


class PhaseProfile:
    """Accumulate the time of named phases in one process.

    Args:
        command: Python module path of the Nerfstudio command.
        emit: Callable that receives the JSON record text, or ``None``.
        gpu_memory: Callable that returns the GPU memory peaks, or ``None``.
    """

    def __init__(self, command, emit, gpu_memory=None):
        self.command = command
        self._emit = emit
        self._gpu_memory = gpu_memory
        self.phases = {}
        self.unavailable = []

    def add(self, phase, seconds, size=None):
        """Add one timed call, and its bytes when known, to ``phase``."""
        entry = self.phases.setdefault(phase, {"calls": 0, "seconds": 0.0})
        entry["calls"] += 1
        entry["seconds"] += seconds
        if size is not None:
            entry["bytes"] = entry.get("bytes", 0) + size

    def wrap(self, owner, attribute, phase, *, when=None, sync=None, size=None):
        """Replace ``owner.attribute`` with a timed call that keeps its result and errors.

        Args:
            owner: Module, namespace or class that holds the callable.
            attribute: Name of the callable.
            phase: Name of the phase to add the time to.
            when: Optional test of the call arguments; other calls are not timed.
            sync: Optional callable that runs before the clock stops.
            size: Optional callable that returns the bytes of a finished call.
        """
        original = getattr(owner, attribute)
        is_static = isinstance(inspect.getattr_static(owner, attribute), staticmethod)

        @functools.wraps(original)
        def timed(*args, **kwargs):
            if when is not None and not when(args, kwargs):
                return original(*args, **kwargs)
            start = time.monotonic()
            try:
                return original(*args, **kwargs)
            finally:
                if sync is not None:
                    sync()
                self.add(phase, time.monotonic() - start, size(args, kwargs) if size else None)

        setattr(owner, attribute, staticmethod(timed) if is_static else timed)

    def record(self):
        """Return the command, the phases, the unavailable owners and the GPU memory peaks."""
        return {
            "command": self.command,
            "phases": self.phases,
            "unavailable": self.unavailable,
            "gpu_memory": self._gpu_memory() if self._gpu_memory is not None else None,
        }

    def emit(self):
        """Log the record as one JSON line."""
        if self._emit is not None:
            self._emit(json.dumps({"phase_profile": self.record()}))


def _print_line(text):
    """Print one record line at once, before the process exits."""
    print(text, flush=True)


def _allocator_peaks(cuda):
    """Return a reader of the CUDA allocator peaks of this process.

    The reader returns ``None`` before CUDA starts, so the record never starts it at exit. A
    CUDA error becomes an ``error`` entry, so the record of a failed command is still logged.
    """

    def read():
        if not (cuda.is_available() and cuda.is_initialized()):
            return None
        try:
            device = cuda.current_device()
            return {
                "device": cuda.get_device_name(device),
                "total_bytes": cuda.get_device_properties(device).total_memory,
                "peak_allocated_bytes": cuda.max_memory_allocated(device),
                "peak_reserved_bytes": cuda.max_memory_reserved(device),
            }
        except RuntimeError as error:
            return {"error": str(error)}

    return read


def install(
    command,
    *,
    import_module=importlib.import_module,
    emit=_print_line,
    register=atexit.register,
):
    """Time the known phase owners of the pinned Nerfstudio and log the record at exit.

    Args:
        command: Python module path of the Nerfstudio command.
        import_module: Imports an owner module by name.
        emit: Receives the record text, or ``None`` to keep it in the profile only.
        register: Registers the exit handler.

    Returns:
        The installed profile.
    """
    torch = import_module("torch")
    profile = PhaseProfile(command, emit, _allocator_peaks(torch.cuda))
    sync = torch.cuda.synchronize if torch.cuda.is_available() else None

    def checkpoint(position, keyword):
        return lambda args, kwargs: _path_argument(args, kwargs, position, keyword).endswith(
            ".ckpt"
        )

    def written_bytes(args, kwargs):
        path = _path_argument(args, kwargs, 1, "f")
        return os.path.getsize(path) if os.path.exists(path) else None

    profile.wrap(torch, "load", "checkpoint_read", when=checkpoint(0, "f"))
    profile.wrap(
        torch, "save", "checkpoint_write", when=checkpoint(1, "f"), size=written_bytes
    )
    owners = [
        (
            "nerfstudio.utils.eval_utils",
            None,
            "eval_load_checkpoint",
            "checkpoint_restore",
            None,
        ),
        (
            "nerfstudio.models.splatfacto",
            "SplatfactoModel",
            "get_outputs_for_camera",
            "render",
            sync,
        ),
        (
            "nerfstudio.models.splatfacto",
            "SplatfactoModel",
            "get_image_metrics_and_images",
            "metrics",
            sync,
        ),
        ("torchvision.utils", None, "save_image", "png_encode", None),
        ("nerfstudio.scripts.exporter", "ExportGaussianSplat", "write_ply", "ply_write", None),
    ]
    for module_name, class_name, attribute, phase, phase_sync in owners:
        # A command module imports heavy export dependencies, so only the running one is timed.
        if module_name.startswith("nerfstudio.scripts.") and module_name != command:
            continue
        try:
            owner = import_module(module_name)
            if class_name is not None:
                owner = getattr(owner, class_name)
            profile.wrap(owner, attribute, phase, sync=phase_sync)
        except (ImportError, AttributeError):
            name = ".".join(part for part in (module_name, class_name) if part)
            if name not in profile.unavailable:
                profile.unavailable.append(name)
    register(profile.emit)
    return profile
