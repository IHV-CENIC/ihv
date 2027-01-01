"""Behavior of ``dev.tools.image_pins`` and the image rules that it checks in our files."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from dev.tools import image_pins
from tests.support.git_repository_support import GitRepository

OURS = image_pins.OUR_REGISTRY + "ihv-operations"
A, B, C = ("sha256:" + letter * 64 for letter in "abc")
# A SAM3 trial Job stays as we ran it, so the scan leaves it out.
TRIAL = "vision/k8s/sam3-i360-p-20260724-dense/job.yaml"


def _text(root: Path, path: str) -> str:
    return (root / path).read_text(encoding="utf-8")


def test_update_pins_one_tag_in_every_spelling_and_keeps_other_tags(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """A digest refresh reaches digest, tag-only, and code spellings, and skips records."""
    root = git_repository(
        tmp_path,
        {
            "a.yaml": f"image: docker.io/rclone/rclone:1.75.0@{A}\n",
            "b.yaml": "image: rclone/rclone:1.75.0\n",
            "c.py": 'RCLONE_IMAGE = "rclone/rclone:1.75.0"\n',
            "d.yaml": f"image: rclone/rclone:1.74.0@{A}\n",
            "e.yaml": "image: rclone/rclone:1.75.01\n",
            "README.md": f"image: rclone/rclone:1.75.0@{A}\n",
            "tests/f.py": f'IMAGE = "rclone/rclone:1.75.0@{A}"\n',
            TRIAL: "image: rclone/rclone:1.75.0\n",
        },
    )

    changes = image_pins.update(f"rclone/rclone:1.75.0@{B}", root=root)

    assert [change.path for change in changes] == ["a.yaml", "b.yaml", "c.py"]
    assert _text(root, "a.yaml") == f"image: docker.io/rclone/rclone:1.75.0@{B}\n"
    assert _text(root, "b.yaml") == f"image: rclone/rclone:1.75.0@{B}\n"
    assert _text(root, "c.py") == f'RCLONE_IMAGE = "rclone/rclone:1.75.0@{B}"\n'
    assert _text(root, "d.yaml") == f"image: rclone/rclone:1.74.0@{A}\n"
    assert _text(root, "e.yaml") == "image: rclone/rclone:1.75.01\n"
    assert _text(root, "README.md") == f"image: rclone/rclone:1.75.0@{A}\n"
    assert _text(root, "tests/f.py") == f'IMAGE = "rclone/rclone:1.75.0@{A}"\n'
    assert _text(root, TRIAL) == "image: rclone/rclone:1.75.0\n"


def test_update_from_a_tag_moves_every_reference_to_the_new_version(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """``--from name:tag`` replaces that version, digest or not, with the new reference."""
    root = git_repository(
        tmp_path,
        {
            "a.yaml": f"image: docker.io/library/python:3.14.7-slim@{A}\n",
            "Dockerfile.x": "FROM python:3.14.7-slim\n",
            "b.yaml": f"image: python:3.14.8-slim@{C}\n",
        },
    )

    changes = image_pins.update(f"python:3.15.0-slim@{B}", "python:3.14.7-slim", root=root)

    assert len(changes) == 2
    assert _text(root, "a.yaml") == f"image: docker.io/library/python:3.15.0-slim@{B}\n"
    assert _text(root, "Dockerfile.x") == f"FROM python:3.15.0-slim@{B}\n"
    assert _text(root, "b.yaml") == f"image: python:3.14.8-slim@{C}\n"


def test_update_from_one_digest_keeps_the_other_builds(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """``--from name@digest`` moves only that build. Without it, every build moves."""
    root = git_repository(
        tmp_path, {"a.yaml": f"image: {OURS}@{A}\n", "b.yaml": f"image: {OURS}@{B}\n"}
    )

    image_pins.update(f"{OURS}@{C}", f"{OURS}@{A}", root=root)
    assert (_text(root, "a.yaml"), _text(root, "b.yaml")) == (
        f"image: {OURS}@{C}\n",
        f"image: {OURS}@{B}\n",
    )

    image_pins.update(f"{OURS}@{A}", root=root)
    assert _text(root, "a.yaml") == _text(root, "b.yaml") == f"image: {OURS}@{A}\n"


def test_update_reads_a_shell_default_after_colon_dash(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """A ``${NAME:-image}`` default is a reference, with a digest or with only a tag."""
    root = git_repository(
        tmp_path,
        {
            "a.sh": f'IMAGE="${{IMAGE:-{OURS}@{A}}}"\n',
            "b.sh": 'pairs=(KUBECTL_IMAGE "${KUBECTL_IMAGE:-alpine/k8s:1.34.9}")\n',
        },
    )

    assert [ref.text for ref in image_pins.references(root)] == [
        f"{OURS}@{A}",
        "alpine/k8s:1.34.9",
    ]
    image_pins.update(f"{OURS}@{B}", root=root)
    image_pins.update(f"alpine/k8s:1.34.9@{C}", root=root)
    assert _text(root, "a.sh") == f'IMAGE="${{IMAGE:-{OURS}@{B}}}"\n'
    assert _text(root, "b.sh") == (
        f'pairs=(KUBECTL_IMAGE "${{KUBECTL_IMAGE:-alpine/k8s:1.34.9@{C}}}")\n'
    )


def test_update_dry_run_writes_nothing(tmp_path: Path, git_repository: GitRepository) -> None:
    """With ``write=False`` the changes come back and each file stays the same."""
    root = git_repository(tmp_path, {"a.yaml": f"image: {OURS}@{A}\n"})

    changes = image_pins.update(f"{OURS}@{B}", root=root, write=False)

    assert [(change.old, change.new) for change in changes] == [(f"{OURS}@{A}", f"{OURS}@{B}")]
    assert _text(root, "a.yaml") == f"image: {OURS}@{A}\n"


@pytest.mark.parametrize("new", ["rclone/rclone:1.75.0", f"rclone/rclone:1.75.0@{A[:20]}"])
def test_update_refuses_a_new_reference_without_a_full_digest(
    tmp_path: Path, new: str, git_repository: GitRepository
) -> None:
    """A tag or a short digest cannot pin an image."""
    root = git_repository(tmp_path, {"a.yaml": "image: rclone/rclone:1.75.0\n"})

    with pytest.raises(ValueError):
        image_pins.update(new, root=root)
    assert _text(root, "a.yaml") == "image: rclone/rclone:1.75.0\n"


def test_command_prints_each_change_and_exits_1_when_no_reference_matches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    git_repository: GitRepository,
) -> None:
    """The command scans the repository root. A typing error in the name fails it."""
    root = git_repository(tmp_path, {"a.yaml": f"image: {OURS}@{A}\n"})
    monkeypatch.setattr(image_pins, "REPOSITORY_ROOT", root)

    assert image_pins.main(["update", f"{OURS}@{B}", "--dry-run"]) == 0
    assert capsys.readouterr().out == (
        f"a.yaml:1: {OURS}@{A} -> {OURS}@{B}\n1 references in 1 files.\n"
    )
    assert image_pins.main(["update", f"{OURS}-typo@{B}"]) == 1
    assert "0 references in 0 files." in capsys.readouterr().out


def test_references_join_a_split_helm_image_into_one_reference(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Helm values that split an image into keys give one reference at the ``tag`` line."""
    root = git_repository(
        tmp_path,
        {
            "bitnami.yaml": (
                "postgresql:\n  image:\n    registry: gitlab-registry.nrp-nautilus.io\n"
                "    repository: ihv-cenic1/ihv/ihv-cvat-postgres\n"
                "    # Bitnami takes the digest in the tag.\n"
                f'    tag: 18.6-ihv.1@{A}\n    digest: ""\n  postgresqlDataDir: /data\n'
            ),
            "runner.yaml": (
                "image:\n  registry: registry.gitlab.com\n  image: gitlab-org/gitlab-runner\n"
                f"  tag: alpine-v19.5.4@{B}\nreplicas: 1\n"
            ),
            "chart.yaml": 'image:\n  repository: rclone/rclone\n  tag: "1.75.0"\n',
            "pinned.yaml": f"image: rclone/rclone:1.75.0@{C}\n",
        },
    )

    refs = image_pins.references(root)

    runner = "registry.gitlab.com/gitlab-org/gitlab-runner"
    assert sorted((ref.path, ref.line, ref.name, ref.tag, ref.digest) for ref in refs) == [
        ("bitnami.yaml", 6, image_pins.OUR_REGISTRY + "ihv-cvat-postgres", "18.6-ihv.1", A),
        ("chart.yaml", 3, "rclone/rclone", "1.75.0", ""),
        ("pinned.yaml", 1, "rclone/rclone", "1.75.0", C),
        ("runner.yaml", 4, runner, "alpine-v19.5.4", B),
    ]
    assert [ref.path for ref in image_pins.unpinned(refs)] == ["chart.yaml"]


def test_update_rewrites_the_tag_and_digest_keys_of_a_split_helm_image(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """A split image keeps its keys, quotes, and comments, and its digest stays in its key."""
    root = git_repository(
        tmp_path,
        {
            "in-tag.yaml": (
                "image:\n  registry: docker.io\n  repository: rclone/rclone\n"
                f'  tag: 1.75.0@{A}  # Bitnami\n  digest: ""\n'
            ),
            "in-digest.yaml": (
                f'image:\n  repository: rclone/rclone\n  tag: "1.75.0"\n  digest: "{A}"\n'
            ),
            "no-digest.yaml": "image:\n  repository: rclone/rclone\n  tag: '1.75.0'\n",
            "other-tag.yaml": f"image:\n  repository: rclone/rclone\n  tag: 1.74.0@{A}\n",
        },
    )

    changes = image_pins.update(f"rclone/rclone:1.75.0@{B}", root=root)

    assert [(change.path, change.line, change.old, change.new) for change in changes] == [
        ("in-digest.yaml", 3, f"rclone/rclone:1.75.0@{A}", f"rclone/rclone:1.75.0@{B}"),
        (
            "in-tag.yaml",
            4,
            f"docker.io/rclone/rclone:1.75.0@{A}",
            f"docker.io/rclone/rclone:1.75.0@{B}",
        ),
        ("no-digest.yaml", 3, "rclone/rclone:1.75.0", f"rclone/rclone:1.75.0@{B}"),
    ]
    assert _text(root, "in-tag.yaml") == (
        "image:\n  registry: docker.io\n  repository: rclone/rclone\n"
        f'  tag: 1.75.0@{B}  # Bitnami\n  digest: ""\n'
    )
    assert _text(root, "in-digest.yaml") == (
        f'image:\n  repository: rclone/rclone\n  tag: "1.75.0"\n  digest: "{B}"\n'
    )
    assert _text(root, "no-digest.yaml") == (
        f"image:\n  repository: rclone/rclone\n  tag: '1.75.0@{B}'\n"
    )
    assert _text(root, "other-tag.yaml") == (
        f"image:\n  repository: rclone/rclone\n  tag: 1.74.0@{A}\n"
    )


def test_image_fields_read_the_image_after_a_yaml_anchor() -> None:
    """An anchored image counts, so the digest rule checks it, and its aliases do not."""
    text = (
        "containers:\n"
        "  - image: &review-image python:3.14-slim\n"
        "  - image: *review-image\n"
        "  - image: &bare\n"
    )

    assert image_pins.image_fields("job.yaml", text) == [(2, "python:3.14-slim")]


def test_report_lists_drift_tag_spread_and_tag_only_references(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """The report names each kind of finding with its files, and Docker Hub spellings join."""
    root = git_repository(
        tmp_path,
        {
            "a.yaml": f"image: {OURS}@{A}\n",
            "b.yaml": f"image: {OURS}@{B}\n",
            "c.yaml": f"image: docker.io/library/python:3.14@{A}\n",
            "d.yaml": f"image: python:3.14@{B}\n",
            "e.yaml": "image: python:3.15\n",
            "f.sh": ': "${HELPER_IMAGE:=python:3.14}"\n',
        },
    )

    text = image_pins.report(image_pins.references(root))

    assert "Our images with more than one digest in use: 1" in text
    assert "Third-party tags with more than one digest: 1" in text
    assert f"    {B[7:19]} in 1: b.yaml" in text
    assert "  python: 3.14, 3.15" in text
    assert "Tag-only references with a digest in another file: 1" in text
    assert "  f.sh:1: python:3.14" in text


def test_each_third_party_tag_has_one_digest() -> None:
    """Our files pin each third-party tag to one digest, so one update reaches every copy."""
    refs = image_pins.references()

    assert image_pins.digests_by_tag(ref for ref in refs if not ref.ours) == {}


def _compose_builds(path: str, text: str) -> set[str]:
    """Return the images that a Compose service builds from source on the host."""
    if "compose" not in Path(path).name or Path(path).suffix not in {".yml", ".yaml"}:
        return set()
    services = (yaml.safe_load(text) or {}).get("services") or {}
    return {
        service["image"]
        for service in services.values()
        if isinstance(service, dict) and "build" in service and "image" in service
    }


def test_each_image_that_our_files_set_names_a_digest() -> None:
    """Each image names a digest, so a moved tag cannot change what a manifest runs.

    The scan covers YAML ``image:`` values, Dockerfile ``FROM`` lines, and image values in
    Python, shell, and ``.env`` files. A Compose service that builds its image on the host
    keeps a local tag, and the SAM3 trial Jobs stay as we ran them.
    """
    root = image_pins.REPOSITORY_ROOT
    found = 0
    unpinned = []
    for path in image_pins.scanned_files(root):
        if not (root / path).is_file():
            continue
        try:
            text = (root / path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        local = _compose_builds(path, text)
        for line, written in image_pins.image_fields(path, text):
            found += 1
            try:
                ref = image_pins.parse(written)
            except ValueError:
                unpinned.append(f"{path}:{line}: {written}")
                continue
            if not ref.digest and written not in local:
                unpinned.append(f"{path}:{line}: {written}")
    assert found > 300
    assert unpinned == []
