"""Check ODM source selection, download retries, and source retention.

Generated scripts run with local rclone sources or executable doubles. Tests keep
source files intact while checking staged images, collisions, and retry cleanup.
"""

from __future__ import annotations

from pathlib import Path
import ingestion.odm.direct_odm_batch_transfer_jobs as direct_odm_batch_transfer_jobs
import pytest
from ingestion.odm.direct_odm_batch_transfer_jobs import (
    build_direct_odm_transfer_job,
    direct_odm_transfer_job_name,
)
from tests.support.direct_odm_job_test_support import direct_odm_entry
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


def _same_day_source_members() -> list[dict[str, str]]:
    """Return independent records for the two May 27 source folders."""

    return [
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271323_002",
            "capture_date": "2026-05-27",
        },
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605271338_003",
            "capture_date": "2026-05-27",
        },
    ]


@pytest.mark.parametrize("scope", [None, "", "recursive", "root_native_only_typo"])
def test_download_rejects_native_exclusions_outside_root_scope(scope: str | None) -> None:
    """Do not silently retain images that the approval explicitly excludes."""
    entry = direct_odm_entry() | {"excluded_native_image_names": ["preview_F.JPG"]}
    if scope is not None:
        entry["source_image_scope"] = scope
    with pytest.raises(ValueError, match="require root_native_only download scope"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")


def test_download_without_exclusions_preserves_legacy_scope() -> None:
    """An empty exclusion list does not restrict a legacy recursive download."""
    entry = direct_odm_entry()
    original = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
    entry["excluded_native_image_names"] = []
    assert (
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
        == original
    )


def test_m3m_four_band_download_selects_spectral_input_and_checks_count() -> None:
    """An approved spectral trial excludes paired RGB without changing source inventory."""

    entry = direct_odm_entry() | {
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
        "file_count": 5,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert "+ *_MS_*.TIF" in script
    assert "+ *.JPG" not in script
    assert "-eq 4" in script

    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV/SORTED/UGCS/Big-2/2026-05-27/m3m/DJI_202605271338_003",
            "capture_date": "2026-05-27",
        }
    ]
    group = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = pod_spec_of(group)["containers"][0]["args"][0]
    assert "+ *_MS_*.TIF" in script
    assert "+ *.JPG" not in script
    assert "-eq 4" in script


def test_m3m_four_band_filter_copies_only_four_spectral_files(tmp_path: Path) -> None:
    """Real rclone leaves the paired RGB source in place and excludes it from ODM."""

    import os
    import shutil
    import subprocess

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to check the production filter")
    source = tmp_path / "source"
    source.mkdir()
    for band in ("G", "NIR", "RE", "R"):
        (source / f"DJI_20260527134050_0001_MS_{band}_point0.TIF").write_text(band)
    rgb = source / "DJI_20260527134050_0001_D_point0.JPG"
    rgb.write_text("RGB")
    entry = direct_odm_entry() | {
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
        "file_count": 5,
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    workdir = tmp_path / "work"
    script = script.replace(
        "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        str(workdir),
    ).replace("/config/rclone", str(tmp_path / "config"))
    script = script.replace(
        "s3:ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/",
        str(source),
    )
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert len(list((workdir / "images").glob("*.TIF"))) == 4
    assert not list((workdir / "images").glob("*.JPG"))
    assert rgb.read_text() == "RGB"


@pytest.mark.parametrize("selection", ["m3m_four_band", "unknown"])
def test_m3m_four_band_download_requires_approved_selection_count(selection: str) -> None:
    """Approved spectral selection requires a known mode and an explicit processing count."""

    entry = direct_odm_entry() | {"source_image_selection": selection}
    with pytest.raises(ValueError, match="selection|processing_file_count"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")


def test_m3m_four_band_download_rejects_rgb_asset() -> None:
    """Spectral selection rejects RGB assets before rendering a download Job."""

    entry = direct_odm_entry() | {
        "asset_class": "drone_rgb_image",
        "source_image_selection": "m3m_four_band",
        "processing_file_count": 4,
    }
    with pytest.raises(ValueError, match="requires drone_multispectral"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="spectral")


@pytest.mark.parametrize("grouped", [False, True])
def test_native_rgb_selection_preserves_sources_and_excludes_nested_images(
    tmp_path: Path, grouped: bool
) -> None:
    """Real rclone stages only root camera RGB images for either source form."""
    import os
    import shutil
    import subprocess

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to check the production filter")
    source = tmp_path / "source"
    source.mkdir()
    names = {
        "DJI_20260703115700_0001_D_point0.JPG": "RGB",
        "DJI_20260703115700_0001_MS_G_point0.TIF": "Green",
        "DJI_20260703115700_0001_F_point0.TIF": "F frame",
        "foreign.jpg": "foreign image",
        "nested/DJI_20260703115701_0002_D_point0.JPG": "nested RGB",
    }
    for name, value in names.items():
        path = source / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(value)
    record = direct_odm_entry() | {
        "asset_class": "drone_rgb_image",
        "dataset_id": "rgb-selection",
        "set_prefix": "IHV/SORTED/BLOCKS/B-North/2026-07-03/m3m/DJI_202607031154_002",
        "path_metadata": {"capture_date": "2026-07-03"},
        "source_image_selection": "m3m_rgb",
        "source_image_scope": "root_native_only",
        "processing_file_count": 1,
        "file_count": 5,
    }
    if grouped:
        record["source_inputs"] = [
            {"set_prefix": record["set_prefix"], "capture_date": "2026-07-03"}
        ]
    job = build_direct_odm_transfer_job(record, stage="source-download", batch_id="rgb")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    workdir = tmp_path / "work"
    script = script.replace("/workspace/odm-rgb-selection", str(workdir))
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    script = script.replace("s3:ihv-cenic/" + record["set_prefix"] + "/", str(source))
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    staged = list((workdir / "images").iterdir())
    assert [path.name for path in staged] == ["DJI_20260703115700_0001_D_point0.JPG"]
    assert staged[0].read_text() == "RGB"
    assert {name: (source / name).read_text() for name in names} == names


@pytest.mark.parametrize("count", [None, 0, -1, True, "1"])
def test_native_rgb_selection_requires_positive_processing_count(count: object) -> None:
    """A native selection cannot infer its image count from the mixed source."""
    record = direct_odm_entry() | {
        "asset_class": "drone_rgb_image",
        "source_image_selection": "m3m_rgb",
        "source_image_scope": "root_native_only",
        "processing_file_count": count,
    }
    with pytest.raises(ValueError, match="processing_file_count"):
        build_direct_odm_transfer_job(record, stage="source-download", batch_id="rgb")


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"asset_class": "drone_multispectral"}, "requires drone_rgb_image"),
        ({"source_image_scope": "recursive"}, "requires root_native_only"),
        ({"excluded_native_image_names": ["oblique_D.JPG"]}, "cannot exclude native"),
    ],
)
def test_native_rgb_selection_rejects_wrong_class_scope_or_image_exclusions(
    overrides: dict, message: str
) -> None:
    """Native RGB processing retains every camera RGB image in its selected root."""
    record = direct_odm_entry() | {
        "asset_class": "drone_rgb_image",
        "source_image_selection": "m3m_rgb",
        "source_image_scope": "root_native_only",
        "processing_file_count": 1,
    }
    with pytest.raises(ValueError, match=message):
        build_direct_odm_transfer_job(
            record | overrides, stage="source-download", batch_id="rgb"
        )


def test_download_rejects_unknown_source_scope_without_exclusions() -> None:
    """An unknown source scope fails even when no native images are excluded."""

    entry = direct_odm_entry() | {"source_image_scope": "root_native_only_typo"}
    with pytest.raises(ValueError, match="unsupported ODM source image scope"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")


def test_root_download_exclusions_preserve_job_identity() -> None:
    """Image basenames must not replace the transfer Job's Kubernetes name."""
    entry = direct_odm_entry() | {
        "file_count": 1,
        "source_image_scope": "root_native_only",
        "excluded_native_image_names": ["preview_F.JPG", "other_F.JPG"],
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="scope")
    assert job["metadata"]["name"] == direct_odm_transfer_job_name(
        entry["dataset_id"], stage="source-download"
    )
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert "--max-depth 1" in script
    for image_name in entry["excluded_native_image_names"]:
        assert f"/images/{image_name}" in script


def test_workspace_upload_does_not_apply_source_exclusion_rules() -> None:
    """Source selection must not prevent preservation of a completed workspace."""
    entry = direct_odm_entry()
    original = build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="scope")
    entry["excluded_native_image_names"] = ["preview_F.JPG"]
    assert (
        build_direct_odm_transfer_job(entry, stage="workspace-upload", batch_id="scope")
        == original
    )


def test_group_download_rejects_cross_day_sources() -> None:
    """A declared capture date cannot admit a different day's folder."""
    entry = direct_odm_entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = [
        {
            "set_prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202605281323_002",
            "capture_date": "2026-05-27",
        }
    ]
    with pytest.raises(ValueError, match="same-day"):
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="group")


def test_group_download_preserves_unique_names_and_rejects_collision(tmp_path: Path) -> None:
    """Two source folders cannot silently overwrite a same-named image."""
    import os
    import subprocess

    executable = tmp_path / "rclone"
    write_executable(executable, '#!/bin/sh\nmkdir -p "$3"\nprintf image > "$3/same.jpg"\n')
    entry = direct_odm_entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = _same_day_source_members()
    script = direct_odm_transfer_jobs_script = (
        direct_odm_batch_transfer_jobs._group_download_script(entry, str(tmp_path / "work"))
    )
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    result = subprocess.run(
        ["sh", "-c", script],
        env={
            **os.environ,
            "PATH": str(tmp_path) + ":" + os.environ["PATH"],
            "AWS_S3_ENDPOINT": "https://example.invalid",
        },
        capture_output=True,
    )
    assert result.returncode != 0, direct_odm_transfer_jobs_script
    assert (tmp_path / "work/images/same.jpg").read_text() == "image"


def test_group_download_restarts_after_later_member_failure(tmp_path: Path) -> None:
    """A partial staging attempt cannot poison a later successful retry."""
    import os
    import subprocess

    executable = tmp_path / "rclone"
    marker = tmp_path / "failed-once"
    write_executable(
        executable,
        "#!/bin/sh\n"
        'case "$2" in *1338*) if [ ! -e "$FAIL_MARKER" ]; then '
        'touch "$FAIL_MARKER"; exit 1; fi;; esac\n'
        'mkdir -p "$3"\nprintf image > "$3/$(basename "$2").jpg"\n',
    )
    entry = direct_odm_entry()
    entry["path_metadata"] = {"capture_date": "2026-05-27"}
    entry["source_inputs"] = _same_day_source_members()
    script = direct_odm_batch_transfer_jobs._group_download_script(
        entry, str(tmp_path / "work")
    )
    script = script.replace("/config/rclone", str(tmp_path / "config"))
    env = {
        **os.environ,
        "PATH": str(tmp_path) + ":" + os.environ["PATH"],
        "AWS_S3_ENDPOINT": "https://example.invalid",
        "FAIL_MARKER": str(marker),
    }
    first = subprocess.run(["sh", "-c", script], env=env, capture_output=True)
    assert first.returncode != 0
    assert len(list((tmp_path / "work/images").glob("*.jpg"))) == 1
    second = subprocess.run(["sh", "-c", script], env=env, capture_output=True)
    assert second.returncode == 0, second.stderr
    assert len(list((tmp_path / "work/images").glob("*.jpg"))) == 2
    assert not list((tmp_path / "work").glob("member-*"))


def test_root_group_download_excludes_nested_other_date_without_deleting_source(
    tmp_path: Path,
) -> None:
    """Real rclone stages native roots and leaves nested source files intact."""

    import os
    import shutil
    import subprocess

    if shutil.which("rclone") is None:
        pytest.skip("rclone is required to check the production depth option")
    members = [
        ("DJI_202605271323_002", "first.jpg", "2026-05-28/foreign.jpg"),
        ("DJI_202605271338_003", "second.TIF", "2026-05-28/foreign.TIF"),
    ]
    entry = direct_odm_entry() | {
        "file_count": 2,
        "source_image_scope": "root_native_only",
        "path_metadata": {"capture_date": "2026-05-27"},
        "source_inputs": _same_day_source_members(),
    }
    job = build_direct_odm_transfer_job(entry, stage="source-download", batch_id="root")
    script = pod_spec_of(job)["containers"][0]["args"][0]
    assert script.count("rclone copy --max-depth 1") == 2
    workdir = tmp_path / "work"
    script = script.replace(
        "/workspace/odm-drone-multispectral-20260108-h4-dji-202601081557-002",
        str(workdir),
    ).replace("/config/rclone", str(tmp_path / "config"))
    for name, native, nested in members:
        source = tmp_path / name
        (source / nested).parent.mkdir(parents=True, exist_ok=True)
        (source / native).write_text("native")
        (source / nested).write_text("other date")
        script = script.replace(f"s3:ihv-cenic/IHV_UPLOAD/_unsorted/M3M/{name}/", str(source))
    result = subprocess.run(
        ["sh", "-c", script],
        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert sorted(path.name for path in (workdir / "images").iterdir()) == [
        "first.jpg",
        "second.TIF",
    ]
    for name, _, nested in members:
        assert (tmp_path / name / nested).read_text() == "other date"
