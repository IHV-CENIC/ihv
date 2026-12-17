"""Check the map stack image pins before deployment and the live images after it."""

from __future__ import annotations

from pathlib import Path
import re
import shutil

import pytest

from map.scripts import map_stack_images
from map.scripts.map_stack_images import DEPLOYMENTS, MANIFESTS, ROOT, Container, check, drift

OTHER_DIGEST = "sha256:" + "b" * 64


def copy_stack(tmp_path: Path) -> Path:
    """Copy the stack manifests into a scratch root that a test can edit."""
    for manifest in MANIFESTS:
        target = tmp_path / manifest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / manifest, target)
    return tmp_path


def replace_image(root: Path, container: Container, image: str) -> None:
    """Point one container of a scratch manifest at another image."""
    path = root / container.manifest
    old = container.image(root)
    text = path.read_text()
    assert text.count(f"image: {old}") >= 1
    lines = text.splitlines(keepends=True)
    seen_workload = False
    for index, line in enumerate(lines):
        if re.search(rf"(name|generateName): {re.escape(container.workload)}$", line.strip()):
            seen_workload = True
        if seen_workload and line.strip() == f"- name: {container.name}":
            image_line = next(
                offset for offset in range(index, len(lines)) if "image: " in lines[offset]
            )
            lines[image_line] = lines[image_line].replace(old, image)
            break
    path.write_text("".join(lines))
    assert container.image(root) == image


def test_stack_manifests_pass_the_check() -> None:
    """The checked-in manifests name digests, and each shared image is one image."""
    assert check() == []
    assert map_stack_images.main(["check"]) == 0


def test_check_reports_a_tag_in_an_init_container(tmp_path: Path) -> None:
    """A tag fails even where the rollout comparison does not look."""
    root = copy_stack(tmp_path)
    migrate = Container("map/k8s/better-auth.yaml", "map-better-auth", "migrate")
    tagged = migrate.image(root).split("@")[0] + ":latest"
    replace_image(root, migrate, tagged)

    problems = check(root)

    assert any("migrate must name a sha256 digest" in problem for problem in problems)


def test_check_reports_a_schema_job_on_another_api_image(tmp_path: Path) -> None:
    """The schema Job must run the API image that the release deploys."""
    root = copy_stack(tmp_path)
    job = Container(
        "map/k8s/field-capture-schema-migration.yaml", "map-field-capture-schema-", "migrate"
    )
    replace_image(root, job, job.image(root).split("@")[0] + "@" + OTHER_DIGEST)

    problems = check(root)

    assert len(problems) == 1
    assert "map-field-capture-schema-/migrate" in problems[0]
    assert "must name one image" in problems[0]


def test_drift_reports_a_deployment_on_another_image() -> None:
    """A Deployment that kept another image fails the post-rollout check."""
    worker = next(
        item for item in DEPLOYMENTS if item.workload == "map-field-capture-media-worker"
    )

    def live(container: Container) -> str:
        image = container.image(ROOT)
        return image.split("@")[0] + "@" + OTHER_DIGEST if container == worker else image

    problems = drift(live)

    assert problems == [
        "map-field-capture-media-worker did not retain the image digest of its manifest: "
        + worker.image(ROOT).split("@")[0]
        + "@"
        + OTHER_DIGEST
    ]


def test_drift_is_empty_when_every_deployment_matches() -> None:
    """Scaled-to-zero Deployments are compared too, so a release updates their templates."""
    assert {item.workload for item in DEPLOYMENTS} >= {
        "map-field-capture-stt",
        "map-field-capture-media-worker",
    }
    assert drift(lambda container: container.image(ROOT)) == []


def test_verify_exits_one_on_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    """The command fails the deployment when a Deployment kept another image."""
    monkeypatch.setattr(
        map_stack_images, "live_image", lambda namespace: lambda container: "registry/x:tag"
    )
    assert map_stack_images.main(["verify", "--namespace", "ihv-cenic"]) == 1


def test_release_steps_check_the_pins_before_the_schema_job() -> None:
    """The documented release checks the pins before the schema Job changes the database."""
    readme = (ROOT / "map/README.md").read_text()

    check = readme.index("python3 -m map.scripts.map_stack_images check")
    assert check < readme.index("create -f field-capture-schema-release.yaml")
