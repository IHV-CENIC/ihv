"""Scale a published multispectral map to reflectance with the panel factors of its flights.

New ODM runs give each photo the factor of its flight, see
:mod:`ingestion.odm.direct.reflectance_step`. This module serves the maps that we published
before that step. The factors of a map of one flight scale each band of its published COG, as
a per-photo factor of one flight scales the whole map. A map of several flights scales the
same way when each flight takes the same factors, as on a day without a panel shot. Else it
needs a rerun, so the module refuses it. The factors come from
:mod:`ingestion.odm.direct.reflectance_table`: the survey flight of the map, else the panel
shots of its day, else the survey medians.

In production ``map_reflectance_scale_job`` runs these steps from Dagster, as
:mod:`ingestion.odm.direct.reflectance_scale_batch` explains. Its scale Jobs run the ``scale``
command. The commands stay as a recovery path, in the map Dagster image, where S3 and the
catalog are available::

    python -m ingestion.odm.direct.reflectance_scale plan DATASET_ID [DATASET_ID ...]
    python -m ingestion.odm.direct.reflectance_scale scale DATASET_ID --workdir DIR
    python -m ingestion.odm.direct.reflectance_scale register DATASET_ID

``plan`` reads only. It loads the catalog record and the ``images.json`` of the map's ODM
output, refuses a map of flights that take different factors, a map that is not a
multispectral orthomosaic, a map whose ODM run gave the factors, and a map that has the factors
of the survey already. It prints the factors and the new keys. ``scale`` writes the new COG
``odm_orthophoto.reflectance.cog.tif`` and its receipt beside the old COG. When two catalog
records share a folder, the map that scales second takes
``odm_orthophoto.reflectance-2.cog.tif`` and its receipt, as :func:`find_slot` explains. It
refuses a key that exists, so it never overwrites an object, and it never deletes one.
``register`` points the catalog record and its STAC item at the new COG and records the factors
under ``processing_metadata.reflectance_calibration``, with the old COG as
``unscaled_storage_uri``.

When the survey gives a scaled map other factors, as a new panel shot or new survey medians
do, the map scales again. The new scale reads the old COG of the map, not its scaled COG, and
writes to the next free name slot. The scaled COG of the earlier scale stays, and the record
names it under ``replaced``.

A map whose ODM run applied the factors holds the factor file of that run. Its plan keeps each
band that a panel shot gave, and gives each band that took the survey median the factor of its
day, else the median of now.
The scale multiplies the published COG by the new factor over the factor of the run, the
``scale`` of the plan. ODM multiplies each photo by one factor in a band and blends the photos,
so this gives the map that a rerun would give. A map whose flights took different factors in a
band needs a rerun.

The scale reads and writes 512-pixel windows, so 2 CPU and 2 GiB serve any map. Its disk first
holds the old COG and an intermediate GTiff. ``scale`` then removes its local copy of the old
COG, before GDAL writes the overviews of the new COG to a temporary file and the new COG. That
local copy is not an S3 object.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import json
import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import ColorInterp  # type: ignore[import-untyped]
from rasterio.shutil import copy as copy_raster  # type: ignore[import-untyped]

from common.s3.uri import parse_s3_uri
from ingestion.odm.direct import reflectance_table
from ingestion.odm.image import panel_factors
from ingestion.storage.media_storage_paths import odm_output_key

SCALED_NAME = "odm_orthophoto.reflectance.cog.tif"
RECEIPT_NAME = "odm_orthophoto.reflectance.json"
# A folder holds the scaled COGs of at most this many old COGs, one in each name slot.
MAX_SLOTS = 9
METADATA_KEY = "reflectance_calibration"
METHOD = "post_odm_band_scale"
MODALITY = "multispectral_orthomosaic"
BAND_ALIASES = {
    "red": "R",
    "r": "R",
    "green": "G",
    "g": "G",
    "nir": "NIR",
    "rededge": "RE",
    "re": "RE",
}
_BLOCK = 512
_SAMPLE_SIDE = 1024


class ScaleRefusal(ValueError):
    """Why a published map cannot take the post-ODM scale.

    Attributes:
        code: ``not_multispectral``, ``calibrated``, ``current``, ``no_photo_list``,
            ``several_flights``, or ``no_free_name``. ``current`` is a map that has the factors
            of the survey already.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def scaled_names(slot: int) -> tuple[str, str]:
    """Return the names of the scaled COG and of its receipt in one name slot of a folder.

    Slot 1 holds the names of a folder of one map. When two catalog records share a folder, the
    map that scales second takes slot 2, and so on.

    Args:
        slot: Name slot, from 1 to :data:`MAX_SLOTS`.

    Returns:
        The file name of the scaled COG and the file name of its receipt.
    """

    if slot == 1:
        return SCALED_NAME, RECEIPT_NAME
    return (
        f"odm_orthophoto.reflectance-{slot}.cog.tif",
        f"odm_orthophoto.reflectance-{slot}.json",
    )


def find_slot(
    read_json: Callable[[str, str], Any], storage_uri: str, factors: Mapping[str, float]
) -> tuple[int, Mapping[str, Any] | None]:
    """Return the name slot of a map's scaled COG with some factors, and its receipt there.

    A slot is the map's own when its receipt names the map's old COG and these factors, and
    free when it has no receipt. A slot whose receipt names another old COG of the folder
    belongs to that COG. A slot whose receipt names the map's old COG with other factors holds
    an earlier scale of the map, which stays.

    Args:
        read_json: Reads a JSON object of S3 by bucket and key, or gives None.
        storage_uri: Old COG of the map, before any scale.
        factors: Factor of each band of the scale.

    Returns:
        The first own or free slot, and the receipt of the map there, or None.

    Raises:
        ScaleRefusal: ``no_free_name`` if other old COGs hold each slot.
    """

    bucket, key = parse_s3_uri(storage_uri)
    folder = key.rsplit("/", 1)[0]
    for slot in range(1, MAX_SLOTS + 1):
        receipt = read_json(bucket, f"{folder}/{scaled_names(slot)[1]}")
        if receipt is None:
            return slot, None
        if receipt.get("unscaled_storage_uri") == storage_uri and receipt.get(
            "factors"
        ) == dict(factors):
            return slot, receipt
    raise ScaleRefusal(
        "no_free_name", f"{folder} has no free name for the scaled COG of {storage_uri}"
    )


def taken_scale(read_json: Callable[[str, str], Any], record: Mapping[str, Any]) -> str | None:
    """Return the old COG of another map whose scale holds the scaled COG of a record, or None.

    On December 27, the Jobs of two maps of one folder took one free name slot, and the later
    upload went over the scaled COG and the receipt of the other map. The record of that map
    then points at the pixels of the other map. A record whose scaled COG has no receipt, or a
    receipt of its own old COG, gives None.

    Args:
        read_json: Reads a JSON object of S3 by bucket and key, or gives None.
        record: Catalog record of the map.
    """

    earlier = (record.get("processing_metadata") or {}).get(METADATA_KEY) or {}
    if earlier.get("method") != METHOD:
        return None
    bucket, key = parse_s3_uri(str(record["storage_uri"]))
    folder, name = key.rsplit("/", 1)
    slot = next((n for n in range(1, MAX_SLOTS + 1) if scaled_names(n)[0] == name), None)
    if slot is None:
        return None
    receipt = read_json(bucket, f"{folder}/{scaled_names(slot)[1]}")
    if receipt is None or receipt.get("unscaled_storage_uri") == earlier.get(
        "unscaled_storage_uri"
    ):
        return None
    return str(receipt.get("unscaled_storage_uri"))


def band_map(descriptions: Sequence[str | None], colorinterp: Sequence[Any]) -> dict[int, str]:
    """Return the band of each data band of a COG, by its 1-based index.

    Args:
        descriptions: Band descriptions of the COG, which ODM sets to the band names.
        colorinterp: Colour interpretation of each band. The alpha band has no factor.

    Returns:
        The band name of each data band.

    Raises:
        ValueError: If a data band has no known name, or a band of the four is not there once.
    """

    bands: dict[int, str] = {}
    for index, (description, color) in enumerate(zip(descriptions, colorinterp), start=1):
        if color == ColorInterp.alpha:
            continue
        name = BAND_ALIASES.get(str(description or "").strip().lower().replace(" ", ""))
        if name is None:
            raise ValueError(f"band {index} has no known band name: {description!r}")
        bands[index] = name
    if sorted(bands.values()) != sorted(panel_factors.BANDS):
        raise ValueError(f"the COG bands are {sorted(bands.values())}, not G, R, RE, and NIR")
    return bands


def scale_cog(
    source: Path,
    output: Path,
    factors: Mapping[str, float],
    *,
    source_uri: str | None = None,
    remove_source: bool = False,
) -> dict[str, Any]:
    """Write a new COG whose bands are the source bands times their factors, clipped to 1.

    The new COG keeps the grid, the alpha band, the band descriptions, and the nodata value of
    the source. A pixel scales where the alpha band is above 0 and the value is not nodata, as
    ODM clips a scaled photo to 1.

    The scale writes an intermediate GTiff first. GDAL then writes the overviews of the new COG
    to a temporary file, and the new COG. With ``remove_source``, the source leaves the disk
    before those two files, so the disk never holds the source, the intermediate, the
    overviews, and the new COG at once.

    Args:
        source: Published COG on local disk.
        output: New COG path. An existing path is refused.
        factors: Factor of each band.
        source_uri: Location of the source to record in the tags of the new COG.
        remove_source: Remove the local source once the intermediate holds its pixels.

    Returns:
        The bands, the factors as ``scale``, the count of valid and clipped pixels of each
        band, and the median of each band before and after on a sample of the valid pixels. A
        receipt takes this result over its plan, and keeps the target ``factors`` of the plan.

    Raises:
        FileExistsError: If the output exists.
        ValueError: If the source is not a float COG with the four bands.
    """

    if output.exists():
        raise FileExistsError(output)
    with TemporaryDirectory(prefix="reflectance-scale-", dir=output.parent) as temp:
        intermediate = Path(temp) / "scaled.tif"
        candidate = Path(temp) / "scaled.cog.tif"
        with rasterio.open(source) as src:
            if not all(np.issubdtype(np.dtype(kind), np.floating) for kind in src.dtypes):
                raise ValueError(f"{source.name} is not a float reflectance COG: {src.dtypes}")
            bands = band_map(src.descriptions, src.colorinterp)
            before = band_medians(source)
            alpha = next(
                (i for i, c in enumerate(src.colorinterp, start=1) if c == ColorInterp.alpha),
                None,
            )
            nodata = src.nodata
            reference = _grid(src)
            profile = src.profile.copy()
            profile.update(
                driver="GTiff",
                tiled=True,
                blockxsize=_BLOCK,
                blockysize=_BLOCK,
                compress="deflate",
                predictor=3,
                BIGTIFF="YES",
            )
            valid = {name: 0 for name in bands.values()}
            clipped = {name: 0 for name in bands.values()}
            with rasterio.open(intermediate, "w", **profile) as target:
                target.colorinterp = src.colorinterp
                target.descriptions = src.descriptions
                target.update_tags(**src.tags())
                for _, window in target.block_windows(1):
                    pixels = src.read(window=window)
                    mask = _valid_mask(pixels, alpha, nodata)
                    for index, name in bands.items():
                        band = pixels[index - 1]
                        scaled = band[mask].astype("float64") * float(factors[name])
                        valid[name] += int(mask.sum())
                        clipped[name] += int((scaled > 1.0).sum())
                        band[mask] = np.minimum(scaled, 1.0).astype(band.dtype)
                    target.write(pixels, window=window)
                target.update_tags(
                    IHV_REFLECTANCE_FACTORS=json.dumps(dict(factors), sort_keys=True),
                    IHV_REFLECTANCE_SOURCE=source_uri or source.name,
                )
        if remove_source:
            source.unlink()
        copy_raster(
            intermediate,
            candidate,
            driver="COG",
            BLOCKSIZE=_BLOCK,
            COMPRESS="DEFLATE",
            PREDICTOR="YES",
            RESAMPLING="AVERAGE",
            BIGTIFF="YES",
        )
        _check_copy(reference, candidate)
        os.link(candidate, output)
    after = band_medians(output)
    return {
        "bands": {str(index): name for index, name in bands.items()},
        "scale": dict(factors),
        "valid_pixels": valid,
        "clipped_pixels": clipped,
        "medians_before": before,
        "medians_after": after,
        "median_ratios": {
            name: (round(after[name] / before[name], 4) if before[name] else None)
            for name in before
        },
    }


def _valid_mask(pixels: np.ndarray, alpha: int | None, nodata: float | None) -> np.ndarray:
    """Return the pixels of a window that hold data."""

    mask = np.ones(pixels.shape[1:], dtype=bool)
    if alpha is not None:
        mask &= pixels[alpha - 1] > 0
    for index in range(pixels.shape[0]):
        if index + 1 == alpha:
            continue
        mask &= np.isfinite(pixels[index])
        if nodata is not None and not math.isnan(nodata):
            mask &= pixels[index] != nodata
    return mask


def _alpha_bands(colorinterp: Sequence[Any]) -> list[int]:
    """Return the 1-based indexes of the alpha bands.

    GeoTIFF keeps a grey or a colour interpretation of a data band only for some band layouts,
    so a copy compares the alpha bands alone.
    """

    return [
        index for index, color in enumerate(colorinterp, start=1) if color == ColorInterp.alpha
    ]


def _grid(dataset: Any) -> tuple[Any, ...]:
    """Return the grid and the band semantics of an open raster, which a copy must keep."""

    return (
        dataset.width,
        dataset.height,
        dataset.count,
        dataset.crs,
        dataset.transform,
        _alpha_bands(dataset.colorinterp),
        dataset.descriptions,
        dataset.nodata,
    )


def _check_copy(reference: tuple[Any, ...], candidate: Path) -> None:
    """Refuse a new COG that lost the grid or the band semantics of the source.

    Args:
        reference: :func:`_grid` of the source, read while the source was open.
        candidate: New COG on local disk.
    """

    with rasterio.open(candidate) as result:
        if (
            _grid(result) != reference
            or result.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG"
        ):
            raise ValueError(
                "the scaled COG lost the grid or the band semantics of the source"
            )


def band_medians(path: Path) -> dict[str, float]:
    """Return the median of each band over the valid pixels of a decimated read."""

    with rasterio.open(path) as src:
        bands = band_map(src.descriptions, src.colorinterp)
        alpha = next(
            (i for i, c in enumerate(src.colorinterp, start=1) if c == ColorInterp.alpha), None
        )
        scale = max(1.0, max(src.width, src.height) / _SAMPLE_SIDE)
        shape = (
            src.count,
            max(1, round(src.height / scale)),
            max(1, round(src.width / scale)),
        )
        pixels = src.read(out_shape=shape, resampling=rasterio.enums.Resampling.nearest)
        mask = _valid_mask(pixels, alpha, src.nodata)
        return {
            name: (float(np.median(pixels[index - 1][mask])) if mask.any() else 0.0)
            for index, name in bands.items()
        }


def plan_map(
    record: Mapping[str, Any],
    photos: Sequence[Mapping[str, Any]] | None,
    *,
    odm_factors: Mapping[str, Any] | None,
    survey: Mapping[str, Any] | None = None,
    slot: int = 1,
    taken_by: str | None = None,
) -> dict[str, Any]:
    """Return the scale plan of one published map, or raise why it cannot scale.

    A map that this module scaled before plans from its old COG again, when the survey gives
    it other factors now, or when the scale of another map took its scaled COG. The plan then
    names the scale that it replaces.

    Args:
        record: Catalog record of the map.
        photos: ``images.json`` of the map's ODM output, or None when it is missing.
        odm_factors: Reflectance factor file of the map's ODM output, or None when ODM applied
            no factors.
        survey: Panel survey, by default the tracked one.
        slot: Name slot of the scaled COG in the folder, from :func:`find_slot`.
        taken_by: Old COG of the other map whose scale took the scaled COG of the record,
            from :func:`taken_scale`, or None.

    Returns:
        The dataset, the old and new keys and URLs, the factors, the ``scale`` that multiplies
        the old COG, the factors that ODM applied or None, the flight match, and the earlier
        scale that the plan replaces, or None.

    Raises:
        ScaleRefusal: If the map is not a multispectral orthomosaic, has the factors of the
            survey already, has flights of different ODM factors in a band, has no photo
            list, or holds flights that take different factors.
    """

    dataset_id = str(record["dataset_id"])
    if record.get("modality") != MODALITY:
        raise ScaleRefusal("not_multispectral", f"{dataset_id} is not a {MODALITY}")
    processing = record.get("processing_metadata") or {}
    earlier = processing.get(METADATA_KEY)
    if earlier is not None and earlier.get("method") != METHOD:
        raise ScaleRefusal("calibrated", f"{dataset_id} has reflectance factors already")
    if odm_factors is None:
        base = None
        chosen, match = _survey_flight(dataset_id, photos, survey)
    else:
        base, chosen = odm_flight(dataset_id, odm_factors, survey)
        match = "odm"
        if earlier is None and chosen["factors"] == base:
            raise ScaleRefusal(
                "calibrated", f"{dataset_id} has reflectance factors already, from ODM"
            )
    if (
        earlier is not None
        and taken_by is None
        and earlier.get("factors") == chosen["factors"]
    ):
        raise ScaleRefusal("current", f"{dataset_id} has the factors of the survey already")
    if earlier is None:
        storage = str(record["storage_uri"])
        public = str(record.get("public_asset_uri") or "")
    else:
        storage = str(earlier["unscaled_storage_uri"])
        public = str(earlier.get("unscaled_public_asset_uri") or "")
    bucket, key = parse_s3_uri(storage)
    folder = key.rsplit("/", 1)[0]
    scaled_name, receipt_name = scaled_names(slot)
    return {
        "dataset_id": dataset_id,
        "bucket": bucket,
        "source_key": key,
        "scaled_key": f"{folder}/{scaled_name}",
        "receipt_key": f"{folder}/{receipt_name}",
        "unscaled_storage_uri": storage,
        "unscaled_public_asset_uri": public or None,
        "storage_uri": f"s3://{bucket}/{folder}/{scaled_name}",
        "public_asset_uri": (public.rsplit("/", 1)[0] + "/" + scaled_name) if public else None,
        "flight": chosen["flight"],
        "match": match,
        "method": chosen["method"],
        "factors": chosen["factors"],
        "scale": dict(chosen["factors"])
        if base is None
        else {band: chosen["factors"][band] / base[band] for band in panel_factors.BANDS},
        "odm_factors": base,
        "band_methods": chosen["band_methods"],
        "panel_shots": chosen["panel_shots"],
        "day_shots": chosen.get("day_shots") or {},
        "spread": chosen["spread"],
        "replaces": None if earlier is None else _earlier_scale(record, earlier),
    }


def _survey_flight(
    dataset_id: str,
    photos: Sequence[Mapping[str, Any]] | None,
    survey: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], str]:
    """Return the survey flight of a map and how it matched, or the medians."""

    if photos is None:
        raise ScaleRefusal(
            "no_photo_list", f"{dataset_id} has no images.json in its ODM output"
        )
    flights = reflectance_table.survey_flights(survey or reflectance_table.load_survey())
    try:
        flight, match = reflectance_table.match_flight(photos, flights)
    except ValueError as error:
        raise ScaleRefusal("several_flights", f"{dataset_id}: {error}") from error
    return flight or reflectance_table.median_flight(), match


def odm_flight(
    dataset_id: str, odm_factors: Mapping[str, Any], survey: Mapping[str, Any] | None = None
) -> tuple[dict[str, float], dict[str, Any]]:
    """Return the factors that ODM applied to a map, and the factors that it takes now.

    A band that a panel shot or the day gave in ODM keeps its factor. A band that took the
    survey median takes the factor of its day, as
    :func:`~ingestion.odm.image.panel_factors.day_factors` gives it at the middle of each
    flight, else the median of now.

    Args:
        dataset_id: Catalog dataset of the map, for the messages.
        odm_factors: Factor file of the map's ODM output.
        survey: Panel survey, by default the tracked one.

    Returns:
        The factor of each band that ODM applied, and a flight record with the new factors.

    Raises:
        ScaleRefusal: ``calibrated`` if the flights of the file took different factors in a
            band, or take different factors of their days now, as one scale of the map then
            cannot stand for a rerun.
    """

    flights = list(odm_factors.get("flights") or [])
    if not flights:
        raise ScaleRefusal("calibrated", f"{dataset_id} has a factor file without flights")
    pool = [
        shot
        for shot in reflectance_table.survey_shots(survey or reflectance_table.load_survey())
        if shot["panel"]
    ]
    days = []
    for flight in flights:
        at = panel_factors.flight_time(flight)
        days.append({} if at is None else panel_factors.day_factors(at, pool))
    base: dict[str, float] = {}
    factors: dict[str, float] = {}
    methods: dict[str, str] = {}
    day_shots: dict[str, list[str]] = {}
    for band in panel_factors.BANDS:
        values = {float(flight["factors"][band]) for flight in flights}
        if len(values) != 1:
            raise ScaleRefusal(
                "calibrated",
                f"{dataset_id}: its flights took different {band} factors in ODM, so it "
                "needs a rerun",
            )
        base[band] = values.pop()
        kinds = {str(flight["band_methods"][band]) for flight in flights}
        if kinds != {"median"}:
            methods[band] = kinds.pop() if len(kinds) == 1 else "panel"
            factors[band] = base[band]
            continue
        filled = {day[band]["factor"] if band in day else None for day in days}
        if len(filled) != 1:
            raise ScaleRefusal(
                "calibrated",
                f"{dataset_id}: its flights take different {band} factors of their day, so "
                "it needs a rerun",
            )
        value = filled.pop()
        if value is None:
            methods[band], factors[band] = "median", panel_factors.MEDIAN_FACTORS[band]
        else:
            methods[band], factors[band] = "day", value
            day_shots[band] = sorted({stem for day in days for stem in day[band]["shots"]})
    flight_methods = {str(flight["method"]) for flight in flights}
    method = flight_methods.pop() if len(flight_methods) == 1 else "mixed"
    return base, {
        "flight": ",".join(str(flight["flight"]) for flight in flights),
        "method": "day" if method == "median" and day_shots else method,
        "factors": factors,
        "band_methods": methods,
        "panel_shots": [
            shot for flight in flights for shot in flight.get("panel_shots") or []
        ],
        "day_shots": day_shots,
        "spread": {},
    }


def _earlier_scale(record: Mapping[str, Any], earlier: Mapping[str, Any]) -> dict[str, Any]:
    """Return the scaled COG and the factors of the scale that a record holds now."""

    return {
        "storage_uri": record["storage_uri"],
        "public_asset_uri": record.get("public_asset_uri"),
        "factors": earlier.get("factors"),
        "flight_method": earlier.get("flight_method"),
        "receipt_uri": earlier.get("receipt_uri"),
        "scaled_at": earlier.get("scaled_at"),
    }


def calibrated_record(
    record: Mapping[str, Any], receipt: Mapping[str, Any], *, taken_by: str | None = None
) -> dict[str, Any]:
    """Return the catalog record that points at the scaled COG and records its factors.

    A record that this module scaled before keeps that scale first in ``replaced``. When the
    scale of another map took the scaled COG of the record, as :func:`taken_scale` finds,
    the receipt can give the record's factors again, and ``replaced`` names that other map.

    Raises:
        ValueError: If the receipt scales another old COG, or gives the record's factors.
    """

    updated = copy.deepcopy(dict(record))
    processing = dict(updated.get("processing_metadata") or {})
    earlier = processing.get(METADATA_KEY)
    unscaled = (
        updated["storage_uri"] if earlier is None else earlier.get("unscaled_storage_uri")
    )
    if unscaled != receipt["unscaled_storage_uri"]:
        raise ValueError("the receipt belongs to another COG of the record")
    replaced: list[dict[str, Any]] = []
    if earlier is not None:
        if taken_by is None and earlier.get("factors") == receipt["factors"]:
            raise ValueError(f"{updated['dataset_id']} has these reflectance factors already")
        lost = {"taken_by": taken_by} if taken_by else {}
        replaced = [{**_earlier_scale(updated, earlier), **lost}, *earlier.get("replaced", [])]
    processing[METADATA_KEY] = {
        "values": "reflectance",
        "method": METHOD,
        "flight_method": receipt["method"],
        "flight": receipt["flight"],
        "match": receipt["match"],
        "factors": receipt["factors"],
        "scale": receipt.get("scale", receipt["factors"]),
        **({"odm_factors": receipt["odm_factors"]} if receipt.get("odm_factors") else {}),
        "band_methods": receipt["band_methods"],
        "panel_shots": receipt["panel_shots"],
        "panel": panel_factors.PANEL["name"],
        "panel_reflectance": dict(panel_factors.REFLECTANCE),
        "receipt_uri": f"s3://{receipt['bucket']}/{receipt['receipt_key']}",
        "unscaled_storage_uri": receipt["unscaled_storage_uri"],
        "unscaled_public_asset_uri": receipt["unscaled_public_asset_uri"],
        "scaled_at": receipt["scaled_at"],
        **({"replaced": replaced} if replaced else {}),
    }
    updated["processing_metadata"] = processing
    updated["storage_uri"] = receipt["storage_uri"]
    if receipt["public_asset_uri"]:
        updated["public_asset_uri"] = receipt["public_asset_uri"]
    updated["updated_at"] = receipt["scaled_at"]
    return updated


def _now() -> str:
    """Return the current UTC time in the catalog format."""

    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256(path: Path) -> str:
    """Return the SHA-256 of a file."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class LiveRuntime:
    """The S3 client and the catalog store of the Dagster image."""

    def __init__(self) -> None:
        from ingestion.catalog.live.catalog import LiveCatalogStore
        from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client

        self.s3 = s3_client(DEFAULT_PROFILE)
        self.store = LiveCatalogStore.from_env()

    def record(self, dataset_id: str) -> dict[str, Any]:
        """Return the saved catalog record of a dataset."""

        return dict(self.store.dataset_queries.load(dataset_id).to_dict())

    def exists(self, bucket: str, key: str) -> bool:
        """Return whether an object exists, and raise on any error but not found."""

        from botocore.exceptions import ClientError

        try:
            self.s3.head_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise
        return True

    def size(self, bucket: str, key: str) -> int:
        """Return the byte count of an object."""

        return int(self.s3.head_object(Bucket=bucket, Key=key)["ContentLength"])

    def read_json(self, bucket: str, key: str) -> Any:
        """Return a JSON object of S3, or None when it does not exist."""

        if not self.exists(bucket, key):
            return None
        return json.loads(self.s3.get_object(Bucket=bucket, Key=key)["Body"].read())

    def plan(self, dataset_id: str) -> dict[str, Any]:
        """Return the scale plan of one catalog dataset."""

        record = self.record(dataset_id)
        prefix = str(record.get("ihv_storage_prefix") or "")
        bucket, _ = parse_s3_uri(str(record["storage_uri"]))
        photos = self.read_json(bucket, odm_output_key(prefix, "images.json"))
        odm_factors = self.read_json(
            bucket, odm_output_key(prefix, panel_factors.FACTORS_NAME)
        )
        taken_by = taken_scale(self.read_json, record)
        plan = plan_map(record, photos, odm_factors=odm_factors, taken_by=taken_by)
        slot, _ = find_slot(self.read_json, plan["unscaled_storage_uri"], plan["factors"])
        if slot == 1:
            return plan
        return plan_map(record, photos, odm_factors=odm_factors, slot=slot, taken_by=taken_by)

    def register(self, dataset_id: str) -> dict[str, Any]:
        """Point the catalog record of a scaled map at its new COG."""

        return run_register(self, dataset_id)

    def close(self) -> None:
        """Close the catalog connection."""

        self.store.close()


def _refuse_existing(runtime: Any, plan: Mapping[str, Any]) -> None:
    """Raise FileExistsError if the scaled COG or the receipt of a plan exists."""

    for key in (plan["scaled_key"], plan["receipt_key"]):
        if runtime.exists(plan["bucket"], key):
            raise FileExistsError(
                f"s3://{plan['bucket']}/{key} exists, and we never overwrite an object"
            )


def run_scale(runtime: Any, dataset_id: str, workdir: Path) -> dict[str, Any]:
    """Write the scaled COG and its receipt of one map beside its COG, never over an object."""

    plan = runtime.plan(dataset_id)
    bucket = plan["bucket"]
    _refuse_existing(runtime, plan)
    workdir.mkdir(parents=True, exist_ok=True)
    source = workdir / "source.cog.tif"
    output = workdir / SCALED_NAME
    runtime.s3.download_file(bucket, plan["source_key"], str(source))
    source_sha256 = _sha256(source)
    result = scale_cog(
        source,
        output,
        plan["scale"],
        source_uri=plan["unscaled_storage_uri"],
        remove_source=True,
    )
    digest = _sha256(output)
    # Another Job can take the name slot while this one scales.
    _refuse_existing(runtime, plan)
    runtime.s3.upload_file(
        str(output),
        bucket,
        plan["scaled_key"],
        ExtraArgs={"ContentType": "image/tiff", "Metadata": {"sha256": digest}},
    )
    head = runtime.s3.head_object(Bucket=bucket, Key=plan["scaled_key"])
    if int(head["ContentLength"]) != output.stat().st_size:
        raise ValueError("the uploaded COG has another size than the local one")
    receipt = {
        **plan,
        **result,
        "source_sha256": source_sha256,
        "scaled_sha256": digest,
        "scaled_bytes": output.stat().st_size,
        "scaled_at": _now(),
    }
    runtime.s3.put_object(
        Bucket=bucket,
        Key=plan["receipt_key"],
        Body=(json.dumps(receipt, indent=1, sort_keys=True) + "\n").encode(),
        ContentType="application/json",
    )
    return receipt


def run_register(runtime: Any, dataset_id: str) -> dict[str, Any]:
    """Point the catalog record of a map at the scaled COG of its plan and record the factors.

    Raises:
        ScaleRefusal: ``current`` if the record has the factors of the plan already.
        ValueError: If the name slot of the plan has no receipt.
    """

    from ingestion.workflows.pipeline import register_dataset

    plan = runtime.plan(dataset_id)
    receipt = runtime.read_json(plan["bucket"], plan["receipt_key"])
    if receipt is None:
        raise ValueError(f"{dataset_id} has no scale receipt. Run scale first")
    record = runtime.record(dataset_id)
    taken_by = taken_scale(runtime.read_json, record)
    saved = register_dataset(
        calibrated_record(record, receipt, taken_by=taken_by), runtime.store
    )
    return {
        "dataset_id": dataset_id,
        "storage_uri": saved.to_dict()["storage_uri"],
        METADATA_KEY: saved.to_dict()["processing_metadata"][METADATA_KEY],
    }


def main(
    argv: Sequence[str] | None = None, runtime_factory: Callable[[], Any] = LiveRuntime
) -> int:
    """Run ``plan``, ``scale``, or ``register`` and print one JSON line per dataset."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("mode", choices=("plan", "scale", "register"))
    parser.add_argument("dataset_ids", nargs="+")
    parser.add_argument("--workdir", type=Path, default=Path("/tmp/reflectance-scale"))
    args = parser.parse_args(argv)
    if args.mode != "plan" and len(args.dataset_ids) != 1:
        parser.error(f"{args.mode} takes one dataset")
    runtime = runtime_factory()
    status = 0
    for dataset_id in args.dataset_ids:
        try:
            if args.mode == "plan":
                line = runtime.plan(dataset_id)
            elif args.mode == "scale":
                line = run_scale(runtime, dataset_id, args.workdir)
            else:
                line = run_register(runtime, dataset_id)
        except (ValueError, FileExistsError) as error:
            line, status = {"dataset_id": dataset_id, "refused": str(error)}, 1
        print(json.dumps(line, sort_keys=True), flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
