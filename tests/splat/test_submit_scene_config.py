"""Regression tests for the scene-config submit helper."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest
import yaml

from splat.scripts.submit_scene_config import (
    _submit_scene_script as submit_scene_script,
    main as submit_scene_main,
    run_with_args,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_production_scene_images_match_canonical_defaults() -> None:
    """Keep every production scene on the canonical immutable pipeline images."""
    config_root = REPO_ROOT / "splat" / "configs"
    canonical_env = yaml.safe_load((config_root / "scene.yaml").read_text(encoding="utf-8"))[
        "env"
    ]
    canonical_images = {name: canonical_env[name] for name in ("COLMAP_IMAGE", "TRAIN_IMAGE")}

    production_scenes = sorted(
        path
        for path in (config_root / "scenes").glob("*.yaml")
        if not path.name.startswith("example-")
    )

    assert production_scenes
    for scene_path in production_scenes:
        scene_env = yaml.safe_load(scene_path.read_text(encoding="utf-8"))["env"]
        assert {name: scene_env[name] for name in canonical_images} == canonical_images, (
            scene_path.relative_to(REPO_ROOT)
        )


def test_submit_scene_script_resolves_sibling_shell_helper() -> None:
    """Keep the Python wrapper pointed at the live shell submit helper."""
    assert submit_scene_script() == REPO_ROOT / "splat" / "scripts" / "submit_scene.sh"


def test_run_with_args_sets_scene_config_path_and_calls_submit_helper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Submit scene YAMLs through SCENE_CONFIG_PATH and the shared shell helper."""
    scene_config_path = tmp_path / "scene.yaml"
    scene_config_path.write_text("env:\n  SCENE_ID: example\n", encoding="utf-8")

    captured_env: dict[str, str] = {}

    def fake_call_submit_scene(env: dict[str, str]) -> int:
        """Stub scene submit caller that captures the environment and returns a
        fixed exit code."""
        captured_env.update(env)
        return 17

    monkeypatch.setitem(
        run_with_args.__globals__,
        "_call_submit_scene",
        fake_call_submit_scene,
    )

    exit_code = submit_scene_main([str(scene_config_path)])

    assert exit_code == 17
    assert captured_env["SCENE_CONFIG_PATH"] == str(scene_config_path)
    assert f"Submitting via SCENE_CONFIG_PATH={scene_config_path}" in capsys.readouterr().err


def test_run_with_args_rejects_lower_case_manifest_payload(tmp_path: Path) -> None:
    """Reject removed lower-case manifest payloads instead of silently translating them."""
    lower_case_manifest_path = tmp_path / "lower-case.yaml"
    lower_case_manifest_path.write_text(
        "scene_id: example\nk8s_namespace: ihv-cenic\n",
        encoding="utf-8",
    )

    with pytest.raises(
        SystemExit,
        match="Lower-case manifest payloads are no longer supported",
    ):
        run_with_args(argparse.Namespace(scene_config_path=lower_case_manifest_path))
