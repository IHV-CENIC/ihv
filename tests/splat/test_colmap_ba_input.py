"""Verify model staging and pose-prior summary handoffs for native COLMAP."""

from hashlib import sha256
import json

import pytest

from splat.scripts import colmap_ba_input
from splat.scripts.colmap_ba_input import detach_prior_summary, stage_model_input


MODELS = {name: name.encode() for name in ("cameras.bin", "images.bin", "points3D.bin")}
PRIORS = b"1 2 3\n"


def write_fixture(root, profile="pose_prior"):
    model = root / "model"
    model.mkdir(parents=True)
    for name, value in MODELS.items():
        (model / name).write_bytes(value)
    receipt = {
        "status": f"native_4_2_{profile}_ba_input_qualified",
        "models": {
            name: {"sha256": sha256(value).hexdigest()} for name, value in MODELS.items()
        },
    }
    if profile == "pose_prior":
        (root / "priors.txt").write_bytes(PRIORS)
        receipt["priors"] = {"sha256": sha256(PRIORS).hexdigest()}
    (root / "ready.json").write_text(json.dumps(receipt))


@pytest.mark.parametrize("profile", ["pinhole", "simple_radial", "pose_prior"])
def test_stage_keeps_approved_model_bytes_and_archived_receipt(tmp_path, profile):
    """Stage exact approved model bytes with receipts, and a pose prior only for pose_prior."""
    source, destination = tmp_path / "source", tmp_path / "work" / "input"
    write_fixture(source, profile)

    proof = stage_model_input(source, destination)

    expected = dict(MODELS)
    if profile == "pose_prior":
        expected["priors.txt"] = PRIORS
        assert (destination.parent / "priors.txt").read_bytes() == PRIORS
    else:
        assert not (destination.parent / "priors.txt").exists()
    assert proof == {
        name: {"sha256": sha256(value).hexdigest(), "bytes": len(value)}
        for name, value in expected.items()
    }
    assert {item.name: item.read_bytes() for item in destination.iterdir()} == MODELS


@pytest.mark.parametrize("damaged", ["model", "priors", "manifest"])
def test_stage_does_not_publish_incomplete_or_unverified_input(tmp_path, damaged):
    """Publish no model or prior when a file hash or the approved file set does not match."""
    source, destination = tmp_path / "source", tmp_path / "work" / "input"
    write_fixture(source)
    if damaged == "model":
        (source / "model" / "points3D.bin").write_bytes(b"changed")
    elif damaged == "priors":
        (source / "priors.txt").write_bytes(b"changed")
    else:
        ready = source / "ready.json"
        receipt = json.loads(ready.read_text())
        receipt["models"]["extra.bin"] = receipt["models"]["images.bin"]
        ready.write_text(json.dumps(receipt))

    with pytest.raises(ValueError):
        stage_model_input(source, destination)
    assert not destination.exists()
    assert not (destination.parent / "priors.txt").exists()


def test_stage_can_retry_after_publishing_verified_prior(tmp_path, monkeypatch):
    """Let a retry reuse the published prior after an interrupt before the model rename."""
    source, destination = tmp_path / "source", tmp_path / "work" / "input"
    write_fixture(source)

    def interrupt(*_):
        raise KeyboardInterrupt

    with monkeypatch.context() as injection:
        injection.setattr(colmap_ba_input, "rename_new_path", interrupt)
        with pytest.raises(KeyboardInterrupt):
            stage_model_input(source, destination)
    priors = destination.parent / "priors.txt"
    assert priors.read_bytes() == PRIORS
    assert not destination.exists()

    proof = stage_model_input(source, destination)
    assert proof["priors.txt"]["sha256"] == sha256(PRIORS).hexdigest()
    assert (destination / "images.bin").read_bytes() == MODELS["images.bin"]


def test_stage_preserves_conflicting_prior_and_existing_model(tmp_path):
    """Never replace a different pose prior or an existing model directory."""
    source, destination = tmp_path / "source", tmp_path / "work" / "input"
    write_fixture(source)
    destination.parent.mkdir()
    priors = destination.parent / "priors.txt"
    priors.write_bytes(b"previous")
    with pytest.raises(FileExistsError):
        stage_model_input(source, destination)
    assert priors.read_bytes() == b"previous"
    assert not destination.exists()

    destination.mkdir()
    (destination / "images.bin").write_bytes(b"previous model")
    with pytest.raises(FileExistsError):
        stage_model_input(source, destination)
    assert (destination / "images.bin").read_bytes() == b"previous model"


@pytest.mark.parametrize("basename", ["model\0ignored", "x" * 300])
def test_stage_invalid_destination_does_not_publish_prior(tmp_path, basename):
    """Publish no prior or model when the destination name is invalid."""
    source, parent = tmp_path / "source", tmp_path / "work"
    write_fixture(source)

    with pytest.raises((OSError, ValueError)):
        stage_model_input(source, parent / basename)

    assert not (parent / "priors.txt").exists()
    assert not (parent / "model").exists()


def test_detach_preserves_solver_summary_bytes(tmp_path):
    """Move the solver summary to the sidecar with exact bytes and return its object."""
    root, sidecar = tmp_path / "prepared", tmp_path / "prior-summary.json"
    write_fixture(root)
    source = root / "model" / "prior-summary.json"
    payload = b'{ "solver": "pose-prior", "iterations": 2 }\n'
    source.write_bytes(payload)

    assert detach_prior_summary(source.parent, sidecar) == {
        "solver": "pose-prior",
        "iterations": 2,
    }
    assert not source.exists()
    assert sidecar.read_bytes() == payload


@pytest.mark.parametrize("invalid", ["extra-file", "existing-sidecar"])
def test_detach_preserves_source_on_invalid_model_or_occupied_sidecar(tmp_path, invalid):
    """Keep the summary in place when the model has extra files or the sidecar exists."""
    root, sidecar = tmp_path / "prepared", tmp_path / "prior-summary.json"
    write_fixture(root)
    source = root / "model" / "prior-summary.json"
    source.write_bytes(b"{}")
    if invalid == "extra-file":
        (root / "model" / "notes.txt").touch()
        with pytest.raises(ValueError):
            detach_prior_summary(source.parent, sidecar)
        assert not sidecar.exists()
    else:
        sidecar.write_bytes(b"previous")
        with pytest.raises(FileExistsError):
            detach_prior_summary(source.parent, sidecar)
        assert sidecar.read_bytes() == b"previous"
    assert source.read_bytes() == b"{}"
