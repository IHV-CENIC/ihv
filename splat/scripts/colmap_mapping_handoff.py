"""Run the incremental COLMAP mapper inside its budget, and hand off its best snapshot.

COLMAP has no cooperative stop, and a Pod that reaches its deadline loses the snapshots in its
local scratch. ``run`` starts ``colmap mapper`` and stops it at ``--timeout`` seconds. While
the mapper runs, it deletes old snapshots. The scratch keeps the newest ones and the largest.
After a stop it checks each snapshot with ``colmap model_analyzer`` and takes the complete one
with the most registered images. It copies that model to a new ``attempt-N`` folder under
``--handoff`` with verified hashes, writes ``handoff.json``, and exits with ``HANDOFF_EXIT``.
A handoff must register more images than its ``--input`` model, so each one makes progress.

``resume`` prints the newest handoff model after it checks its hashes, or nothing. The mapping
phase passes that path to the next mapper as ``--input_path``.

Usage:
  python3 -m splat.scripts.colmap_mapping_handoff run --timeout SECONDS --snapshots DIR \\
      --handoff DIR [--input MODEL] -- colmap mapper ARGS...
  python3 -m splat.scripts.colmap_mapping_handoff resume --handoff DIR
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import json
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

from splat.scripts.colmap_checkpoint_files import (
    copy_verified,
    digest,
    rename_new_path,
    require_model_names,
    sync_directory,
)

HANDOFF_EXIT = 4
HANDOFF_STATUS = "colmap_mapping_handoff"
_REGISTERED = re.compile(r"Registered images:\s*(\d+)")
_ATTEMPT = re.compile(r"attempt-(\d+)")


def colmap_registered_images(model: Path) -> int | None:
    """Return the registered images of a model that ``colmap model_analyzer`` reads, or None.

    ``find_first_colmap_model_dir`` of the trainer reads the same line.
    """
    result = subprocess.run(
        ["colmap", "model_analyzer", "--path", str(model)],
        capture_output=True,
        text=True,
        check=False,
        timeout=1800,
    )
    match = _REGISTERED.search(result.stdout + result.stderr)
    return int(match.group(1)) if result.returncode == 0 and match else None


def _model_files(model: Path) -> list[Path]:
    """Return the model files of one snapshot, after the name check."""
    files = sorted(path for path in model.iterdir() if path.is_file())
    require_model_names([path.name for path in files])
    return files


def snapshots(root: Path) -> list[Path]:
    """Return the snapshot folders under root, oldest first."""
    if not root.is_dir():
        return []
    folders = [path for path in root.iterdir() if path.is_dir()]
    return sorted(folders, key=lambda path: (path.stat().st_mtime, path.name))


def _images_bytes(model: Path) -> int:
    """Return the size of a snapshot's images file, which grows with its registered images."""
    path = model / "images.bin"
    return path.stat().st_size if path.is_file() else 0


def prune(root: Path, keep: int) -> list[Path]:
    """Delete old snapshots, and keep the newest ``keep`` and the one with the largest model.

    COLMAP writes a new folder for each snapshot, so the deleted ones are complete and idle.
    A finished sub-model lives only in its snapshots until the mapper exits, so the largest
    snapshot stays even when a later sub-model writes newer ones.
    """
    folders = snapshots(root)
    if len(folders) <= keep:
        return []
    kept = set(folders[-keep:]) | {max(folders, key=_images_bytes)}
    removed = [path for path in folders if path not in kept]
    for path in removed:
        shutil.rmtree(path)
    return removed


def best_snapshot(
    root: Path, analyze: Callable[[Path], int | None]
) -> tuple[Path, int] | None:
    """Return the complete snapshot with the most registered images, the newest on a tie."""
    best: tuple[Path, int] | None = None
    for folder in snapshots(root):
        try:
            _model_files(folder)
        except ValueError:
            continue
        registered = analyze(folder)
        if registered is not None and (best is None or registered >= best[1]):
            best = (folder, registered)
    return best


def _attempts(handoff: Path) -> list[tuple[int, Path]]:
    """Return the published handoff folders with their attempt numbers, in order."""
    if not handoff.is_dir():
        return []
    found = []
    for path in handoff.iterdir():
        match = _ATTEMPT.fullmatch(path.name)
        if match and (path / "handoff.json").is_file():
            found.append((int(match.group(1)), path))
    return sorted(found)


def publish(snapshot: Path, registered: int, handoff: Path, record: dict[str, Any]) -> Path:
    """Copy one snapshot model to a new attempt folder, with its hashes in ``handoff.json``."""
    handoff.mkdir(parents=True, exist_ok=True)
    # An empty attempt folder can remain from a publish that stopped after its claim.
    used = [int(m.group(1)) for p in handoff.iterdir() if (m := _ATTEMPT.fullmatch(p.name))]
    number = max(used, default=0) + 1
    destination = handoff / f"attempt-{number}"
    staged = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=handoff))
    try:
        files = {
            path.name: copy_verified(path, staged / path.name)
            for path in _model_files(snapshot)
        }
        receipt = {
            "status": HANDOFF_STATUS,
            "attempt": number,
            "snapshot": snapshot.name,
            "registered_images": registered,
            "files": files,
            **record,
        }
        (staged / "handoff.json").write_text(json.dumps(receipt, indent=2) + "\n")
        sync_directory(staged)
        rename_new_path(staged, destination)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    sync_directory(handoff)
    return destination


def resume(handoff: Path) -> Path | None:
    """Return the newest handoff model after its hash check, or None without a handoff."""
    attempts = _attempts(handoff)
    if not attempts:
        return None
    model = attempts[-1][1]
    receipt = json.loads((model / "handoff.json").read_text())
    if receipt.get("status") != HANDOFF_STATUS:
        raise ValueError(f"{model} is not a mapping handoff")
    for name, file in receipt["files"].items():
        if digest(model / name) != file["sha256"]:
            raise ValueError(f"handoff file {model / name} does not match handoff.json")
    return model


def _stop(process: subprocess.Popen, grace_seconds: float) -> None:
    """Ask the mapper to stop, and kill it when it does not stop within the grace time."""
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def run(
    command: Sequence[str],
    *,
    timeout: float,
    snapshot_root: Path,
    handoff: Path,
    input_model: Path | None = None,
    keep: int = 2,
    poll_seconds: float = 30,
    grace_seconds: float = 60,
    analyze: Callable[[Path], int | None] = colmap_registered_images,
) -> int:
    """Run the mapper command, and publish a handoff when it reaches the timeout.

    Returns:
        The mapper's exit status when it ends in time, or ``HANDOFF_EXIT`` after a handoff.

    Raises:
        RuntimeError: The mapper reached the timeout with no snapshot that improves on its
            input model.
    """
    started = time.monotonic()
    process = subprocess.Popen(list(command))
    while True:
        remaining = started + timeout - time.monotonic()
        try:
            status = process.wait(timeout=min(poll_seconds, max(0.0, remaining)))
        except subprocess.TimeoutExpired:
            pass
        else:
            # A shell reports a signal as 128 plus its number, so do the same.
            return status if status >= 0 else 128 - status
        if time.monotonic() >= started + timeout:
            break
        prune(snapshot_root, keep)
    _stop(process, grace_seconds)
    stopped = time.monotonic() - started
    print(f"MAPPER_TIMEOUT stopped after {stopped:.0f} s", flush=True)
    best = best_snapshot(snapshot_root, analyze)
    baseline = 0
    if input_model is not None:
        baseline = analyze(input_model) or 0
    if best is None or best[1] <= baseline:
        found = "no complete snapshot" if best is None else f"{best[1]} registered images"
        raise RuntimeError(
            f"the mapper stopped at its timeout with {found}, not more than the {baseline} "
            "of its input model"
        )
    record = {
        "input_model": str(input_model) if input_model is not None else None,
        "input_registered_images": baseline,
        "mapper_timeout_seconds": timeout,
        "mapper_seconds": round(stopped, 1),
    }
    published = publish(best[0], best[1], handoff, record)
    print(
        "MAPPING_HANDOFF "
        + json.dumps({"path": str(published), **record, "registered_images": best[1]}),
        flush=True,
    )
    return HANDOFF_EXIT


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line."""
    argv = list(sys.argv[1:] if argv is None else argv)
    command: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, command = argv[:split], argv[split + 1 :]
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("run", help="run the mapper inside its timeout")
    start.add_argument("--timeout", type=int, required=True, help="mapper seconds")
    start.add_argument(
        "--snapshots", type=Path, required=True, help="the mapper snapshot path"
    )
    start.add_argument("--handoff", type=Path, required=True, help="the durable handoff root")
    start.add_argument("--input", type=Path, help="the input model of this mapper")
    start.add_argument("--keep", type=int, default=2, help="newest snapshots to keep")
    again = commands.add_parser("resume", help="print the newest handoff model")
    again.add_argument("--handoff", type=Path, required=True, help="the durable handoff root")
    args = parser.parse_args(argv)
    if args.action == "resume":
        model = resume(args.handoff)
        if model is not None:
            print(model)
        return 0
    if not command:
        parser.error("run needs the mapper command after --")
    if args.timeout < 1 or args.keep < 1:
        parser.error("--timeout and --keep must be positive")
    return run(
        command,
        timeout=args.timeout,
        snapshot_root=args.snapshots,
        handoff=args.handoff,
        input_model=args.input,
        keep=args.keep,
    )


if __name__ == "__main__":
    raise SystemExit(main())
