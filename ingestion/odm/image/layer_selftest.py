"""Check the edits of the ODM layer image inside that image.

The image build runs this script after patch_odm.py, from /code so that opendm imports. It
stops the build when the OPK of ODM does not give the yaw back as the OpenSfM heading at any
longitude, when the installed OpenSfM does not call the rotation prior, when the prior does
not hold a heading on a synthetic nadir block or the whole rotation of an oblique shot, or when
the Python mirror of the native bundle no longer matches the native C++ bundle.

Usage: cd /code && python3 layer_selftest.py
"""

from __future__ import annotations

import math
import sys
from typing import Any

import numpy as np
from opensfm import config as opensfm_config
from opensfm import geometry, pygeometry, pymap, pysfm, reconstruction, types
from opensfm import ihv_rotation_prior as prior
from opendm.photo import ODM_Photo

CAMERA = "synthetic-nadir"
LONELY = "shot-without-points"
OBLIQUE = "oblique-shot-without-points"
OBLIQUE_TILT = -60.0
HEIGHT_M = 20.0
FOCAL = 0.85


def nadir(heading: float) -> np.ndarray:
    """Return the world-to-camera rotation of a nadir camera with its image top on heading."""
    return oblique(heading, -90.0)


def oblique(heading: float, tilt: float) -> np.ndarray:
    """Return the world-to-camera rotation of a level camera on heading, tilt degrees down."""
    h, t = math.radians(heading), math.radians(tilt)
    y = -np.array([-math.sin(t) * math.sin(h), -math.sin(t) * math.cos(h), math.cos(t)])
    z = np.array([math.cos(t) * math.sin(h), math.cos(t) * math.cos(h), math.sin(t)])
    return np.stack([np.cross(y, z), y, z])


def rotation_angle(a: np.ndarray, b: np.ndarray) -> float:
    """Return the angle in degrees of the rotation between two rotation matrices."""
    cosine = (float(np.trace(a @ b.T)) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def opk_heading(longitude: float, yaw: float) -> float:
    """Return the OpenSfM image-top heading of the OPK that ODM computes for a nadir shot."""
    photo = object.__new__(ODM_Photo)
    photo.latitude, photo.longitude, photo.altitude = 38.46, longitude, 27.0
    photo.yaw, photo.pitch, photo.roll = yaw, 0.0, 0.0
    photo.compute_opk()
    angles = np.radians([photo.omega, photo.phi, photo.kappa])
    return prior.image_top_heading(geometry.rotation_from_opk(*angles))


def opk_degrees(rotation: np.ndarray) -> np.ndarray:
    """Return OPK metadata degrees that rotation_from_opk turns back into this rotation."""
    angles = np.degrees(geometry.opk_from_rotation(rotation))
    back = geometry.rotation_from_opk(*np.radians(angles))
    if not np.allclose(back, rotation, atol=1e-9):
        raise AssertionError("opk_from_rotation does not invert rotation_from_opk")
    return angles


def block(start_turn: float, seed: int = 7) -> tuple[types.Reconstruction, dict[str, float]]:
    """Return a 5 by 6 lawnmower block of nadir shots over ground points, and true headings.

    Each start pose is turned by start_turn degrees from the truth. The OPK metadata holds the
    true rotation. Two more shots have GPS and OPK metadata for heading 30 but observe no
    point, and both always start nadir at heading 0. The first has a nadir prior. The second
    has an oblique prior, OBLIQUE_TILT degrees down, which is not its own inverse.
    """
    rng = np.random.default_rng(seed)
    rec = types.Reconstruction()
    camera = pygeometry.Camera.create_perspective(FOCAL, 0.0, 0.0)
    camera.id = CAMERA
    rec.add_camera(camera)
    truth, shots = {}, []
    for row in range(5):
        for col in range(6):
            heading = 0.0 if row % 2 == 0 else 180.0
            centre = np.array([col * 6.0, row * 7.0, HEIGHT_M])
            shots.append((f"shot-{row}-{col}", heading, centre))
    observing = list(shots)
    shots.append((LONELY, 30.0, np.array([15.0, 14.0, HEIGHT_M])))
    shots.append((OBLIQUE, 30.0, np.array([21.0, 14.0, HEIGHT_M])))
    for shot_id, heading, centre in shots:
        tilt = OBLIQUE_TILT if shot_id == OBLIQUE else -90.0
        true_rotation = oblique(heading, tilt)
        start = nadir(0.0 if shot_id in (LONELY, OBLIQUE) else heading + start_turn)
        pose = pygeometry.Pose()
        pose.set_rotation_matrix(start)
        pose.set_origin(centre + rng.normal(0.0, 0.05, 3))
        shot = rec.create_shot(shot_id, CAMERA, pose)
        shot.metadata.gps_position.value = centre + rng.normal(0.0, 0.02, 3)
        shot.metadata.gps_accuracy.value = 0.05
        shot.metadata.opk_angles.value = opk_degrees(true_rotation)
        shot.metadata.opk_accuracy.value = 1.0
        truth[shot_id] = heading
    points = np.column_stack(
        [
            rng.uniform(-8.0, 38.0, 900),
            rng.uniform(-8.0, 36.0, 900),
            rng.uniform(-0.5, 0.5, 900),
        ]
    )
    for index, xyz in enumerate(points):
        point_id = f"point-{index}"
        rec.create_point(point_id, xyz + rng.normal(0.0, 0.05, 3))
        for shot_id, heading, centre in observing:
            camera_xyz = nadir(heading) @ (xyz - centre)
            image = camera_xyz[:2] / camera_xyz[2] * FOCAL
            if camera_xyz[2] <= 0 or np.max(np.abs(image)) > 0.5:
                continue
            image = image + rng.normal(0.0, 2e-4, 2)
            observation = pymap.Observation(image[0], image[1], 0.004, 0, 0, 0, index)
            rec.add_observation(shot_id, point_id, observation)
    return rec, truth


def bundle_inputs(
    rec: types.Reconstruction,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return the config of both bundles and the camera and rig priors of the block."""
    config = opensfm_config.default_config()
    config["align_method"] = "naive"
    config["optimize_camera_parameters"] = False
    return config, {c.id: c for c in rec.cameras.values()}, dict(rec.rig_cameras.items())


def run(rec: types.Reconstruction, sd_degrees: float | None) -> None:
    """Bundle the block through opensfm.reconstruction.bundle with or without the prior."""
    config, priors, rig_priors = bundle_inputs(rec)
    if sd_degrees is not None:
        config[prior.CONFIG_KEY] = sd_degrees
    reconstruction.bundle(rec, priors, rig_priors, None, config)


def native(rec: types.Reconstruction) -> None:
    """Bundle the block with the native C++ bundle and the same config."""
    config, priors, rig_priors = bundle_inputs(rec)
    pysfm.BAHelpers.bundle(rec.map, priors, rig_priors, [], config)


def heading_errors(rec: types.Reconstruction, truth: dict[str, float]) -> dict[str, float]:
    """Return the absolute image-top heading error in degrees of each shot."""
    errors = {}
    for shot_id, heading in truth.items():
        found = prior.image_top_heading(rec.shots[shot_id].pose.get_rotation_matrix())
        errors[shot_id] = abs((found - heading + 180.0) % 360.0 - 180.0)
    return errors


def check(name: str, ok: bool, detail: str) -> bool:
    """Print one result line and return whether it passed."""
    print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
    return ok


def main() -> int:
    """Run each check and return 1 when any check fails."""
    results = []
    opk_gap = max(
        abs((opk_heading(longitude, yaw) - yaw + 180.0) % 360.0 - 180.0)
        for longitude in (-122.89, -90.0, 10.0, 150.0)
        for yaw in (12.4, 200.0)
    )
    results.append(
        check("opk frame", opk_gap < 0.01, f"largest OPK heading gap {opk_gap:.4f} degrees")
    )
    wrapped = reconstruction.bundle
    results.append(
        check(
            "installed",
            getattr(wrapped, "__module__", "") == prior.__name__
            and getattr(wrapped, "__wrapped__", None) is not None,
            f"opensfm.reconstruction.bundle is {wrapped.__module__}.{wrapped.__name__}",
        )
    )

    mirrored, _ = block(start_turn=3.0)
    reference, _ = block(start_turn=3.0)
    run(mirrored, sd_degrees=1e9)
    native(reference)
    origin_gap = max(
        float(np.linalg.norm(mirrored.shots[s].pose.get_origin() - shot.pose.get_origin()))
        for s, shot in reference.shots.items()
    )
    # Compare matrices: a turn of 180 degrees has two opposite axis-angle vectors. The shot
    # without points has only its prior on its rotation, so any weight moves it.
    rotation_gap = max(
        float(
            np.max(
                np.abs(
                    mirrored.shots[s].pose.get_rotation_matrix()
                    - shot.pose.get_rotation_matrix()
                )
            )
        )
        for s, shot in reference.shots.items()
        if s not in (LONELY, OBLIQUE)
    )
    point_gap = max(
        float(np.linalg.norm(mirrored.points[p].coordinates - point.coordinates))
        for p, point in reference.points.items()
    )
    results.append(
        check(
            "mirror",
            origin_gap < 1e-4 and rotation_gap < 1e-5 and point_gap < 1e-4,
            f"largest gaps: origin {origin_gap:.2e} m, rotation matrix {rotation_gap:.2e}, "
            f"point {point_gap:.2e} m",
        )
    )

    held, truth = block(start_turn=0.0)
    run(held, sd_degrees=1.0)
    errors = heading_errors(held, truth)
    results.append(
        check(
            "lonely shot",
            errors[LONELY] < 0.5,
            f"a shot with no points ends {errors[LONELY]:.3f} degrees from its prior heading",
        )
    )

    found = held.shots[OBLIQUE].pose.get_rotation_matrix()
    gap = rotation_angle(found, oblique(truth[OBLIQUE], OBLIQUE_TILT))
    results.append(
        check(
            "oblique shot",
            gap < 0.5,
            f"a shot with no points and a {OBLIQUE_TILT:.0f} degree prior ends {gap:.3f} "
            "degrees from its prior rotation",
        )
    )

    turned, truth = block(start_turn=15.0)
    run(turned, sd_degrees=1.0)
    errors = heading_errors(turned, truth)
    worst = max(v for k, v in errors.items() if k not in (LONELY, OBLIQUE))
    results.append(
        check("turned start", worst < 0.5, f"largest heading error {worst:.3f} degrees")
    )

    plain, truth = block(start_turn=0.0)
    run(plain, sd_degrees=None)
    errors = heading_errors(plain, truth)
    results.append(
        check(
            "off by default",
            errors[LONELY] > 29.0,
            f"without the key a shot with no points stays {errors[LONELY]:.3f} degrees off",
        )
    )
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
