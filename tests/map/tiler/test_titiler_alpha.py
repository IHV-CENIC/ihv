"""Run the TiTiler reader cases in the pinned TiTiler image with Docker.

The reader needs ``rio_tiler`` and ``titiler``, which only the deployed image has. This test
reads that image from ``map/k8s/titiler.yaml`` and runs ``titiler_alpha_cases`` in it, with the
checkout mounted read-only and no network. It fails when Docker cannot run the image. The
first run pulls the image.
"""

from pathlib import Path
import re
import subprocess

from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = "map/k8s/titiler.yaml"
CASES = "tests.map.tiler.titiler_alpha_cases"


def titiler_image() -> str:
    """Return the pinned image of the ``titiler`` container in the TiTiler Deployment."""
    pod = pod_spec_of(manifest_resource(MANIFEST, "Deployment", "map-titiler"))
    (image,) = (
        container["image"] for container in pod["containers"] if container["name"] == "titiler"
    )
    return image


def test_titiler_reader_cases_pass_in_the_pinned_image() -> None:
    """Each reader case runs and passes in the deployed image, with no skip."""
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--volume",
            f"{ROOT}:/opt/ihv:ro",
            "--workdir",
            "/opt/ihv",
            "--env",
            "PYTHONDONTWRITEBYTECODE=1",
            "--entrypoint",
            "python",
            titiler_image(),
            "-W",
            "error",
            "-m",
            "unittest",
            CASES,
        ],
        capture_output=True,
        text=True,
        timeout=900,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert re.search(r"^Ran [1-9]\d* tests? in ", output, re.MULTILINE), output
    assert re.search(r"^OK$", output, re.MULTILINE), output
