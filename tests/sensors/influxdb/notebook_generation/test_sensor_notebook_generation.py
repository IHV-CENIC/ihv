"""Protect sensor notebook generation, write failures, and command entrypoints."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from sensors.influxdb.notebook_generation import generate_sensor_notebooks as generator
from sensors.influxdb.notebook_generation import sensor_notebook_documents as documents
from sensors.influxdb.notebook_generation import sensor_export_notebook as exports
from sensors.influxdb.notebook_generation import sensor_csv_analysis_notebook as analysis


@pytest.fixture
def notebook_dir(tmp_path, monkeypatch):
    """Direct notebook writes to a disposable output directory."""
    path = tmp_path / "notebooks"
    monkeypatch.setattr(generator, "NOTEBOOK_DIR", path)
    return path


def test_generate_suite_preserves_serialized_documents(notebook_dir):
    """Write each audited document with its exact JSON spacing and final newline."""
    assert generator.main() == 0
    expected = {
        definition.filename: documents.render_notebook(definition)
        for definition in generator.DEFINITIONS
    }
    expected[exports.EXPORT_FILENAME] = exports.render_export_notebook()
    expected[exports.PRIVATE_EXPORT_FILENAME] = exports.render_private_export_notebook()
    expected[generator.ANALYSIS_FILENAME] = analysis.render_analysis_notebook()
    assert {path.name for path in notebook_dir.iterdir()} == set(expected)
    for filename, document in expected.items():
        assert (notebook_dir / filename).read_bytes() == (
            json.dumps(document, indent=1) + "\n"
        ).encode("utf-8")


def test_unexpected_notebook_rejects_before_replacing_existing_files(notebook_dir):
    """Keep existing notebook bytes when an unexpected filename blocks generation."""
    notebook_dir.mkdir()
    selected = notebook_dir / generator.DEFINITIONS[0].filename
    selected.write_bytes(b"existing notebook")
    unexpected = notebook_dir / "unexpected.ipynb"
    unexpected.write_bytes(b"untracked notebook")
    with pytest.raises(RuntimeError, match="unexpected.ipynb"):
        generator.main()
    assert selected.read_bytes() == b"existing notebook"
    assert unexpected.read_bytes() == b"untracked notebook"
    assert len(list(notebook_dir.iterdir())) == 2


def test_later_write_failure_keeps_earlier_write(notebook_dir, monkeypatch):
    """Propagate a later file error without undoing earlier notebook writes."""
    write = Path.write_text
    second = generator.DEFINITIONS[1].filename

    def fail_second(path, *args, **kwargs):
        """Raise at the second notebook while allowing the first actual file write."""
        if path.name == second:
            raise OSError("injected write failure")
        return write(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_second)
    with pytest.raises(OSError, match="injected write failure"):
        generator.main()
    assert {path.name for path in notebook_dir.iterdir()} == {
        generator.DEFINITIONS[0].filename
    }


@pytest.mark.parametrize("entrypoint", ["module", "filename"])
def test_generator_command_uses_isolated_payload(tmp_path, entrypoint):
    """Generate the exact checked-in suite through either entrypoint outside the repo."""
    directory = tmp_path / "sensors/influxdb/notebook_generation"
    directory.mkdir(parents=True)
    for name in (
        "generate_sensor_notebooks.py",
        "sensor_notebook_documents.py",
        "sensor_csv_analysis_notebook.py",
        "sensor_export_notebook.py",
        "sensor_export_setup_cells.py",
        "sensor_export_execution_cells.py",
        "sensor_export_reference_cells.py",
        "sensor_analysis_setup_cells.py",
        "sensor_analysis_summary_cells.py",
        "sensor_analysis_comparison_cells.py",
        "sensor_analysis_reference_cells.py",
        "sensor_notebook_matric_split.py",
    ):
        (directory / name).write_bytes(
            Path("sensors/influxdb/notebook_generation", name).read_bytes()
        )
    command = (
        ["-m", "sensors.influxdb.notebook_generation.generate_sensor_notebooks"]
        if entrypoint == "module"
        else [str(directory / "generate_sensor_notebooks.py")]
    )
    result = subprocess.run(
        [sys.executable, *command],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": ""},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    output = tmp_path / "notebooks/sensor-notebooks"
    for reference in Path("notebooks/sensor-notebooks").glob("*.ipynb"):
        assert (output / reference.name).read_bytes() == reference.read_bytes()
