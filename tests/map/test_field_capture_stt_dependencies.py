"""Exercise the STT Dockerfile's dependency resolution with offline wheel metadata."""

import json
import os
from pathlib import Path
import re
import subprocess
import venv
import zipfile


def _wheel(directory, name, version, requirements=(), extras=()):
    """Keep only the published dependency edges needed to reproduce the conflict."""
    distribution = name.replace("-", "_")
    metadata_path = f"{distribution}-{version}.dist-info"
    metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
    metadata += "".join(f"Provides-Extra: {extra}\n" for extra in extras)
    metadata += "".join(f"Requires-Dist: {requirement}\n" for requirement in requirements)
    with zipfile.ZipFile(
        directory / f"{distribution}-{version}-py3-none-any.whl", "w"
    ) as wheel:
        wheel.writestr(f"{metadata_path}/METADATA", metadata)
        wheel.writestr(
            f"{metadata_path}/WHEEL",
            "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        wheel.writestr(f"{metadata_path}/RECORD", "")


def test_stt_install_resolves_nemo_and_adapter_pins_consistently(tmp_path):
    """Take the datasets release that allows the pinned Hub, not one that caps Hub below it."""
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    for name, version in [
        ("fastapi", "0.141.1"),
        ("python-multipart", "0.0.32"),
        ("uvicorn", "0.52.3"),
        ("huggingface-hub", "2.8.0"),
        ("huggingface-hub", "2.9.0"),
    ]:
        _wheel(wheels, name, version, extras=("standard",) if name == "uvicorn" else ())
    _wheel(wheels, "datasets", "5.0.0", ("huggingface-hub>=0.25.0,<2.0",))
    _wheel(wheels, "datasets", "5.2.0", ("huggingface-hub>=1.31.0,<3.0",))
    _wheel(
        wheels,
        "nemo_toolkit",
        "3.1.0",
        ('datasets>=3.2.0; extra == "asr"', "huggingface-hub>=0.24"),
        ("asr",),
    )
    _wheel(wheels, "peft", "0.22.0", ("huggingface-hub>=0.25.0",))
    environment = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True).create(environment)
    source = Path("map/k8s/Dockerfile.field-capture-stt").read_text().replace("\\\n", " ")
    installs = re.findall(r"python -m pip install\s+([^&\n]+)", source)
    installs = [arguments for arguments in installs if "--upgrade" not in arguments]
    assert installs
    assert "python -m pip check" in source
    commands = " && ".join(f"python -m pip install {arguments}" for arguments in installs)
    result = subprocess.run(
        ["bash", "-c", commands + " && python -m pip check"],
        env={
            **os.environ,
            "PATH": f"{environment / 'bin'}:{os.environ['PATH']}",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_NO_INDEX": "1",
            "PIP_FIND_LINKS": str(wheels),
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PIP_NO_CACHE_DIR": "1",
            "PYTHONPATH": "",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    versions = subprocess.check_output(
        [
            str(environment / "bin/python"),
            "-c",
            "import importlib.metadata as m,json; "
            "print(json.dumps({n:m.version(n) for n in "
            "['datasets','huggingface-hub','nemo_toolkit','peft']}))",
        ],
        text=True,
        timeout=10,
    )
    assert json.loads(versions) == {
        "datasets": "5.2.0",
        "huggingface-hub": "2.8.0",
        "nemo_toolkit": "3.1.0",
        "peft": "0.22.0",
    }
