"""Check a finished guarded run and write its result with the Gaussian PLY payload audit."""

import json
import os
from pathlib import Path

from common.io.file_hashes import sha256_file
from ingestion.workflows.splat_ply import audit_gaussian_ply

GAUSSIAN_EXPORT = "exports/splat.ply"


def verify(work: Path, requested_steps: int) -> dict:
    """Return the run result after the checkpoint, render and complete SH3 payload checks.

    The Gaussian export must pass the same audit that the compositor applies to its inputs.
    Any other PLY export must be nonempty. A failed check raises and writes no result.
    """
    metrics = json.loads((work / "metrics.json").read_text())
    step = int(Path(metrics["checkpoint"]).stem.split("-")[-1])
    if step != requested_steps - 1:
        raise ValueError(f"Evaluation used checkpoint step {step}, not {requested_steps - 1}")
    renders = len(list((work / "renders").rglob("*.png")))
    if not renders:
        raise ValueError("The evaluation wrote no render image")
    gaussian = audit_gaussian_ply(work / GAUSSIAN_EXPORT)
    exports = {}
    for path in sorted((work / "exports").glob("*.ply")):
        name = str(path.relative_to(work))
        if name == GAUSSIAN_EXPORT:
            exports[name] = {"bytes": gaussian["bytes"], "sha256": gaussian["sha256"]}
        elif path.stat().st_size == 0:
            raise ValueError(f"Empty export {name}")
        else:
            exports[name] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    return {
        "status": "trained_evaluated_exported_unpublished",
        "requested_steps": requested_steps,
        "actual_checkpoint_step": step,
        "metrics": metrics,
        "exports": exports,
        "gaussian_ply": {key: value for key, value in gaussian.items() if key != "path"},
        "render_images": renders,
        "quality": "requires_visual_review",
        "dagster_execution": "native_worker_qualification_only",
    }


def main() -> None:
    """Write and log the result of the run in WORK_DIR."""
    work = Path(os.environ["WORK_DIR"])
    result = verify(work, int(os.environ["REQUESTED_TRAINING_STEPS"]))
    text = json.dumps(result, indent=2) + "\n"
    (work / "result.json").write_text(text)
    print(text, end="", flush=True)


if __name__ == "__main__":
    main()
