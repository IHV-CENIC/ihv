"""Tests for the ODM layer image edits of ``ingestion/odm/image/patch_odm.py``."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ingestion.odm.image.patch_odm import EDITS, MARKER, Edit, apply

ROOT = Path(__file__).resolve().parents[4]
DOCKERFILE = ROOT / "ingestion/deploy/odm/k8s/Dockerfile.odm-layer"
SOURCES = ROOT / "ingestion/deploy/odm/k8s/odm-layer-sources.list"


def _edit(suffix: str, anchor: str = "") -> Edit:
    """Return the edit of the ODM file whose path ends with suffix and whose anchor matches."""
    return next(
        edit for edit in EDITS if edit.path.endswith(suffix) and anchor in (edit.anchor or "")
    )


def _nest(body: str, depth: int) -> str:
    """Return a function whose innermost block holds body at depth levels of indentation."""
    lines = ["def run(self, xtags, config, append_config, os):\n"]
    for level in range(1, depth):
        lines.append("    " * level + "if True:\n")
    lines.append(body)
    lines.append("    return self, config\n")
    return "".join(lines)


def _photo_after(
    gimbal_yaw: float | None, flight_yaw: float, pitch: float, roll: float
) -> tuple[float, float, float]:
    """Run the patched DJI branch of photo.py and return the yaw, pitch, and roll it leaves."""
    edit = _edit("photo.py", "pitch")
    assert edit.anchor is not None
    branch = " " * 24 + "if self.camera_make.lower() in ['dji', 'hasselblad']:\n" + edit.anchor
    namespace: dict[str, object] = {}
    exec(apply(_nest(branch, 6), edit), namespace)  # noqa: S102
    xtags = {} if gimbal_yaw is None else {"@drone-dji:GimbalYawDegree": f"{gimbal_yaw:+.2f}"}
    photo = SimpleNamespace(
        camera_make="DJI",
        yaw=flight_yaw,
        pitch=pitch,
        roll=roll,
        get_xmp_tag=lambda tags, names: tags.get(names[0]),
    )
    namespace["run"](photo, xtags, [], [], None)  # type: ignore[operator]
    return photo.yaw, photo.pitch, photo.roll


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        # The August 7 shot 1: the camera points along the gimbal yaw, not the flight yaw.
        ((16.4, 12.4, -90.0, 0.0), (16.4, 0.0, 0.0)),
        # The August 7 shot 2: a return-leg roll of 180 turns the gimbal heading by 180.
        ((-174.6, 3.8, -90.0, 180.0), (5.4, 0.0, 0.0)),
        # Without a gimbal yaw the flight yaw already holds the turn, so only the roll goes.
        ((None, 3.8, -90.0, 180.0), (3.8, 0.0, 0.0)),
        ((20.0, 19.0, -89.5, -179.0), (200.0, 0.5, 1.0)),
        # An oblique shot keeps its roll.
        ((10.0, 9.0, -45.0, 180.0), (10.0, 45.0, 180.0)),
    ],
)
def test_photo_edit_takes_the_gimbal_heading(tags, expected) -> None:
    """The heading is the gimbal yaw, and a nadir roll near 180 becomes a turn of 180."""
    assert _photo_after(*tags) == pytest.approx(expected)


def test_opk_edit_uses_local_north() -> None:
    """compute_opk takes north as +Y of the local frame, not the ECEF north vector."""
    edit = _edit("photo.py", "xnp")
    source = (
        "def north(np):\n"
        "    if True:\n"
        "        if True:\n"
        "            xnp = np.array([0.338, 0.522, 0.783])\n"
        "            m = 1.0\n"
        f"{edit.anchor}"
        "            return xnp\n"
    )
    namespace: dict[str, object] = {}
    exec(apply(source, edit), namespace)  # noqa: S102
    assert list(namespace["north"](np)) == [0.0, 1.0, 0.0]  # type: ignore[operator]


def test_osfm_edit_puts_environment_lines_last() -> None:
    """Nonblank lines of IHV_OPENSFM_CONFIG follow every line that ODM wrote."""
    anchor = _edit("osfm.py").anchor
    assert anchor is not None
    namespace: dict[str, object] = {}
    exec(apply(_nest(anchor, 3), _edit("osfm.py")), namespace)  # noqa: S102
    env = SimpleNamespace(
        environ={"IHV_OPENSFM_CONFIG": "triangulation_threshold: 0.06\n\n  \nx: 1\n"}
    )
    _, config = namespace["run"](None, {}, ["a: 1"], ["b: 2"], env)  # type: ignore[operator]
    assert config == ["a: 1", "b: 2", "triangulation_threshold: 0.06", "x: 1"]
    _, unset = namespace["run"](  # type: ignore[operator]
        None, {}, ["a: 1"], [], SimpleNamespace(environ={})
    )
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
    with pytest.raises(ValueError, match="already holds this IHV edit"):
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
