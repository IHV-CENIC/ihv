"""Bundle adjustment with a camera rotation prior for the OpenSfM of ODM 3.6.2.

OpenSfM 3.6.2 holds camera positions to GPS in bundle adjustment, but it holds no camera
rotation. Its pan and roll priors measure the compass direction of the viewing axis. Both
return 0 when that axis is vertical, so they cannot hold the heading of a nadir shot.

This module mirrors ``sfm::BAHelpers::Bundle`` of that OpenSfM and adds one term for each
shot with OPK metadata: a relative rotation from a fixed anchor at the identity rotation.
That term is an absolute rotation prior on the shot. Its loss is quadratic, so a shot that
drifts far from its prior still feels the full pull.

The ODM layer image installs this file as ``opensfm/ihv_rotation_prior.py`` and wraps
``opensfm.reconstruction.bundle`` with :func:`wrap_bundle`. The prior applies only when the
OpenSfM config sets ``ihv_rotation_prior_sd_degrees`` above 0. Otherwise the native bundle
runs unchanged. The local bundle of incremental SfM keeps no prior.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np
from opensfm import geometry, pybundle, pygeometry, pysfm

logger = logging.getLogger(__name__)

CONFIG_KEY = "ihv_rotation_prior_sd_degrees"
ANCHOR = "ihv-rotation-prior-anchor"
# BAHelpers::Bundle locks the rig cameras of a reconstruction with this many instances or
# fewer. The up vector of the orientation_prior alignment has this deviation in radians.
_MIN_RIG_INSTANCES_TO_ADJUST = 10
_UP_VECTOR_SD = 1e-3
_UP_VECTORS = {"vertical": (0.0, 0.0, -1.0), "horizontal": (0.0, -1.0, 0.0)}
# BAHelpers::Bundle passes this unused scale group with each GPS prior.
_GPS_SCALE_GROUP = "dummy"

Bundle = Callable[[Any, Mapping[str, Any], Mapping[str, Any], Any, Mapping[str, Any]], Any]


def wrap_bundle(native: Bundle) -> Bundle:
    """Return a bundle function that adds the rotation prior when the config asks for it."""

    def bundle(
        reconstruction: Any,
        camera_priors: Mapping[str, Any],
        rig_camera_priors: Mapping[str, Any],
        gcp: Any,
        config: Mapping[str, Any],
    ) -> Any:
        if prior_sd_degrees(config) == 0:
            return native(reconstruction, camera_priors, rig_camera_priors, gcp, config)
        return bundle_with_rotation_prior(
            reconstruction, camera_priors, rig_camera_priors, gcp, config
        )

    bundle.__doc__ = native.__doc__
    bundle.__wrapped__ = native  # type: ignore[attr-defined]
    return bundle


def prior_sd_degrees(config: Mapping[str, Any]) -> float:
    """Return the prior standard deviation in degrees, or 0 when the prior is off."""
    value = float(config.get(CONFIG_KEY) or 0.0)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{CONFIG_KEY} must be a finite number of degrees, 0 or more")
    return value


def image_top_heading(rotation: np.ndarray) -> float:
    """Return the compass heading in degrees of the image top of a world-to-camera rotation."""
    top = np.asarray(rotation, dtype=float).T @ np.array([0.0, -1.0, 0.0])
    return math.degrees(math.atan2(top[0], top[1])) % 360.0


def prior_rotation(shot: Any) -> np.ndarray | None:
    """Return the world-to-camera rotation of the OPK metadata of a shot, if it has one."""
    if not shot.metadata.opk_angles.has_value:
        return None
    omega, phi, kappa = (math.radians(v) for v in shot.metadata.opk_angles.value)
    return np.asarray(geometry.rotation_from_opk(omega, phi, kappa), dtype=float)


def bundle_with_rotation_prior(
    reconstruction: Any,
    camera_priors: Mapping[str, Any],
    rig_camera_priors: Mapping[str, Any],
    gcp: Any,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Bundle adjust as the native bundle does, plus a rotation prior on each shot with OPK.

    Ground control points and GPS bias compensation are refused. The native bundle sets
    them up with C++ calls that OpenSfM 3.6.2 does not bind to Python.
    """
    if (gcp and config["bundle_use_gcp"]) or config["bundle_compensate_gps_bias"]:
        raise RuntimeError(f"{CONFIG_KEY} supports no ground control points and no GPS bias")
    start = time.perf_counter()
    ba = pybundle.BundleAdjuster()
    fix_cameras = not config["optimize_camera_parameters"]
    ba.set_use_analytic_derivatives(bool(config["bundle_analytic_derivatives"]))
    for camera in reconstruction.cameras.values():
        ba.add_camera(camera.id, camera, camera_priors[camera.id], fix_cameras)
    for point in reconstruction.points.values():
        ba.add_point(point.id, point.coordinates, False)
    up_vector = _up_vector(reconstruction, gcp, config)
    _add_rigs(ba, reconstruction, rig_camera_priors, bool(config["bundle_use_gps"]))
    for shot in reconstruction.shots.values():
        if up_vector is not None:
            ba.add_absolute_up_vector(shot.id, up_vector, _UP_VECTOR_SD)
        for point in shot.get_valid_landmarks():
            observation = shot.get_landmark_observation(point)
            ba.add_point_projection_observation(
                shot.id, point.id, observation.point, observation.scale
            )
    priors = _add_rotation_priors(ba, reconstruction, math.radians(prior_sd_degrees(config)))
    ba.set_point_projection_loss_function(
        config["loss_function"], config["loss_function_threshold"]
    )
    ba.set_internal_parameters_prior_sd(
        config["exif_focal_sd"],
        config["principal_point_sd"],
        config["radial_distortion_k1_sd"],
        config["radial_distortion_k2_sd"],
        config["tangential_distortion_p1_sd"],
        config["tangential_distortion_p2_sd"],
        config["radial_distortion_k3_sd"],
        config["radial_distortion_k4_sd"],
    )
    ba.set_num_threads(int(config["processes"]))
    ba.set_max_num_iterations(int(config["bundle_max_iterations"]))
    ba.set_linear_solver_type("SPARSE_SCHUR")
    setup = time.perf_counter()
    ba.run()
    run = time.perf_counter()
    _write_back(ba, reconstruction, update_cameras=not fix_cameras)
    end = time.perf_counter()
    summary = rotation_prior_summary(reconstruction, priors)
    logger.debug(ba.brief_report())
    logger.info("Rotation prior on %d shots: %s", len(priors), summary)
    return {
        "brief_report": ba.brief_report(),
        "wall_times": {"setup": setup - start, "run": run - setup, "teardown": end - run},
        "rotation_prior": summary,
    }


def rotation_prior_summary(
    reconstruction: Any, priors: Mapping[str, np.ndarray]
) -> dict[str, float]:
    """Return how far the shot rotations and image-top headings sit from their priors."""
    angles, headings = [], []
    for shot_id, prior in priors.items():
        rotation = reconstruction.shots[shot_id].pose.get_rotation_matrix()
        cosine = (np.trace(rotation @ prior.T) - 1.0) / 2.0
        angles.append(math.degrees(math.acos(min(1.0, max(-1.0, cosine)))))
        turn = image_top_heading(rotation) - image_top_heading(prior)
        headings.append(abs((turn + 180.0) % 360.0 - 180.0))
    if not priors:
        return {"shots": 0}
    return {
        "shots": len(priors),
        "rotation_median_degrees": float(np.median(angles)),
        "rotation_max_degrees": float(np.max(angles)),
        "heading_median_degrees": float(np.median(headings)),
        "heading_p95_degrees": float(np.percentile(headings, 95)),
        "heading_max_degrees": float(np.max(headings)),
    }


def _up_vector(reconstruction: Any, gcp: Any, config: Mapping[str, Any]) -> np.ndarray | None:
    """Return the up vector that the orientation_prior alignment adds to each shot, if any."""
    method = config["align_method"]
    if method == "auto":
        method = pysfm.BAHelpers.detect_alignment_constraints(
            reconstruction.map, dict(config), gcp if gcp is not None else []
        )
    vector = _UP_VECTORS.get(config["align_orientation_prior"])
    if method != "orientation_prior" or vector is None:
        return None
    return np.array(vector)


def _add_rigs(
    ba: Any, reconstruction: Any, rig_camera_priors: Mapping[str, Any], use_gps: bool
) -> None:
    """Add the rig cameras and rig instances, with the mean GPS prior of each instance."""
    lock = len(reconstruction.rig_instances) <= _MIN_RIG_INSTANCES_TO_ADJUST
    for rig_camera_id, rig_camera in reconstruction.rig_cameras.items():
        fixed = rig_camera_id in reconstruction.cameras or lock
        if not fixed:
            raise RuntimeError(
                f"{CONFIG_KEY} cannot adjust rig camera {rig_camera_id}: OpenSfM 3.6.2 binds "
                "no rig camera prior to Python"
            )
        ba.add_rig_camera(
            rig_camera_id, rig_camera.pose, rig_camera_priors[rig_camera_id].pose, fixed
        )
    for instance_id, instance in reconstruction.rig_instances.items():
        cameras, rig_cameras, positions, accuracies = {}, {}, [], []
        for shot_id, shot in instance.shots.items():
            cameras[shot_id] = shot.camera.id
            rig_cameras[shot_id] = shot.rig_camera_id
            gps, accuracy = shot.metadata.gps_position, shot.metadata.gps_accuracy
            if use_gps and gps.has_value and accuracy.has_value:
                positions.append(gps.value)
                accuracies.append(accuracy.value)
        ba.add_rig_instance(instance_id, instance.pose, cameras, rig_cameras, False)
        if positions:
            ba.add_rig_instance_position_prior(
                instance_id,
                np.mean(positions, axis=0),
                np.full(3, float(np.mean(accuracies))),
                _GPS_SCALE_GROUP,
            )


def _add_rotation_priors(
    ba: Any, reconstruction: Any, sd_radians: float
) -> dict[str, np.ndarray]:
    """Tie each shot with OPK metadata to its prior rotation through one fixed anchor."""
    priors = {}
    for shot in reconstruction.shots.values():
        rotation = prior_rotation(shot)
        if rotation is not None:
            priors[shot.id] = rotation
    if not priors:
        return priors
    camera_id = next(iter(reconstruction.cameras.keys()))
    ba.add_rig_camera(ANCHOR, pygeometry.Pose(), pygeometry.Pose(), True)
    ba.add_rig_instance(ANCHOR, pygeometry.Pose(), {ANCHOR: camera_id}, {ANCHOR: ANCHOR}, True)
    scale = np.eye(3) / sd_radians
    for shot_id, rotation in priors.items():
        term = pybundle.RelativeRotation(ANCHOR, shot_id, _anchor_to_shot(rotation))
        term.set_scale_matrix(scale)
        ba.add_relative_rotation(term)
    # Only these terms use the relative motion loss. The default Cauchy loss would let a
    # shot that drifts several deviations away escape its prior.
    ba.set_relative_motion_loss_function("TrivialLoss", 1.0)
    return priors


def _anchor_to_shot(rotation: np.ndarray) -> np.ndarray:
    """Return the relative rotation term that is 0 when the shot has this rotation.

    The bundle adjuster keeps each pose as a camera-to-world rotation, and the residual of a
    relative rotation is log(Rij Ri^T Rj). With the anchor at the identity, the residual is 0
    when Rij is the inverse of the camera-to-world rotation of the shot. That inverse is the
    world-to-camera rotation of the prior. A nadir rotation equals its own inverse, so only an
    oblique shot shows the difference: the opposite sign held it at the mirrored attitude.
    """
    pose = pygeometry.Pose()
    pose.set_rotation_matrix(rotation)
    return np.asarray(pose.rotation, dtype=float)


def _write_back(ba: Any, reconstruction: Any, update_cameras: bool) -> None:
    """Copy the adjusted cameras, poses, points, and reprojection errors into the map."""
    if update_cameras:
        for camera in reconstruction.cameras.values():
            for key, value in ba.get_camera(camera.id).get_parameters_map().items():
                camera.set_parameter_value(key, value)
    for instance_id, instance in reconstruction.rig_instances.items():
        instance.pose = _finite_pose(ba.get_rig_instance_pose(instance_id), instance_id)
    for rig_camera_id, rig_camera in reconstruction.rig_cameras.items():
        rig_camera.pose = _finite_pose(ba.get_rig_camera_pose(rig_camera_id), rig_camera_id)
    for point in reconstruction.points.values():
        adjusted = ba.get_point(point.id)
        if not np.all(np.isfinite(adjusted.p)):
            raise RuntimeError(f"Point {point.id} has NaN or INF values")
        point.coordinates = adjusted.p
        point.reprojection_errors = adjusted.reprojection_errors


def _finite_pose(pose: Any, owner: str) -> Any:
    """Return the pose, or stop when the adjustment left a NaN or INF value in it."""
    if not (np.all(np.isfinite(pose.rotation)) and np.all(np.isfinite(pose.translation))):
        raise RuntimeError(f"{owner} has NaN or INF values")
    return pose
