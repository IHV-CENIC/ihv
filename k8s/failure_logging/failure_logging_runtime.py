"""Package the shared failure harness without changing application import paths.

The immutable ZIP runs in each application's existing Python image. Only helper subprocesses
import its package. The original child retains its environment and working directory.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
import io
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def build_runtime_archive(
    source_root: Path = ROOT, *, inventory: Iterable[str] | None = None
) -> bytes:
    """Return a deterministic archive of the staged failure-logging Python modules."""
    if inventory is None:
        inventory = subprocess.check_output(
            [
                "bash",
                "-c",
                'source "$1"; failure_logging_asset_paths',
                "bash",
                str(ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh"),
            ],
            text=True,
        ).splitlines()
    sources = {
        name: (source_root / name).read_bytes() for name in inventory if name.endswith(".py")
    }
    for name in list(sources):
        for parent in Path(name).parents:
            if parent != Path("."):
                sources.setdefault(str(parent / "__init__.py"), b"")
    sources["__main__.py"] = (
        b"from k8s.failure_logging.run_with_python_failure_logging import main\nraise "
        b"SystemExit(main())\n"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(sources.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    return buffer.getvalue()


def main() -> int:
    """Write the archive from the staged image build inputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--asset-list", required=True, type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inventory = args.asset_list.read_text().splitlines()
    args.output.write_bytes(build_runtime_archive(args.source_root, inventory=inventory))
    args.output.chmod(0o644)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
