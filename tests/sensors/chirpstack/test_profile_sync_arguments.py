"""Protect the shared profile-sync argument guard before operational work."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from sensors.chirpstack import guarded_profile_sync, sync_dragino_codec_safety
from sensors.chirpstack.milesight.device_profiles import profile_sync as milesight_profile_sync
from sensors.chirpstack.profile_sync_arguments import parse_profile_sync_args


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], {"env_file": Path(".env"), "apply": False, "snapshot": None, "report": None}),
        (
            ["--env-file", "custom.env", "--report", "dry.json"],
            {
                "env_file": Path("custom.env"),
                "apply": False,
                "snapshot": None,
                "report": Path("dry.json"),
            },
        ),
        (
            ["--apply", "--snapshot", "before.json", "--report", "after.json"],
            {
                "env_file": Path(".env"),
                "apply": True,
                "snapshot": Path("before.json"),
                "report": Path("after.json"),
            },
        ),
    ],
)
def test_valid_profile_arguments_keep_defaults_and_paths(
    argv: list[str], expected: dict
) -> None:
    """Dry runs remain the default and apply retains both supplied evidence paths."""

    assert vars(parse_profile_sync_args(argv)) == expected


@pytest.mark.parametrize("description", [None, "Dragino command description"])
def test_help_retains_the_calling_description(
    description: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    """Help exits successfully and includes a description only when the caller supplies one."""

    with pytest.raises(SystemExit) as error:
        parse_profile_sync_args(["--help"], description=description)
    assert error.value.code == 0
    output = capsys.readouterr()
    assert ("Dragino command description" in output.out) == (description is not None)
    assert "--env-file" in output.out
    assert "--snapshot" in output.out
    assert "--report" in output.out
    assert output.err == ""


@pytest.mark.parametrize("command", ["dragino", "milesight"])
@pytest.mark.parametrize(
    "extra", [[], ["--snapshot", "before.json"], ["--report", "after.json"]]
)
def test_apply_guard_precedes_settings_and_api_setup(
    command: str,
    extra: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Both real entrypoints reject missing evidence before settings or manager creation."""

    settings = Mock(side_effect=AssertionError("settings must not load"))
    monkeypatch.setattr(guarded_profile_sync, "load_settings", settings)
    with pytest.raises(SystemExit) as error:
        if command == "dragino":
            sync_dragino_codec_safety.main(["--apply", *extra])
        else:
            milesight_profile_sync.run_profile_sync_cli(
                SimpleNamespace(device_label="device"), Mock(), ["--apply", *extra]
            )
    assert error.value.code == 2
    assert "--snapshot and --report are required with --apply" in capsys.readouterr().err
    settings.assert_not_called()
