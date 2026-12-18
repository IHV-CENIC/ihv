"""Admit a fixed-pose candidate through the registration screen and support pruning."""

import json
from pathlib import Path

import numpy as np
import pytest

from ingestion.workflows import splat_ground_admission as admission
from tests.support.colmap_model_test_support import colmap_stand_in, write_camera, write_points

SOURCE = "bnorth-0713/clip-001"
EVAL = {2}
WEAK = 4
SCREEN = {"min_points": 20, "min_source_fraction": 0.75}
SUBSET = {"minimum_image_points": 10}


def name(capture):
    """Return the role name of one capture of the single face."""
    split = "eval" if capture in EVAL else "train"
    return f"view-00/{split}_capture_{capture:06d}.jpg"


def write_candidate(root, *, extra=None):
    """Write six captures along x that see a grid of 40 points; one capture sees only 3."""
    root.mkdir()
    write_camera(root, (100.0, 100.0, 120.0, 100.0), size=240)
    # write_camera makes a square camera; give it the 240 by 200 size of the views.
    data = bytearray((root / "cameras.bin").read_bytes())
    data[24:32] = (200).to_bytes(8, "little")
    (root / "cameras.bin").write_bytes(bytes(data))
    grid = [(x, y, 10.0) for x in range(-1, 7) for y in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    captures = list(range(6))
    names = [name(c) for c in captures] + ([extra] if extra else [])
    observations = {c: [] for c in range(len(names))}
    tracks = []
    for point, (x, y, z) in enumerate(grid, 1):
        track = []
        for c in range(len(names)):
            if c == WEAK and point > 3:
                continue
            observations[c].append((120 + 100 * (x - c) / z, 100 + 100 * y / z, point))
            track.append((c + 1, len(observations[c]) - 1))
        tracks.append((point, (x, y, z), 0.5, track))
    write_points(root, tracks)
    records = b""
    for c, image in enumerate(names):
        rows = observations[c]
        records += (
            np.array([c + 1], "<u4").tobytes()
            + np.array([1, 0, 0, 0, -float(c), 0, 0], "<f8").tobytes()
            + np.array([1], "<u4").tobytes()
            + image.encode()
            + b"\0"
            + np.array([len(rows)], "<u8").tobytes()
            + b"".join(
                np.array([u, v], "<f8").tobytes() + np.array([p], "<u8").tobytes()
                for u, v, p in rows
            )
        )
    (root / "images.bin").write_bytes(np.array([len(names)], "<u8").tobytes() + records)
    return [
        {
            "name": name(c),
            "source_id": SOURCE,
            "physical_capture_id": f"frame-{c}",
            "split": "eval" if c in EVAL else "train",
        }
        for c in captures
    ]


@pytest.fixture(autouse=True)
def stand_in_colmap(monkeypatch):
    """Run the COLMAP converter and deleter on the small models without the binary."""
    monkeypatch.setattr(admission.subprocess, "run", colmap_stand_in)


def test_unsupported_view_is_pruned_and_the_patch_admitted(tmp_path):
    """Drop the weak view, keep every pose and camera, and write the split lists."""
    rows = write_candidate(tmp_path / "candidate")
    summary = admission.admit_ground_patch(
        tmp_path / "candidate",
        rows,
        tmp_path / "admitted",
        screen_policy=SCREEN,
        subset_policy=SUBSET,
    )
    assert summary["status"] == "ground_geometry_admitted"
    assert summary["retained_images"] == 5
    assert summary["retained_captures_by_split"] == {"train": 4, "eval": 1}
    assert [list(step["unsupported_views"]) for step in summary["support_pruning"]] == [
        [name(WEAK)]
    ]
    assert summary["pose_change"]["max_rotation_deg"] == 0.0
    scene = tmp_path / "admitted/pilot"
    admitted = json.loads((scene / "expected-images.json").read_text())
    assert [row["name"] for row in admitted] == [name(c) for c in (0, 1, 2, 3, 5)]
    assert (scene / "train_list.txt").read_text().split() == [name(c) for c in (0, 1, 3, 5)]
    assert (scene / "val_list.txt").read_text().split() == [name(2)]
    assert (scene / "test_list.txt").read_text() == (scene / "val_list.txt").read_text()
    status = json.loads((tmp_path / "admitted/status.json").read_text())
    assert status == summary


def test_rejected_views_leave_before_the_screen_and_pruning(tmp_path):
    """Delete each rejected view that the candidate registers, then admit the rest."""
    rows = write_candidate(tmp_path / "candidate")
    summary = admission.admit_ground_patch(
        tmp_path / "candidate",
        rows,
        tmp_path / "admitted",
        screen_policy=SCREEN,
        subset_policy=SUBSET,
        rejected_views=[name(1), "view-01/eval_capture_000099.jpg"],
    )
    assert summary["rejected_views"] == [name(1)]
    assert summary["candidate_images"] == 6
    assert summary["retained_captures_by_split"] == {"train": 3, "eval": 1}
    admitted = json.loads((tmp_path / "admitted/pilot/expected-images.json").read_text())
    assert [row["name"] for row in admitted] == [name(c) for c in (0, 2, 3, 5)]
    assert (tmp_path / "admitted/rejected-views.txt").read_text().split() == [name(1)]


def test_rejection_deletes_from_the_model_without_its_rig(tmp_path, monkeypatch):
    """Delete a rejected view from the three model files only, as the pruning does.

    COLMAP's deleter is rig-aware: on a model with ``rigs.bin`` and ``frames.bin`` it does
    not delete only the named view.
    """
    rows = write_candidate(tmp_path / "candidate")
    for name_ in ("rigs.bin", "frames.bin"):
        (tmp_path / "candidate" / name_).write_bytes(b"rig")
    inputs = []

    def deleter_without_rig(command, *, check, timeout=None):
        if command[1] == "image_deleter":
            source = Path(command[command.index("--input_path") + 1])
            inputs.append(sorted(path.name for path in source.iterdir()))
        colmap_stand_in(command, check=check, timeout=timeout)

    monkeypatch.setattr(admission.subprocess, "run", deleter_without_rig)
    summary = admission.admit_ground_patch(
        tmp_path / "candidate",
        rows,
        tmp_path / "admitted",
        screen_policy=SCREEN,
        subset_policy=SUBSET,
        rejected_views=[name(1)],
    )
    assert summary["rejected_views"] == [name(1)]
    assert inputs[0] == ["cameras.bin", "images.bin", "points3D.bin"]


def test_pruning_below_the_capture_floor_holds_the_patch(tmp_path):
    """Hold when the pruned training captures fall below the screen's capture fraction."""
    rows = write_candidate(tmp_path / "candidate")
    with pytest.raises(admission.AdmissionHold, match="too few captures"):
        admission.admit_ground_patch(
            tmp_path / "candidate",
            rows,
            tmp_path / "admitted",
            screen_policy={**SCREEN, "min_source_fraction": 0.85},
            subset_policy=SUBSET,
        )


def test_candidate_views_must_come_from_the_expected_set(tmp_path):
    """Reject a candidate that registers a view outside the expected images."""
    rows = write_candidate(tmp_path / "candidate", extra="view-00/train_capture_000099.jpg")
    with pytest.raises(ValueError, match="outside the expected"):
        admission.admit_ground_patch(tmp_path / "candidate", rows, tmp_path / "admitted")


def test_cli_writes_the_hold_and_exits_one(tmp_path):
    """Write a held status file and exit 1, as the held-out audit does on a hold."""
    rows = write_candidate(tmp_path / "candidate")
    expected = tmp_path / "expected-images.json"
    expected.write_text(json.dumps(rows))
    policy = tmp_path / "policy.json"
    held = {"screen": {**SCREEN, "min_source_fraction": 0.85}, "subset": SUBSET}
    policy.write_text(json.dumps(held))
    destination = tmp_path / "admitted"
    arguments = [str(tmp_path / "candidate"), str(expected), str(destination)]
    assert admission.main([*arguments, "--policy", str(policy)]) == 1
    status = json.loads((destination / "status.json").read_text())
    assert status["status"] == "admission_held"
    assert "too few captures" in status["reason"]


def write_bindable_scene(root):
    """Write an admitted scene, its source views and person masks for two views."""
    from PIL import Image

    from common.io.file_hashes import sha256_file

    names = [name(0), name(2)]
    scene = root / "admitted/pilot"
    registered = scene / "sfm/registered"
    (registered / "masks/view-00").mkdir(parents=True)
    images, persons = root / "images", root / "person-masks"
    support = {}
    records = []
    for index, image in enumerate(names):
        rgb = images / image
        rgb.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 4), (index * 40, 90, 160)).save(rgb, format="PNG")
        keep = Image.new("L", (8, 4), 0)
        keep.paste(255, (0, 0, 6, 4))
        file = f"masks/{image[:-4]}.png"
        keep.save(registered / file)
        support[image] = {"file": file}
        person = Image.new("L", (8, 4), 255)
        person.paste(0, (4, 0, 8, 4))
        (persons / image).parent.mkdir(parents=True, exist_ok=True)
        person.save(persons / f"{image}.png")
        records.append(
            {
                "image": image,
                "image_sha256": sha256_file(rgb),
                "mask_sha256": sha256_file(persons / f"{image}.png"),
            }
        )
    (registered / "training-geometry.json").write_text(json.dumps({"masks": support}))
    (persons / "masks.json").write_text(json.dumps({"images": records}))
    rows = [
        {"name": image, "split": split, "physical_capture_id": image, "source_id": SOURCE}
        for image, split in zip(names, ("train", "eval"))
    ]
    (scene / "expected-images.json").write_text(json.dumps(rows))
    return root / "admitted", images, persons


def test_binding_multiplies_person_and_support_masks(tmp_path):
    """Keep only pixels that both masks keep, and record each view for the trainer."""
    import numpy as np
    from PIL import Image

    admitted, images, persons = write_bindable_scene(tmp_path)
    manifest = admission.bind_training_inputs(admitted, images, persons)
    scene = admitted / "pilot"
    assert [frame["image"] for frame in manifest["frames"]] == [name(0), name(2)]
    assert [frame["split"] for frame in manifest["frames"]] == ["train", "eval"]
    assert json.loads((scene / "manifest.json").read_text()) == manifest
    mask = np.asarray(Image.open(scene / f"input/masks/{name(2)[:-4]}.png"))
    # The person mask drops columns 4 to 7 and the support mask drops columns 6 and 7.
    assert (mask[:, :4] == 255).all() and (mask[:, 4:] == 0).all()
    copied = scene / "input/images" / name(2)
    assert copied.read_bytes() == (images / name(2)).read_bytes()


def test_binding_rejects_changed_sources_and_empty_masks(tmp_path):
    """Reject a view that differs from its person-mask record, or keeps no pixel."""
    from PIL import Image

    admitted, images, persons = write_bindable_scene(tmp_path)
    Image.new("RGB", (8, 4), (1, 2, 3)).save(images / name(0), format="PNG")
    with pytest.raises(ValueError, match="person-mask record"):
        admission.bind_training_inputs(admitted, images, persons)

    admitted, images, persons = write_bindable_scene(tmp_path / "empty")
    support = admitted / "pilot/sfm/registered" / f"masks/{name(0)[:-4]}.png"
    Image.new("L", (8, 4), 0).save(support)
    with pytest.raises(ValueError, match="no pixel"):
        admission.bind_training_inputs(admitted, images, persons)


def write_sky_masks(root, images, rows):
    """Write a sky receipt that marks the top row of each view as sky."""
    from PIL import Image

    from common.io.file_hashes import sha256_file

    frames = []
    for row in rows:
        sky = Image.new("L", (8, 4), 0)
        sky.paste(255, (0, 0, 8, 1))
        path = root / "sky" / f"{row['name'][:-4]}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        sky.save(path)
        frames.append(
            {
                "image": row["name"],
                "split": row["split"],
                "image_sha256": sha256_file(images / row["name"]),
                "sky": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
            }
        )
    proof = {"status": "sky_masks_inferred", "model": "da3metric-large", "threshold": 0.5}
    (root / "ready.json").write_text(json.dumps({**proof, "frames": frames}))
    return root


def load_sky_losses(monkeypatch):
    """Load the trainer runtime module that reads the sky loss overlay."""
    import importlib.util

    root = Path(__file__).resolve().parents[3]
    runtime = root / "splat/images/splat-trainer/runtime"
    monkeypatch.syspath_prepend(str(runtime))
    path = runtime / "sky_losses.py"
    spec = importlib.util.spec_from_file_location("image_sky_losses", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_binding_removes_the_sky_and_writes_the_trainer_overlay(tmp_path, monkeypatch):
    """Drop sky from each loss mask, and bind all sky, also outside it, as the overlay."""
    import numpy as np
    from PIL import Image

    admitted, images, persons = write_bindable_scene(tmp_path)
    scene = admitted / "pilot"
    rows = [
        {"name": row["name"], "split": row["split"]}
        for row in json.loads((scene / "expected-images.json").read_text())
    ]
    sky = write_sky_masks(tmp_path / "sky-masks", images, rows)
    admission.bind_training_inputs(admitted, images, persons, sky_masks=sky)
    mask = np.asarray(Image.open(scene / f"input/masks/{name(2)[:-4]}.png"))
    # The sky drops row 0, the person mask columns 4 to 7, the support mask 6 and 7.
    assert (mask[0] == 0).all()
    assert (mask[1:, :4] == 255).all() and (mask[1:, 4:] == 0).all()
    overlay = scene / "input/sky"
    proof = json.loads((overlay / "ready.json").read_text())
    assert (proof["model"], proof["threshold"]) == ("da3metric-large", 0.5)
    masks = load_sky_losses(monkeypatch).read_overlay(overlay, scene / "manifest.json")
    assert list(masks) == [name(0)]
    # The overlay keeps the sky of row 0 under the person mask too: no RGB loss reaches it.
    assert masks[name(0)].read_bytes() == (sky / f"sky/{name(0)[:-4]}.png").read_bytes()


def test_binding_rejects_sky_masks_of_other_views(tmp_path):
    """Reject a sky receipt whose view digest or mask differs from the bound view."""
    from PIL import Image

    admitted, images, persons = write_bindable_scene(tmp_path)
    rows = [{"name": name(0), "split": "train"}, {"name": name(2), "split": "eval"}]
    sky = write_sky_masks(tmp_path / "sky-masks", images, rows)
    receipt = json.loads((sky / "ready.json").read_text())
    receipt["frames"][0]["image_sha256"] = "0" * 64
    (sky / "ready.json").write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="sky mask record"):
        admission.bind_training_inputs(admitted, images, persons, sky_masks=sky)

    admitted, images, persons = write_bindable_scene(tmp_path / "changed")
    sky = write_sky_masks(tmp_path / "changed/sky-masks", images, rows)
    Image.new("L", (8, 4), 255).save(sky / f"sky/{name(2)[:-4]}.png")
    with pytest.raises(ValueError, match="sky mask differs"):
        admission.bind_training_inputs(admitted, images, persons, sky_masks=sky)
