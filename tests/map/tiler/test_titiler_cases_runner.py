"""Check how the TiTiler reader cases run outside pytest."""

import textwrap
from types import ModuleType

import pytest

from tests.map.tiler.run_titiler_cases import titiler_image
from tests.map.tiler.titiler_alpha_cases import run_cases


@pytest.mark.parametrize(
    ("body", "status"),
    (
        ("def test_reads(self):\n    pass", 0),
        ("@unittest.skip('no reader')\ndef test_reads(self):\n    pass", 1),
        ("def test_reads(self):\n    self.fail('bad tile')", 1),
        ("def helper(self):\n    pass", 1),
    ),
    ids=("pass", "skip", "failure", "no-cases"),
)
def test_a_skip_a_failure_or_no_cases_fail_the_run(
    capsys: pytest.CaptureFixture[str],
    body: str,
    status: int,
) -> None:
    """Pass only when at least one case ran and each case passed without a skip."""
    module = ModuleType("synthetic_reader_cases")
    source = "import unittest\n\n\nclass ReaderCases(unittest.TestCase):\n"
    exec(source + textwrap.indent(body, "    ") + "\n", module.__dict__)

    assert run_cases(module) == status
    capsys.readouterr()


def test_the_cases_use_the_deployed_titiler_image() -> None:
    """Read one digest-pinned TiTiler image from the Deployment."""
    assert titiler_image().startswith("ghcr.io/developmentseed/titiler:")
    assert "@sha256:" in titiler_image()
