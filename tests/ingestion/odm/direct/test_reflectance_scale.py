"""Post-ODM scaling of a published single-flight multispectral COG and its catalog record."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import ColorInterp

from common.io.file_hashes import sha256_file
from ingestion.odm.direct import reflectance_scale as scale
from ingestion.odm.image import panel_factors

FACTORS = {"G": 5.0, "R": 5.5, "RE": 4.5, "NIR": 4.0}
DESCRIPTIONS = ("Red", "Green", "NIR", "RedEdge", None)
COLORS = (ColorInterp.gray,) * 4 + (ColorInterp.alpha,)


def _cog(path: Path, *, size: int = 600) -> np.ndarray:
    """Write an ODM-like float COG with an alpha gap and one bright pixel; return its bands."""
    rng = np.random.default_rng(5)
    pixels = rng.uniform(0.01, 0.08, (5, size, size)).astype("float32")
    pixels[4] = 255.0
    pixels[:, :10, :10] = 0.0
    pixels[2, size // 2, size // 2] = 0.3
    with rasterio.open(
        path,
        "w",
        driver="COG",
        width=size,
        height=size,
        count=5,
        dtype="float32",
        crs="EPSG:32610",
        transform=Affine(0.05, 0, 500000, 0, -0.05, 4250000),
        BLOCKSIZE=512,
    ) as raster:
        raster.write(pixels)
        raster.descriptions = DESCRIPTIONS
        raster.colorinterp = COLORS
    return pixels


def test_each_band_scales_by_its_factor_and_clips_at_1(tmp_path: Path) -> None:
    """Data bands scale where the alpha band holds data; alpha and gaps stay as they were."""
    source = tmp_path / "odm_orthophoto.cog.tif"
    pixels = _cog(source)
    output = tmp_path / scale.SCALED_NAME
    result = scale.scale_cog(source, output, FACTORS)
    with rasterio.open(output) as raster:
        scaled = raster.read()
        assert raster.descriptions == DESCRIPTIONS
        assert raster.colorinterp[4] == ColorInterp.alpha
        assert raster.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        assert json.loads(raster.tags()["IHV_REFLECTANCE_FACTORS"]) == FACTORS
    for index, band in enumerate(("R", "G", "NIR", "RE")):
        expected = np.minimum(pixels[index] * FACTORS[band], 1.0)
        expected[:10, :10] = 0.0
        assert np.allclose(scaled[index], expected, rtol=1e-6)
    assert np.array_equal(scaled[4], pixels[4])
    assert result["clipped_pixels"]["NIR"] == 1
    assert result["valid_pixels"]["G"] == 600 * 600 - 100
    assert result["median_ratios"]["R"] == pytest.approx(5.5, rel=1e-3)


def test_the_source_can_leave_the_disk_before_the_cog_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The work folder never holds the source beside the overviews and the new COG."""
    source = tmp_path / "odm_orthophoto.cog.tif"
    _cog(source, size=64)
    seen: list[bool] = []
    real_copy = scale.copy_raster

    def copy(*args: Any, **kwargs: Any) -> Any:
        seen.append(source.exists())
        return real_copy(*args, **kwargs)

    monkeypatch.setattr(scale, "copy_raster", copy)
    result = scale.scale_cog(source, tmp_path / scale.SCALED_NAME, FACTORS, remove_source=True)
    assert seen == [False]
    assert result["median_ratios"]["R"] == pytest.approx(5.5, rel=1e-3)
    kept = tmp_path / "kept.cog.tif"
    _cog(kept, size=64)
    scale.scale_cog(kept, tmp_path / "kept.reflectance.cog.tif", FACTORS)
    assert kept.exists()


class _ScaleS3:
    """A fake S3 that serves one COG and keeps what the scale uploads."""

    def __init__(self, cog: Path) -> None:
        self.cog = cog
        self.uploads: dict[str, int] = {}
        self.puts: dict[str, bytes] = {}

    def download_file(self, bucket: str, key: str, path: str) -> None:
        Path(path).write_bytes(self.cog.read_bytes())

    def upload_file(self, path: str, bucket: str, key: str, ExtraArgs: dict) -> None:
        self.uploads[key] = Path(path).stat().st_size

    def head_object(self, Bucket: str, Key: str) -> dict[str, int]:
        return {"ContentLength": self.uploads[Key]}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        self.puts[Key] = Body


class _ScaleRuntime:
    """A fake runtime with one plan and the fake S3."""

    def __init__(self, cog: Path, *, ratio: dict[str, float] | None = None) -> None:
        self.s3 = _ScaleS3(cog)
        self.ratio = ratio or FACTORS

    def plan(self, dataset_id: str) -> dict[str, Any]:
        return {
            "bucket": "ihv-cenic",
            "source_key": "maps/a/odm_orthophoto.cog.tif",
            "scaled_key": f"maps/a/{scale.SCALED_NAME}",
            "receipt_key": f"maps/a/{scale.RECEIPT_NAME}",
            "unscaled_storage_uri": "s3://ihv-cenic/maps/a/odm_orthophoto.cog.tif",
            "factors": FACTORS,
            "scale": self.ratio,
        }

    def exists(self, bucket: str, key: str) -> bool:
        return False


def test_a_scale_receipt_names_the_downloaded_source_after_its_removal(tmp_path: Path) -> None:
    """The receipt keeps the digest of the source that the work folder no longer holds."""
    cog = tmp_path / "published.cog.tif"
    _cog(cog, size=64)
    runtime = _ScaleRuntime(cog)
    workdir = tmp_path / "work"
    receipt = scale.run_scale(runtime, "a", workdir)
    assert receipt["source_sha256"] == sha256_file(cog)
    assert sorted(path.name for path in workdir.iterdir()) == [scale.SCALED_NAME]
    assert (
        json.loads(runtime.s3.puts[f"maps/a/{scale.RECEIPT_NAME}"])["scaled_bytes"]
        == (runtime.s3.uploads[f"maps/a/{scale.SCALED_NAME}"])
    )


def test_a_receipt_keeps_the_factors_of_its_plan_beside_the_scale_of_its_cog(
    tmp_path: Path,
) -> None:
    """A map of ODM factors scales by a ratio, and its receipt still names the plan's factors.

    The slot search matches a receipt by these factors, so the register step finds it.
    """
    cog = tmp_path / "published.cog.tif"
    _cog(cog, size=64)
    ratio = {band: 1.02 for band in FACTORS}
    runtime = _ScaleRuntime(cog, ratio=ratio)
    receipt = scale.run_scale(runtime, "a", tmp_path / "work")
    stored = json.loads(runtime.s3.puts[f"maps/a/{scale.RECEIPT_NAME}"])
    assert receipt["factors"] == stored["factors"] == FACTORS
    assert receipt["scale"] == stored["scale"] == ratio
    assert receipt["median_ratios"]["R"] == pytest.approx(1.02, rel=1e-3)
    slot, found = scale.find_slot(
        lambda bucket, key: stored if key == f"maps/a/{scale.RECEIPT_NAME}" else None,
        "s3://ihv-cenic/maps/a/odm_orthophoto.cog.tif",
        FACTORS,
    )
    assert slot == 1 and found == stored


class _TakenRuntime(_ScaleRuntime):
    """A fake runtime whose slot is free when the Job starts and taken before it uploads."""

    def __init__(self, cog: Path) -> None:
        super().__init__(cog)
        self.checks = 0

    def exists(self, bucket: str, key: str) -> bool:
        self.checks += 1
        return self.checks > 2


def test_a_scale_refuses_a_name_slot_that_another_job_took_meanwhile(tmp_path: Path) -> None:
    """The Job checks its slot again before the upload, so it never goes over another COG."""
    cog = tmp_path / "published.cog.tif"
    _cog(cog, size=64)
    runtime = _TakenRuntime(cog)
    with pytest.raises(FileExistsError, match="never overwrite"):
        scale.run_scale(runtime, "a", tmp_path / "work")
    assert runtime.checks == 3
    assert runtime.s3.uploads == {} and runtime.s3.puts == {}


def test_an_existing_output_is_never_overwritten(tmp_path: Path) -> None:
    """The new COG goes beside the old one and refuses a path that exists."""
    source = tmp_path / "odm_orthophoto.cog.tif"
    _cog(source, size=64)
    output = tmp_path / scale.SCALED_NAME
    output.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        scale.scale_cog(source, output, FACTORS)
    assert output.read_bytes() == b"keep"


@pytest.mark.parametrize(
    ("descriptions", "message"),
    [
        (("Red", "Green", "NIR", None, None), "no known band name"),
        (("Red", "Green", "NIR", "NIR", None), "not G, R, RE, and NIR"),
    ],
)
def test_bands_need_their_names(descriptions: tuple, message: str) -> None:
    """A band without a known name, or a band twice, stops the scale."""
    with pytest.raises(ValueError, match=message):
        scale.band_map(descriptions, COLORS)


def _record(**extra: Any) -> dict[str, Any]:
    return {
        "dataset_id": "derived-odm-big-3",
        "modality": scale.MODALITY,
        "storage_uri": "s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-3/2026-05-27/m3m/X/odm_orthophoto.cog.tif",
        "public_asset_uri": "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/UGCS/Big-3/2026-05-27/m3m/X/odm_orthophoto.cog.tif",
        "ihv_storage_prefix": "IHV/PUBLISHED/UGCS/Big-3/2026-05-27/m3m/X/",
        "processing_metadata": {"tool": "opendronemap"},
        **extra,
    }


PHOTOS = [
    {"filename": "DJI_20260527144150_0001_MS_G.TIF"},
    {"filename": "DJI_20260527145000_0200_MS_G.TIF"},
]


def test_a_plan_gives_the_flight_factors_and_new_keys_beside_the_old() -> None:
    """The Big 3 map of May 27 takes its own panel factors."""
    plan = scale.plan_map(_record(), PHOTOS, odm_factors=None)
    assert plan["match"] == "stem" and plan["method"] == "panel"
    assert plan["factors"]["NIR"] == pytest.approx(4.297, abs=1e-3)
    assert plan["scaled_key"].endswith("/X/" + scale.SCALED_NAME)
    assert plan["public_asset_uri"].endswith("/X/" + scale.SCALED_NAME)
    assert plan["source_key"].endswith("/X/odm_orthophoto.cog.tif")


FOLDER = "IHV/PUBLISHED/UGCS/Big-3/2026-05-27/m3m/X"
LEGACY = f"s3://ihv-cenic/{FOLDER}/odm_orthophoto.legacy-h5.cog.tif"


def _receipts(objects: dict[str, Any]) -> Any:
    """Return a read_json of a fake bucket that holds these receipts by key."""

    def read_json(bucket: str, key: str) -> Any:
        assert bucket == "ihv-cenic"
        return objects.get(key)

    return read_json


SLOT_FACTORS = {"G": 5.4, "R": 5.2, "RE": 4.9, "NIR": 4.3}


def test_a_map_takes_the_next_name_when_the_first_holds_another_cog() -> None:
    """Two maps of one folder each get their own scaled COG and receipt."""
    storage = _record()["storage_uri"]
    other = {
        f"{FOLDER}/{scale.RECEIPT_NAME}": {
            "unscaled_storage_uri": LEGACY,
            "factors": SLOT_FACTORS,
        }
    }
    assert scale.find_slot(_receipts({}), storage, SLOT_FACTORS) == (1, None)
    assert scale.find_slot(_receipts(other), storage, SLOT_FACTORS) == (2, None)
    own = {
        **other,
        f"{FOLDER}/odm_orthophoto.reflectance-2.json": {
            "unscaled_storage_uri": storage,
            "factors": SLOT_FACTORS,
        },
    }
    assert scale.find_slot(_receipts(own), storage, SLOT_FACTORS)[0] == 2
    assert scale.find_slot(_receipts(own), LEGACY, SLOT_FACTORS)[0] == 1
    plan = scale.plan_map(_record(), PHOTOS, odm_factors=None, slot=2)
    assert plan["scaled_key"] == f"{FOLDER}/odm_orthophoto.reflectance-2.cog.tif"
    assert plan["receipt_key"] == f"{FOLDER}/odm_orthophoto.reflectance-2.json"
    assert plan["storage_uri"] == f"s3://ihv-cenic/{plan['scaled_key']}"
    assert plan["public_asset_uri"].endswith("/X/odm_orthophoto.reflectance-2.cog.tif")


def test_a_folder_without_a_free_name_refuses_the_map() -> None:
    """The slots end, so a folder of other scaled COGs stops the plan."""
    full = {
        f"{FOLDER}/{scale.scaled_names(slot)[1]}": {"unscaled_storage_uri": f"{LEGACY}-{slot}"}
        for slot in range(1, scale.MAX_SLOTS + 1)
    }
    with pytest.raises(scale.ScaleRefusal, match="no free name"):
        scale.find_slot(_receipts(full), _record()["storage_uri"], SLOT_FACTORS)


def test_a_new_scale_of_a_map_takes_the_next_free_name_and_keeps_the_earlier_one() -> None:
    """A receipt of the same old COG with other factors holds an earlier scale, which stays."""
    storage = _record()["storage_uri"]
    earlier = {
        f"{FOLDER}/{scale.RECEIPT_NAME}": {
            "unscaled_storage_uri": storage,
            "factors": {**SLOT_FACTORS, "NIR": 4.06},
        }
    }
    assert scale.find_slot(_receipts(earlier), storage, SLOT_FACTORS) == (2, None)
    again = {
        **earlier,
        f"{FOLDER}/odm_orthophoto.reflectance-2.json": {
            "unscaled_storage_uri": storage,
            "factors": SLOT_FACTORS,
        },
    }
    slot, receipt = scale.find_slot(_receipts(again), storage, SLOT_FACTORS)
    assert slot == 2 and receipt is not None and receipt["factors"] == SLOT_FACTORS


def test_a_map_of_two_flights_without_a_panel_day_takes_the_medians() -> None:
    """Each flight of a day without a panel shot takes the medians, so one scale serves all."""
    photos = [
        {"filename": "DJI_20260801120000_0001_MS_G.TIF"},
        {"filename": "DJI_20260801130000_0001_MS_G.TIF"},
    ]
    plan = scale.plan_map(_record(), photos, odm_factors=None)
    assert plan["match"] == "none" and plan["factors"] == panel_factors.MEDIAN_FACTORS


def test_a_map_without_a_survey_flight_takes_the_medians() -> None:
    """A map whose flight showed no panel gets the survey medians."""
    plan = scale.plan_map(
        _record(), [{"filename": "DJI_20260801120000_0001_MS_G.TIF"}], odm_factors=None
    )
    assert plan["method"] == "median" and plan["factors"] == panel_factors.MEDIAN_FACTORS


OLD_MEDIANS = {"G": 5.31, "R": 5.24, "RE": 4.74, "NIR": 4.06}


def _odm_flight(flight: int, factors: dict[str, float], methods: dict[str, str]) -> dict:
    """Return one flight of an ODM factor file."""
    kinds = set(methods.values())
    return {
        "flight": flight,
        "method": "median" if kinds == {"median"} else "panel",
        "factors": factors,
        "band_methods": methods,
        "panel_shots": [] if kinds == {"median"} else ["DJI_20251217115532_0001"],
    }


ALL_MEDIAN = dict.fromkeys(panel_factors.BANDS, "median")
MIXED_ODM = {
    "flights": [
        _odm_flight(0, OLD_MEDIANS, ALL_MEDIAN),
        _odm_flight(1, {**OLD_MEDIANS, "G": 5.6}, {**ALL_MEDIAN, "G": "panel"}),
    ]
}


@pytest.mark.parametrize(
    ("record", "photos", "exists", "code", "message"),
    [
        (
            _record(modality="rgb_orthomosaic"),
            PHOTOS,
            None,
            "not_multispectral",
            "not a multispectral",
        ),
        (_record(), PHOTOS, MIXED_ODM, "calibrated", "different G factors"),
        (
            _record(processing_metadata={scale.METADATA_KEY: {}}),
            PHOTOS,
            None,
            "calibrated",
            "factors already",
        ),
        (_record(), None, None, "no_photo_list", "no images.json"),
        (
            _record(),
            PHOTOS + [{"filename": "DJI_20260527150951_0001_MS_G.TIF"}],
            None,
            "several_flights",
            "2 flights",
        ),
    ],
)
def test_a_plan_refuses_what_it_cannot_scale(record, photos, exists, code, message) -> None:
    """Other maps, scaled maps, maps without a photo list, and multi-flight maps stop."""
    with pytest.raises(scale.ScaleRefusal, match=message) as refusal:
        scale.plan_map(record, photos, odm_factors=exists)
    assert refusal.value.code == code


def _scaled_record(factors: dict[str, float]) -> dict[str, Any]:
    """Return the record of the Big 3 map after a scale with these factors."""
    record = _record()
    return _record(
        storage_uri=f"s3://ihv-cenic/{FOLDER}/{scale.SCALED_NAME}",
        public_asset_uri=record["public_asset_uri"].replace(
            "odm_orthophoto.cog.tif", scale.SCALED_NAME
        ),
        processing_metadata={
            "tool": "opendronemap",
            scale.METADATA_KEY: {
                "method": scale.METHOD,
                "flight_method": "median",
                "factors": factors,
                "receipt_uri": f"s3://ihv-cenic/{FOLDER}/{scale.RECEIPT_NAME}",
                "unscaled_storage_uri": record["storage_uri"],
                "unscaled_public_asset_uri": record["public_asset_uri"],
                "scaled_at": "2026-12-25T08:00:00Z",
            },
        },
    )


def test_a_scaled_map_with_the_survey_factors_is_current() -> None:
    """A map whose recorded factors equal the survey's plans nothing."""
    factors = scale.plan_map(_record(), PHOTOS, odm_factors=None)["factors"]
    with pytest.raises(scale.ScaleRefusal, match="factors of the survey already") as refusal:
        scale.plan_map(_scaled_record(factors), PHOTOS, odm_factors=None)
    assert refusal.value.code == "current"


def test_a_scaled_map_with_other_factors_plans_again_from_its_old_cog() -> None:
    """The new plan reads the old COG, writes the next name, and names what it replaces."""
    old = {"G": 5.31, "R": 5.24, "RE": 4.74, "NIR": 4.06}
    plan = scale.plan_map(_scaled_record(old), PHOTOS, odm_factors=None, slot=2)
    assert plan["source_key"] == f"{FOLDER}/odm_orthophoto.cog.tif"
    assert plan["unscaled_storage_uri"] == _record()["storage_uri"]
    assert plan["unscaled_public_asset_uri"] == _record()["public_asset_uri"]
    assert plan["scaled_key"] == f"{FOLDER}/odm_orthophoto.reflectance-2.cog.tif"
    assert plan["replaces"]["factors"] == old
    assert plan["replaces"]["storage_uri"].endswith("/X/" + scale.SCALED_NAME)
    assert plan["factors"] != old


def test_a_new_scale_moves_the_record_and_keeps_the_earlier_scale() -> None:
    """Register points at the new COG and lists the earlier scale under replaced."""
    old = {"G": 5.31, "R": 5.24, "RE": 4.74, "NIR": 4.06}
    record = _scaled_record(old)
    plan = scale.plan_map(record, PHOTOS, odm_factors=None, slot=2)
    receipt = {**plan, "scaled_at": "2026-12-26T08:00:00Z"}
    updated = scale.calibrated_record(record, receipt)
    calibration = updated["processing_metadata"][scale.METADATA_KEY]
    assert updated["storage_uri"].endswith("/X/odm_orthophoto.reflectance-2.cog.tif")
    assert calibration["factors"] == plan["factors"]
    assert calibration["unscaled_storage_uri"] == _record()["storage_uri"]
    assert calibration["replaced"][0]["factors"] == old
    assert calibration["replaced"][0]["storage_uri"] == record["storage_uri"]
    with pytest.raises(ValueError, match="these reflectance factors already"):
        scale.calibrated_record(updated, receipt)


def test_a_record_whose_scaled_cog_another_map_took_scales_again() -> None:
    """The receipt beside the record's COG names another old COG, so the map is not current.

    On December 27 the Jobs of two maps of one folder took one name slot, and the later upload
    went over the COG of the other map.
    """
    factors = scale.plan_map(_record(), PHOTOS, odm_factors=None)["factors"]
    record = _scaled_record(factors)
    receipt_key = f"{FOLDER}/{scale.RECEIPT_NAME}"
    own = {receipt_key: {"unscaled_storage_uri": _record()["storage_uri"], "factors": factors}}
    taken = {receipt_key: {"unscaled_storage_uri": LEGACY, "factors": factors}}
    assert scale.taken_scale(_receipts(own), record) is None
    assert scale.taken_scale(_receipts({}), record) is None
    assert scale.taken_scale(_receipts(taken), _record()) is None
    assert scale.taken_scale(_receipts(taken), record) == LEGACY
    slot, _ = scale.find_slot(_receipts(taken), _record()["storage_uri"], factors)
    plan = scale.plan_map(record, PHOTOS, odm_factors=None, slot=slot, taken_by=LEGACY)
    assert plan["scaled_key"] == f"{FOLDER}/odm_orthophoto.reflectance-2.cog.tif"
    assert plan["factors"] == factors
    receipt = {**plan, "scaled_at": "2026-12-27T10:00:00Z"}
    with pytest.raises(ValueError, match="these reflectance factors already"):
        scale.calibrated_record(record, receipt)
    updated = scale.calibrated_record(record, receipt, taken_by=LEGACY)
    replaced = updated["processing_metadata"][scale.METADATA_KEY]["replaced"][0]
    assert updated["storage_uri"] == plan["storage_uri"]
    assert replaced["taken_by"] == LEGACY
    assert replaced["storage_uri"] == record["storage_uri"]


def test_the_record_points_at_the_new_cog_and_keeps_the_old_one() -> None:
    """Register moves the record to the scaled COG and records the factors and the old URI."""
    record = _record()
    plan = scale.plan_map(record, PHOTOS, odm_factors=None)
    receipt = {**plan, "scaled_at": "2026-12-24T08:00:00Z"}
    updated = scale.calibrated_record(record, receipt)
    calibration = updated["processing_metadata"][scale.METADATA_KEY]
    assert updated["storage_uri"].endswith(scale.SCALED_NAME)
    assert updated["public_asset_uri"].endswith(scale.SCALED_NAME)
    assert calibration["unscaled_storage_uri"] == record["storage_uri"]
    assert calibration["factors"] == plan["factors"]
    assert updated["processing_metadata"]["tool"] == "opendronemap"
    assert "replaced" not in calibration
    with pytest.raises(ValueError, match="another COG"):
        scale.calibrated_record(record, {**receipt, "unscaled_storage_uri": LEGACY})


class _Runtime:
    """A fake S3 and catalog for the command."""

    def __init__(self) -> None:
        self.objects: dict[str, Any] = {}

    def plan(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "two-flights":
            raise ValueError("the map holds 2 flights, but post-ODM scaling needs one")
        return scale.plan_map(_record(dataset_id=dataset_id), PHOTOS, odm_factors=None)


def test_the_plan_command_reports_refusals_and_exits_1(capsys) -> None:
    """Plan prints one line per map and exits 1 when any map is refused."""
    status = scale.main(["plan", "big-3", "two-flights"], runtime_factory=_Runtime)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert status == 1
    assert lines[0]["dataset_id"] == "big-3" and lines[0]["method"] == "panel"
    assert "2 flights" in lines[1]["refused"]


def test_scale_and_register_take_one_map() -> None:
    """A write mode acts on one map at a time."""
    with pytest.raises(SystemExit):
        scale.main(["scale", "a", "b"], runtime_factory=_Runtime)


def test_register_takes_the_receipt_of_the_plan_once(monkeypatch) -> None:
    """Register reads the receipt in the name slot of the plan; after it the map is current."""
    from types import SimpleNamespace

    import ingestion.workflows.pipeline as pipeline

    old = {"G": 5.31, "R": 5.24, "RE": 4.74, "NIR": 4.06}
    plan = scale.plan_map(_scaled_record(old), PHOTOS, odm_factors=None, slot=2)
    receipt = {**plan, "scaled_at": "2026-12-26T08:00:00Z"}

    class _Live:
        store = object()

        def __init__(self) -> None:
            self.saved = _scaled_record(old)

        def plan(self, dataset_id: str) -> dict[str, Any]:
            return scale.plan_map(self.saved, PHOTOS, odm_factors=None, slot=2)

        def read_json(self, bucket: str, key: str) -> Any:
            return receipt if key == plan["receipt_key"] else None

        def record(self, dataset_id: str) -> dict[str, Any]:
            return self.saved

    live = _Live()

    def register_dataset(record: dict[str, Any], store: Any) -> Any:
        live.saved = record
        return SimpleNamespace(to_dict=lambda: record)

    monkeypatch.setattr(pipeline, "register_dataset", register_dataset)
    result = scale.run_register(live, "derived-odm-big-3")
    assert result["storage_uri"].endswith("/X/odm_orthophoto.reflectance-2.cog.tif")
    with pytest.raises(scale.ScaleRefusal) as refusal:
        scale.run_register(live, "derived-odm-big-3")
    assert refusal.value.code == "current"


def test_a_map_of_odm_medians_scales_by_the_new_medians_over_the_old() -> None:
    """ODM applied the old medians, so the map scales by their ratio, without a photo list."""
    odm = {"flights": [_odm_flight(0, OLD_MEDIANS, ALL_MEDIAN)]}
    plan = scale.plan_map(_record(), None, odm_factors=odm)
    assert plan["match"] == "odm" and plan["method"] == "median"
    assert plan["factors"] == panel_factors.MEDIAN_FACTORS
    assert plan["odm_factors"] == OLD_MEDIANS
    for band in panel_factors.BANDS:
        expected = panel_factors.MEDIAN_FACTORS[band] / OLD_MEDIANS[band]
        assert plan["scale"][band] == pytest.approx(expected)
    assert plan["source_key"].endswith("/X/odm_orthophoto.cog.tif")
    receipt = {**plan, "scaled_at": "2026-12-26T08:00:00Z"}
    calibration = scale.calibrated_record(_record(), receipt)["processing_metadata"][
        scale.METADATA_KEY
    ]
    assert calibration["scale"] == plan["scale"]
    assert calibration["odm_factors"] == OLD_MEDIANS


def test_a_band_of_an_odm_panel_shot_keeps_its_factor() -> None:
    """A band from the panel stays; a flight with its panel in every band needs nothing."""
    panel = {**OLD_MEDIANS, "G": 5.6}
    odm = {"flights": [_odm_flight(0, panel, {**ALL_MEDIAN, "G": "panel"})]}
    plan = scale.plan_map(_record(), None, odm_factors=odm)
    assert plan["factors"]["G"] == 5.6 and plan["scale"]["G"] == 1.0
    assert plan["factors"]["NIR"] == panel_factors.MEDIAN_FACTORS["NIR"]
    own = {"flights": [_odm_flight(0, panel, dict.fromkeys(panel_factors.BANDS, "panel"))]}
    with pytest.raises(scale.ScaleRefusal, match="from ODM") as refusal:
        scale.plan_map(_record(), None, odm_factors=own)
    assert refusal.value.code == "calibrated"


def _timed(flight: dict, first: str, last: str) -> dict:
    """Return an ODM flight with the capture names of its first and last photo."""
    return {**flight, "first": first, "last": last}


def test_an_odm_map_of_medians_on_a_panel_day_takes_the_factors_of_its_day() -> None:
    """Cd 13:25 of December 17 lies after both panel shots, so each band takes the nearest."""
    odm = {
        "flights": [
            _timed(
                _odm_flight(0, OLD_MEDIANS, ALL_MEDIAN),
                "DJI_20251217132500_0001",
                "DJI_20251217134000_0400",
            )
        ]
    }
    plan = scale.plan_map(_record(), None, odm_factors=odm)
    assert plan["method"] == "day"
    assert set(plan["band_methods"].values()) == {"day"}
    # The shot at 12:04:06 gives G, RE, and NIR; red comes only from the shot at 11:55:32.
    assert plan["factors"] == {"G": 5.6217, "R": 5.4058, "RE": 4.8904, "NIR": 4.1508}
    assert plan["scale"]["G"] == pytest.approx(5.6217 / OLD_MEDIANS["G"])
    assert plan["day_shots"]["R"] == ["DJI_20251217115532_0001"]


def test_odm_flights_that_take_other_factors_of_their_day_need_a_rerun() -> None:
    """One scale cannot stand for two flights whose times on a panel day differ."""
    odm = {
        "flights": [
            _timed(
                _odm_flight(0, OLD_MEDIANS, ALL_MEDIAN),
                "DJI_20260527123000_0001",
                "DJI_20260527124000_0200",
            ),
            _timed(
                _odm_flight(1, OLD_MEDIANS, ALL_MEDIAN),
                "DJI_20260527140000_0001",
                "DJI_20260527142000_0200",
            ),
        ]
    }
    with pytest.raises(scale.ScaleRefusal, match="needs a rerun") as refusal:
        scale.plan_map(_record(), None, odm_factors=odm)
    assert refusal.value.code == "calibrated"


def test_a_plain_map_scales_by_its_factors() -> None:
    """Without ODM factors the scale of the plan is the factors themselves."""
    plan = scale.plan_map(_record(), PHOTOS, odm_factors=None)
    assert plan["scale"] == plan["factors"] and plan["odm_factors"] is None
