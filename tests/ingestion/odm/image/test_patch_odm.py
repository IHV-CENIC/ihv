"""Tests for the ODM layer image edits of ``ingestion/odm/image/patch_odm.py``."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from ingestion.odm.image.patch_odm import EDITS, MARKER, Edit, apply

ROOT = Path(__file__).resolve().parents[4]
DOCKERFILE = ROOT / "ingestion/deploy/odm/k8s/Dockerfile.odm-layer"
SOURCES = ROOT / "ingestion/deploy/odm/k8s/odm-layer-sources.list"


def _edit(suffix: str) -> Edit:
    """Return the edit of the ODM file whose path ends with suffix."""
    return next(edit for edit in EDITS if edit.path.endswith(suffix))


def _nest(body: str, depth: int) -> str:
    """Return a function whose innermost block holds body at depth levels of indentation."""
    lines = ["def run(self, config, append_config, os):\n"]
    for level in range(1, depth):
        lines.append("    " * level + "if True:\n")
    lines.append(body)
    lines.append("    return self, config\n")
    return "".join(lines)


def _photo_after(yaw_pitch_roll: tuple[float, float, float]) -> tuple[float, float]:
    """Run the patched DJI branch of photo.py and return the pitch and roll it leaves."""
    anchor = _edit("photo.py").anchor
    assert anchor is not None
    branch = " " * 24 + "if self.camera_make.lower() in ['dji', 'hasselblad']:\n" + anchor
    namespace: dict[str, object] = {}
    exec(apply(_nest(branch, 6), _edit("photo.py")), namespace)  # noqa: S102
    yaw, pitch, roll = yaw_pitch_roll
    photo = SimpleNamespace(camera_make="DJI", yaw=yaw, pitch=pitch, roll=roll)
    namespace["run"](photo, [], [], None)  # type: ignore[operator]
    return photo.pitch, photo.roll


@pytest.mark.parametrize(
    ("gimbal", "expected"),
    [
        ((10.0, -90.0, 180.0), (0.0, 0.0)),
        ((10.0, -89.5, -179.0), (0.5, 1.0)),
        ((10.0, -90.0, 0.4), (0.0, 0.4)),
        ((10.0, -45.0, 180.0), (45.0, 180.0)),
    ],
)
def test_photo_edit_drops_only_a_nadir_return_leg_roll(gimbal, expected) -> None:
    """A nadir DJI shot with roll near 180 loses that roll. An oblique shot keeps it."""
    assert _photo_after(gimbal) == pytest.approx(expected)


def test_osfm_edit_puts_environment_lines_last() -> None:
    """Nonblank lines of IHV_OPENSFM_CONFIG follow every line that ODM wrote."""
    anchor = _edit("osfm.py").anchor
    assert anchor is not None
    namespace: dict[str, object] = {}
    exec(apply(_nest(anchor, 3), _edit("osfm.py")), namespace)  # noqa: S102
    env = SimpleNamespace(
        environ={"IHV_OPENSFM_CONFIG": "triangulation_threshold: 0.06\n\n  \nx: 1\n"}
    )
    _, config = namespace["run"](None, ["a: 1"], ["b: 2"], env)  # type: ignore[operator]
    assert config == ["a: 1", "b: 2", "triangulation_threshold: 0.06", "x: 1"]
    _, unset = namespace["run"](None, ["a: 1"], [], SimpleNamespace(environ={}))  # type: ignore[operator]
    assert unset == ["a: 1"]


def test_reconstruction_edit_wraps_bundle_at_the_end() -> None:
    """The last statement rebinds bundle to the wrapper, after every caller is defined."""
    patched = apply("def bundle():\n    pass\n", _edit("reconstruction.py"))
    assert patched.rstrip().endswith("bundle = _ihv_rotation_prior.wrap_bundle(bundle)")
    compile(patched, "reconstruction.py", "exec")


@pytest.mark.parametrize("count", [0, 2])
def test_an_anchor_that_is_not_there_once_stops_the_build(count: int) -> None:
    """A moved or repeated anchor means the source is not the ODM that we checked."""
    edit = _edit("osfm.py")
    assert edit.anchor is not None
    with pytest.raises(ValueError, match=f"found {count} times"):
        apply("x = 1\n" + edit.anchor * count, edit)


def test_a_second_run_stops_the_build() -> None:
    """Each edit applies once, so a patched file is refused."""
    edit = _edit("reconstruction.py")
    with pytest.raises(ValueError, match="already holds"):
        apply(apply("def bundle():\n    pass\n", edit), edit)
    assert MARKER in edit.text


def test_the_build_context_holds_each_file_that_the_dockerfile_copies() -> None:
    """The sources list names exactly the files that the Dockerfile copies, and they exist."""
    listed = SOURCES.read_text(encoding="utf-8").split()
    copied = [
        source
        for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if line.startswith("COPY ")
        for source in line.split()[1:-1]
    ]
    assert sorted(listed) == sorted(copied)
    assert all((ROOT / path).is_file() for path in listed)
    assert re.search(r"^FROM \S+@sha256:[0-9a-f]{64}$", DOCKERFILE.read_text(), re.MULTILINE)
