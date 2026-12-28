"""Compare the camera poses of one ODM workspace with the DJI tags.

The ``ihv-odm`` image installs this file as ``/opt/ihv-odm/pose_gate.py``. It has two commands:

    python3 pose_gate.py [--accept-scatter] WORKSPACE OUT.json
    python3 pose_gate.py --heading-check [--accept-scatter] WORKSPACE OUT.json

For each shot of one band (G for multispectral sets), the true heading is GimbalYawDegree, plus
180 degrees when GimbalRollDegree is near 180, and the true tilt is GimbalPitchDegree. The
reconstructed heading is the image top of the shot, and the reconstructed tilt is the elevation
of its optical axis. The OPK of ``opensfm/exif``, which set the start poses and the rotation
prior, gets the same two measures.

The heading difference of each camera (reconstructed minus tag) is fitted with a line against
capture time, one line for each flight. The DJI yaw estimate drifts during some flights, so a
correct reconstruction moves each camera away from the set median to its true heading, along a
line. A processing group holds several flights, and each flight has its own offset. A new
flight starts after a gap of more than 10 minutes, or where the capture number starts again, as
in the home-shot step. A camera is bad when its heading is more than 20 degrees from the line
of its flight, its tilt is more than 20 degrees from the tag, or its whole rotation is more
than 20 degrees from the tag attitude turned onto the line. The last test is for oblique sets,
where a camera can flip about its image x-axis to the twin pose of a flat scene
(Cd 2025-12-17 ``_015``, December 22). It measures from the line, so a drift of more than 20
degrees does not make the cameras at the end of a flight bad (Ce 2025-12-16 ``_005``, 22
degrees in 26 minutes, December 24).

The gate passes with no bad camera, 95% of headings within 3 degrees of the line of their
flight, and 95% of the band images kept in the reconstruction, or 90% for an oblique set.
Oblique flights keep away from the trees at the edges of a block, so their images overlap less
(our decision of December 24). A smooth bend of the reconstruction also follows a line, so the
row check on the map stays the second test.

The heading check runs on the incremental reconstruction, before any offset. It applies the
limits of a straightforward correction in
``tmp/tasks/map/odm-production-port-1222/README.md``: a flat line, few outliers, a small
residual, no offset that depends on the flight direction, and a small median offset. It also
requires the gimbal heading as the yaw of each band image in ``images.json``, which only the
dataset stage of ``ihv-odm`` writes. Each flight takes the line tests and the offset test on
its own, and its record gives its offset to ``heading_offset.py``.

``--accept-scatter`` passes the scatter tests: the RMS about the line in the heading check,
and the 95% within 3 degrees in the gate. We give it only to a rerun that we review before it
replaces the published map (Cd 2025-12-17, our decision of December 28). Bad cameras and the
other tests still apply, and the record names each test that the waiver passed. Each command
writes its record and exits 0. The caller reads ``gate_pass`` or ``straightforward``.
"""

from __future__ import annotations

import argparse
import calendar
import json
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

TAGS = ("GimbalYawDegree", "GimbalRollDegree", "GimbalPitchDegree")
G_BAND = re.compile(r"_MS_G[_.]")
STAMP = re.compile(r"DJI_(\d{14})_")
NUMBER = re.compile(r"DJI_\d{14}_(\d{4})")

# The second line fit leaves out cameras further than this from the first line.
OUTLIER_DEG = 10.0
# Gate limits of the catalog pose trials.
BAD_DEG = 20.0
WITHIN_DEG = 3.0
GATE_SHARE = 0.95
# Share of band images kept for a set whose median gimbal pitch is above NADIR_PITCH_DEG.
OBLIQUE_KEPT_SHARE = 0.90
# Limits of a straightforward heading correction, from the drift fits of 151 surveyed sets.
NADIR_PITCH_DEG = -80.0
CHANGE_LIMIT_DEG = 3.0
OUTLIER_SHARE_LIMIT = 0.05
RMS_LIMIT_DEG = 2.0
OFFSET_LIMIT_DEG = 3.0
HEADING_TERM_DROP_LIMIT_DEG = 0.5
# The flight split of split_flights in ingestion/odm/direct/home_shots.py: a new flight starts
# after this gap, or where the capture number falls back by more than RESTART_DROP or after
# more than RESTART_GAP_S seconds.
FLIGHT_GAP_S = 600
RESTART_DROP = 20
RESTART_GAP_S = 60
# The ihv-odm dataset stage stores the gimbal heading as the yaw. Stock ODM stores the flight
# yaw and turns return legs, so a database from it differs from the tags.
DATABASE_YAW_LIMIT_DEG = 0.1

Matrix = Any
OpkRotation = Callable[[float, float, float], Matrix]


def axis_angle(v: Sequence[float]) -> np.ndarray:
    """Return the rotation matrix of an axis-angle vector."""
    vector = np.asarray(v, float)
    t = float(np.linalg.norm(vector))
    if t < 1e-12:
        return np.eye(3)
    k = vector / t
    cross = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(t) * cross + (1 - math.cos(t)) * cross @ cross


def heading_and_tilt(rotation: Matrix) -> tuple[float, float]:
    """Return the image-top heading and axis elevation of a world-to-camera rotation."""
    r = np.asarray(rotation)
    top = r.T @ np.array([0.0, -1.0, 0.0])
    axis = r.T @ np.array([0.0, 0.0, 1.0])
    heading = math.degrees(math.atan2(top[0], top[1])) % 360.0
    tilt = math.degrees(math.asin(max(-1.0, min(1.0, float(axis[2])))))
    return heading, tilt


def tag_rotation(heading: float, tilt: float) -> np.ndarray:
    """Return the world-to-camera rotation of an image-top heading and an optical-axis tilt."""
    y, p = math.radians(heading), math.radians(tilt)
    axis = np.array([math.cos(p) * math.sin(y), math.cos(p) * math.cos(y), math.sin(p)])
    top = np.array([-math.sin(p) * math.sin(y), -math.sin(p) * math.cos(y), math.cos(p)])
    return np.stack([np.cross(axis, top), -top, axis])


def rotation_gap(first: Matrix, second: Matrix) -> float:
    """Return the angle in degrees of the rotation between two rotation matrices."""
    cosine = (float(np.trace(np.asarray(first) @ np.asarray(second).T)) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def turn(a: float, b: float) -> float:
    """Return a minus b in degrees, wrapped to -180 to 180."""
    return (a - b + 180.0) % 360.0 - 180.0


def stats(values: Sequence[float]) -> dict[str, Any] | None:
    """Return the median, 10th and 90th percentiles, and shares of one difference list."""
    if not values:
        return None
    a = np.abs(values)
    return {
        "shots": len(values),
        "median": round(float(np.median(values)), 2),
        "p10": round(float(np.percentile(values, 10)), 2),
        "p90": round(float(np.percentile(values, 90)), 2),
        "abs_p95": round(float(np.percentile(a, 95)), 2),
        "within_3": round(float(np.mean(a <= WITHIN_DEG)), 4),
        "over_20": int(np.sum(a > BAD_DEG)),
    }


def read_tags(path: Path) -> dict[str, float | None]:
    """Return the DJI XMP gimbal tags of one image file."""
    data = path.read_bytes()
    found: dict[str, float | None] = {}
    for tag in TAGS:
        hit = re.search(rb"drone-dji:" + tag.encode() + rb'="([-+0-9.]+)"', data)
        found[tag] = float(hit.group(1)) if hit else None
    return found


def capture_seconds(row: Mapping[str, Any]) -> float | None:
    """Return the capture time of a row in seconds, or None without a time.

    The DJI_YYYYMMDDHHMMSS file name stamp comes first, as in the trials. Without it, the
    ``utc_time`` of the ODM image database (milliseconds) gives the time.
    """
    hit = STAMP.search(str(row["name"]))
    if hit:
        return float(calendar.timegm(time.strptime(hit.group(1), "%Y%m%d%H%M%S")))
    utc = row.get("utc_ms")
    return float(utc) / 1000.0 if utc is not None else None


def capture_minutes(row: Mapping[str, Any]) -> float | None:
    """Return the capture time of a row in minutes, or None without a time."""
    seconds = capture_seconds(row)
    return None if seconds is None else seconds / 60.0


def _capture_number(row: Mapping[str, Any]) -> int | None:
    """Return the capture number of the DJI name of a row, or None without one."""
    hit = NUMBER.search(str(row["name"]))
    return int(hit.group(1)) if hit else None


def split_flights(rows: Sequence[Mapping[str, Any]]) -> list[list[int]]:
    """Return the row indexes of each flight, in capture time order.

    A new flight starts after more than :data:`FLIGHT_GAP_S` seconds, or where the capture
    number falls back by more than :data:`RESTART_DROP` or after more than
    :data:`RESTART_GAP_S` seconds, as in the next folder of a group. A small fall a second
    later is the same flight: the M3M can number two captures out of order. These are the rules
    of the home-shot step, which this script cannot import in the ODM image. Without a capture
    time on every row, the rows form one flight.
    """
    seconds = [capture_seconds(r) for r in rows]
    times = [s for s in seconds if s is not None]
    if len(times) < len(rows):
        return [list(range(len(rows)))]
    order = sorted(range(len(rows)), key=lambda i: (times[i], str(rows[i]["name"])))
    flights = [order[:1]] if order else []
    for last, index in zip(order, order[1:], strict=False):
        if _starts_flight(rows[last], rows[index], times[index] - times[last]):
            flights.append([])
        flights[-1].append(index)
    return flights


def _starts_flight(last: Mapping[str, Any], row: Mapping[str, Any], gap: float) -> bool:
    """Return whether a row starts a new flight, a gap in seconds after the row before it."""
    before, number = _capture_number(last), _capture_number(row)
    drop = before - number if before is not None and number is not None else 0
    return gap > FLIGHT_GAP_S or drop > 0 and (drop > RESTART_DROP or gap > RESTART_GAP_S)


def _line_fit(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Fit the heading difference d of the rows with a line against capture time.

    The second fit leaves out cameras more than 10 degrees from the first line. Without a time
    on every row, or with fewer than 3 rows, the line is flat at the median. Returns the
    record, the residual of each row, and the mask of rows in the second fit.
    """
    d = np.array([r["d"] for r in rows], float)
    times = [capture_minutes(r) for r in rows]
    timed = len(rows) >= 3 and all(v is not None for v in times)
    if not timed:
        median = float(np.median(d))
        res = np.array([turn(v, median) for v in d])
        start = end = median
        slope, minutes, fit = 0.0, 0.0, np.ones(len(d), bool)
    else:
        t = np.array(times, float) - min(v for v in times if v is not None)
        a = np.c_[np.ones(len(t)), t]
        fit = np.ones(len(t), bool)
        for _ in range(2):
            coef = np.linalg.lstsq(a[fit], d[fit], rcond=None)[0]
            res = d - a @ coef
            fit = np.abs(res) <= OUTLIER_DEG
            if fit.sum() < 3:
                fit = np.ones(len(t), bool)
        start, slope = float(coef[0]), float(coef[1])
        minutes = float(t.max())
        end = start + slope * minutes
    record = {
        "timed": timed,
        "minutes": round(minutes, 2),
        "start": round(start, 2),
        "end": round(end, 2),
        "deg_per_min": round(slope, 3),
    } | _residual_summary(res, fit)
    return record, res, fit


def _residual_summary(res: np.ndarray, fit: np.ndarray) -> dict[str, Any]:
    """Return the RMS of the fitted rows, the outliers, and the shares of the residuals."""
    absres = np.abs(res)
    return {
        "rms": round(float(np.sqrt(np.mean(res[fit] ** 2))), 2),
        "outliers": int((~fit).sum()),
        "within_3": round(float(np.mean(absres <= WITHIN_DEG)), 4),
        "over_20": int(np.sum(absres > BAD_DEG)),
    }


def flight_lines(
    rows: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any], np.ndarray]:
    """Fit a time line for each flight of the rows, and set the ``flight`` number of each row.

    Returns the record of each flight (its number, first and last shot, shots, and line), the
    time line of all rows, and the residual of each row from the line of its flight. With one
    flight, the time line is the line of that flight. With several, it gives the number of
    flights and the residuals of all of them.
    """
    residual, fit = np.zeros(len(rows)), np.ones(len(rows), bool)
    flights, lines = [], []
    for number, indexes in enumerate(split_flights(rows), start=1):
        line, res, kept = _line_fit([rows[i] for i in indexes])
        residual[indexes], fit[indexes] = res, kept
        for i in indexes:
            rows[i]["flight"] = number
        first, last = rows[indexes[0]]["name"], rows[indexes[-1]]["name"]
        flights.append({"flight": number, "first": first, "last": last, "shots": len(indexes)})
        flights[-1].update(line)
        lines.append(line)
    if len(lines) == 1:
        return flights, lines[0], residual
    timed = all(line["timed"] for line in lines)
    combined = {"timed": timed, "flights": len(lines)} | _residual_summary(residual, fit)
    return flights, combined, residual


def heading_term_drop(rows: Sequence[Mapping[str, Any]]) -> float | None:
    """Return how much heading terms lower the RMS of the time line, in degrees.

    The terms are sin h, cos h, sin 2h, and cos 2h of the tag heading. A mapping mission flies
    its lines in alternate directions, so an offset that changes from line to line shows as a
    heading term. Returns None without a capture time on every row or with fewer than 8 rows.
    """
    record, _, fit = _line_fit(rows)
    if not record["timed"] or int(fit.sum()) < 8:
        return None
    times = np.array([capture_minutes(r) for r in rows], float)
    t = times - times.min()
    h = np.radians([float(r["true"]) for r in rows])
    d = np.array([r["d"] for r in rows], float)
    line = np.c_[np.ones(len(t)), t]
    terms = np.c_[line, np.sin(h), np.cos(h), np.sin(2 * h), np.cos(2 * h)]
    rms = []
    for a in (line, terms):
        coef = np.linalg.lstsq(a[fit], d[fit], rcond=None)[0]
        rms.append(float(np.sqrt(np.mean((d[fit] - a[fit] @ coef) ** 2))))
    return round(rms[0] - rms[1], 3)


def band_filter(names: Sequence[str]) -> Callable[[str], bool]:
    """Return the test for the band to measure: G for multispectral sets, else every image.

    DJI names end in _MS_G.TIF, or in _MS_G_pointN.TIF on UgCS missions.
    """
    if any(G_BAND.search(n) for n in names):
        return lambda n: bool(G_BAND.search(n))
    return lambda n: True


def _database(work: Path) -> dict[str, dict[str, Any]]:
    """Return the ODM image database of the workspace by file name, or nothing without one."""
    path = work / "images.json"
    if not path.exists():
        return {}
    return {str(p["filename"]): p for p in json.loads(path.read_text()) if p.get("filename")}


def _reconstruction(work: Path) -> tuple[Path, list[dict[str, Any]]]:
    """Return the path and the components of the reconstruction of the workspace."""
    opensfm = work / "opensfm"
    path = opensfm / "reconstruction.topocentric.json"
    if not path.exists():
        path = opensfm / "reconstruction.json"
    return path, json.loads(path.read_text())


def measure(work: Path, opk_rotation: OpkRotation | None = None) -> dict[str, Any]:
    """Return the pose comparison of an ODM workspace, with one row for each band shot.

    Args:
        work: ODM project folder with ``images/`` and ``opensfm/``.
        opk_rotation: OpenSfM ``geometry.rotation_from_opk``. Without it, the record has no
            measures of the OPK start poses.

    Returns:
        The summary of the comparison, its time line, the line of each flight, and the rows.
    """
    path, components = _reconstruction(work)
    shots = {name: s for c in components for name, s in c["shots"].items()}
    images = sorted(p.name for p in (work / "images").iterdir())
    keep = band_filter(images)
    band_images = [n for n in images if keep(n)]
    database = _database(work)
    rows = []
    rotations = []
    for name in sorted(n for n in shots if keep(n)):
        t = read_tags(work / "images" / name)
        yaw, pitch = t["GimbalYawDegree"], t["GimbalPitchDegree"]
        if yaw is None or pitch is None:
            continue
        roll = t["GimbalRollDegree"] or 0.0
        true = (yaw + (180.0 if abs(roll) > 90 else 0.0)) % 360.0
        rotation = axis_angle(shots[name]["rotation"])
        heading, tilt = heading_and_tilt(rotation)
        attitude = tag_rotation(true, pitch)
        row: dict[str, Any] = {
            "name": name,
            "true": round(true, 2),
            "tag_tilt": pitch,
            "recon": round(heading, 2),
            "tilt": round(tilt, 2),
            "d": round(turn(heading, true), 2),
            "tilt_gap": round(tilt - pitch, 2),
            "rotation_gap": round(rotation_gap(rotation, attitude), 2),
        }
        record = database.get(name, {})
        if record.get("utc_time") is not None:
            row["utc_ms"] = float(record["utc_time"])
        if record.get("yaw") is not None:
            row["db_yaw"] = float(record["yaw"])
        exif = work / "opensfm" / "exif" / f"{name}.exif"
        opk = json.loads(exif.read_text()).get("opk") if exif.exists() else None
        if opk and opk_rotation is not None:
            prior = opk_rotation(*(math.radians(opk[k]) for k in ("omega", "phi", "kappa")))
            p_heading, p_tilt = heading_and_tilt(prior)
            row["prior_rotation_gap"] = round(rotation_gap(prior, attitude), 2)
            row["prior_d"] = round(turn(p_heading, true), 2)
            row["prior_tilt_gap"] = round(p_tilt - pitch, 2)
        rows.append(row)
        rotations.append(rotation)
    if not rows:
        raise SystemExit(f"{work}: no band shot of the reconstruction has DJI gimbal tags")
    median = float(np.median([r["d"] for r in rows]))
    pitch = round(float(np.median([r["tag_tilt"] for r in rows])), 2)
    spread = [abs(turn(r["d"], median)) for r in rows]
    flights, line, residual = flight_lines(rows)
    for r, rotation, e in zip(rows, rotations, residual, strict=True):
        on_line = tag_rotation(r["true"] + r["d"] - float(e), r["tag_tilt"])
        r["line_rotation_gap"] = round(rotation_gap(rotation, on_line), 2)
    bad = [
        r["name"]
        for r, e in zip(rows, residual, strict=True)
        if abs(e) > BAD_DEG or abs(r["tilt_gap"]) > BAD_DEG or r["line_rotation_gap"] > BAD_DEG
    ]
    return {
        "workspace": str(work),
        "reconstruction": str(path),
        "components": len(components),
        "band_images": len(band_images),
        "band_shots": len(rows),
        "kept": round(len(rows) / max(1, len(band_images)), 4),
        "median_tag_pitch": pitch,
        "kept_limit": GATE_SHARE if pitch <= NADIR_PITCH_DEG else OBLIQUE_KEPT_SHARE,
        "recon_minus_true": stats([r["d"] for r in rows]),
        "tilt_recon_minus_tag": stats([r["tilt_gap"] for r in rows]),
        "rotation_recon_minus_tag": stats([r["rotation_gap"] for r in rows]),
        "rotation_recon_minus_line": stats([r["line_rotation_gap"] for r in rows]),
        "prior_rotation_minus_tag": stats(
            [r["prior_rotation_gap"] for r in rows if "prior_rotation_gap" in r]
        ),
        "prior_minus_true": stats([r["prior_d"] for r in rows if "prior_d" in r]),
        "prior_tilt_minus_tag": stats(
            [r["prior_tilt_gap"] for r in rows if "prior_tilt_gap" in r]
        ),
        "within3_of_median": round(float(np.mean(np.array(spread) <= WITHIN_DEG)), 4),
        "time_line": line,
        "flights": flights,
        "within3_of_line": line["within_3"],
        "bad": len(bad),
        "bad_names": bad[:50],
        "rows": rows,
    }


def gate_pass(result: Mapping[str, Any], *, accept_scatter: bool = False) -> bool:
    """Return whether a pose comparison passes the gate of the catalog pose trials.

    With ``accept_scatter``, the share of headings within 3 degrees of their line is not
    tested.
    """
    return bool(
        result["bad"] == 0
        and (accept_scatter or result["within3_of_line"] >= GATE_SHARE)
        and result["kept"] >= result["kept_limit"]
    )


def heading_check(
    result: Mapping[str, Any], *, accept_scatter: bool = False
) -> dict[str, Any]:
    """Return the nadir test, the offsets, and the straightforward-correction tests of a set.

    Each flight takes the line tests and the offset test on its own. With several flights, the
    name of each of these tests starts with ``flight N:``.

    Args:
        result: Pose comparison of the incremental reconstruction, from :func:`measure`.
        accept_scatter: Whether the RMS about the line passes by our waiver.

    Returns:
        ``nadir``, the median tag pitch, the median offset of all shots, each flight with its
        offset, each test with its value and limit, and ``straightforward`` when every test
        passes.
    """
    rows = result["rows"]
    pitch = result["median_tag_pitch"]
    several = len(result["flights"]) > 1
    gaps = [abs(turn(r["db_yaw"], r["true"])) for r in rows if "db_yaw" in r]
    database_gap = max(gaps) if len(gaps) == len(rows) else None
    timed = all(flight["timed"] for flight in result["flights"])
    checks = [
        _check(
            "image database heading from the gimbal tags",
            database_gap,
            DATABASE_YAW_LIMIT_DEG,
            database_gap is not None and database_gap <= DATABASE_YAW_LIMIT_DEG,
        ),
        _check("capture time on every shot", timed, True, timed),
    ]
    flights = []
    for flight in result["flights"]:
        flight_rows = [r for r in rows if r["flight"] == flight["flight"]]
        offset = float(np.median([r["d"] for r in flight_rows]))
        tests = _flight_checks(flight, flight_rows, offset, accept_scatter=accept_scatter)
        prefix = f"flight {flight['flight']}: " if several else ""
        checks += [test | {"test": prefix + test["test"]} for test in tests]
        passed = all(test["passed"] for test in tests)
        flights.append(flight | {"offset": round(offset, 2), "straightforward": passed})
    checks.append(
        _check(
            "share of band images kept",
            result["kept"],
            result["kept_limit"],
            result["kept"] >= result["kept_limit"],
        )
    )
    return {
        "workspace": result["workspace"],
        "nadir": pitch <= NADIR_PITCH_DEG,
        "median_tag_pitch": pitch,
        "offset": round(float(np.median([r["d"] for r in rows])), 2),
        "time_line": result["time_line"],
        "flights": flights,
        "accept_scatter": accept_scatter,
        "tests": checks,
        "failed": [c["test"] for c in checks if not c["passed"]],
        "straightforward": all(c["passed"] for c in checks),
    }


def _flight_checks(
    line: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    offset: float,
    *,
    accept_scatter: bool,
) -> list[dict[str, Any]]:
    """Return the line tests and the offset test of one flight."""
    change = abs(line["end"] - line["start"])
    outliers = line["outliers"] / len(rows)
    drop = heading_term_drop(rows)
    return [
        _check(
            "change along the time line", change, CHANGE_LIMIT_DEG, change <= CHANGE_LIMIT_DEG
        ),
        _check(
            "share of cameras off the line",
            outliers,
            OUTLIER_SHARE_LIMIT,
            outliers <= OUTLIER_SHARE_LIMIT,
        ),
        _check(
            "RMS about the line",
            line["rms"],
            RMS_LIMIT_DEG,
            line["rms"] <= RMS_LIMIT_DEG,
            waived=accept_scatter,
        ),
        _check(
            "size of the median offset",
            abs(offset),
            OFFSET_LIMIT_DEG,
            abs(offset) <= OFFSET_LIMIT_DEG,
        ),
        _check(
            "RMS drop from heading terms",
            drop,
            HEADING_TERM_DROP_LIMIT_DEG,
            drop is not None and drop < HEADING_TERM_DROP_LIMIT_DEG,
        ),
    ]


def _check(
    test: str, value: Any, limit: Any, passed: bool, *, waived: bool = False
) -> dict[str, Any]:
    """Return one test of the heading check with its measured value and limit.

    A failed test that our waiver covers passes, and its record says ``waived``.
    """
    shown = round(float(value), 4) if isinstance(value, float) else value
    record = {"test": test, "value": shown, "limit": limit, "passed": bool(passed or waived)}
    if waived and not passed:
        record["waived"] = True
    return record


def _opk_rotation() -> OpkRotation | None:
    """Return OpenSfM's OPK rotation, which exists only in the ODM image."""
    try:
        from opensfm import geometry
    except ImportError:
        return None
    return geometry.rotation_from_opk


def main(argv: Sequence[str] | None = None) -> int:
    """Write the gate or the heading check of a workspace and print its summary."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--heading-check", action="store_true")
    parser.add_argument("--accept-scatter", action="store_true")
    parser.add_argument("workspace", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    result = measure(args.workspace, _opk_rotation())
    accept = args.accept_scatter
    if args.heading_check:
        record = heading_check(result, accept_scatter=accept)
        print(json.dumps({k: v for k, v in record.items() if k != "tests"}, indent=1))
        for check in record["tests"]:
            print(json.dumps(check))
        args.out.write_text(json.dumps(record | {"rows": result["rows"]}, indent=1))
        return 0
    passed = gate_pass(result, accept_scatter=accept)
    record = dict(result) | {"accept_scatter": accept, "gate_pass": passed}
    print(json.dumps({k: v for k, v in record.items() if k != "rows"}, indent=1))
    args.out.write_text(json.dumps(record, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
