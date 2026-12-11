"""Stage the native image context for isolated packaging tests."""

from pathlib import Path
import tarfile

from k8s.images.image_push_pipeline import IMAGES, prepare

ROOT = Path(__file__).resolve().parents[2]


def unpack_native_context(tmp_path: Path, image: str) -> Path:
    """Return the staged files selected by the production image builder."""
    archive = tmp_path / "context.tgz"
    prepare(ROOT, IMAGES[image], archive)
    context = tmp_path / "context"
    with tarfile.open(archive) as bundle:
        bundle.extractall(context, filter="data")
    return context
