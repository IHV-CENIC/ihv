"""Run the TiTiler reader cases in the pinned TiTiler image with Docker.

The reader needs ``rio_tiler`` and ``titiler``, which only the deployed image has. ``make
test-titiler`` runs this module. It reads the image from ``map/k8s/titiler.yaml`` and runs
``CASES_COMMAND`` in it, with the checkout mounted read-only and no network. The first run
pulls the image. The ``titiler-cases`` CI job runs the same command in the same image, because
a CI Pod has no Docker.
"""

from pathlib import Path
import subprocess

from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = "map/k8s/titiler.yaml"
CASES_COMMAND = ("python", "-W", "error", "-m", "tests.map.tiler.titiler_alpha_cases")


def titiler_image() -> str:
    """Return the pinned image of the ``titiler`` container in the TiTiler Deployment."""
    pod = pod_spec_of(manifest_resource(ROOT / MANIFEST, "Deployment", "map-titiler"))
    (image,) = (
        container["image"] for container in pod["containers"] if container["name"] == "titiler"
    )
    return image


def main() -> int:
    """Run ``CASES_COMMAND`` in the pinned image and return its exit status.

    Returns:
        The exit status of ``docker run``. It is nonzero when Docker cannot run the image or
        when a case fails or skips.
    """
    entrypoint, *arguments = CASES_COMMAND
    return subprocess.run(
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
            entrypoint,
            titiler_image(),
            *arguments,
        ],
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
