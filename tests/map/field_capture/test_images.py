"""Field Capture image dependencies, exports and shared publishing contracts."""

from pathlib import Path

from tests.support.image_pin_support import assert_pinned, from_images
from tests.support.python_pin_support import pip_packages

STT_DOCKERFILE = "map/k8s/Dockerfile.field-capture-stt"


def test_canary_image_installs_only_the_required_nemo_asr_extra() -> None:
    """Avoid NeMo TTS dependencies that need a compiler in the runtime image."""

    dockerfile = Path(STT_DOCKERFILE).read_text(encoding="utf-8")
    packages = pip_packages(STT_DOCKERFILE)

    assert len(from_images(dockerfile)) == 1
    assert_pinned(
        from_images(dockerfile)[0][0],
        "pytorch/pytorch",
        r"\d+\.\d+\.\d+-cuda[\d.]+-cudnn\d+-runtime",
    )
    assert {"huggingface-hub", "peft", "setuptools"} <= packages.keys()
    assert packages["nemo-toolkit"].startswith("nemo_toolkit[asr]==")
    assert "git+https://github.com/NVIDIA/NeMo.git" not in dockerfile
    assert "python3 -m venv /opt/venv" in dockerfile
    assert "--system-site-packages" not in dockerfile
    assert "global_site=/usr/local/lib/python3.12/dist-packages" in dockerfile
    assert "for pattern in cuda 'cuda_*' nvidia 'nvidia_*' torch 'torch-*'" in dockerfile
    assert "spin" not in dockerfile.lower()
    assert "python -m pip check" in dockerfile
    assert "      git \\" not in dockerfile
    assert "nemo_toolkit[asr,tts]" not in dockerfile


def test_field_capture_image_builder_allows_large_gpu_archives_to_publish() -> None:
    """Keep the wrapper alive beyond the generic Job wait for CUDA image exports."""

    source = Path("k8s/images/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")

    assert 'WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}" k8s_image_build_publish' in source


def test_field_capture_image_has_only_its_runtime_dependencies() -> None:
    """The independently deployable image contains the API's runtime contracts."""

    dockerfile = Path("map/k8s/Dockerfile.field-capture").read_text()
    api = Path("map/field_capture/api/app.py").read_text()
    media_routes = Path("map/field_capture/api/authenticated_media_routes.py").read_text()

    packages = pip_packages("map/k8s/Dockerfile.field-capture")
    assert {"fastapi", "psycopg2-binary", "boto3", "requests"} <= packages.keys()
    assert packages["pyjwt"].startswith("PyJWT[crypto]")
    assert packages["uvicorn"].startswith("uvicorn[standard]")
    assert (
        "COPY common/config/environment.py /workspace/common/config/environment.py"
        in dockerfile
    )
    assert (
        "COPY common/postgres/json_adapter.py /workspace/common/postgres/json_adapter.py"
        in dockerfile
    )
    assert (
        "COPY common/postgres/runtime.py /workspace/common/postgres/runtime.py" in dockerfile
    )
    assert "COPY common/s3/client.py /workspace/common/s3/client.py" in dockerfile
    assert 'app.post("/v1/media/presign"' in media_routes
    assert 'app.post("/v1/media/{media_id}/complete"' in media_routes
    assert 'app.get("/healthz"' in api
    assert "openapi_url=None" in api

    stt_dockerfile = Path(STT_DOCKERFILE).read_text()
    stt_server = Path("map/field_capture/stt/server.py").read_text()
    assert "nemo-toolkit" in pip_packages(STT_DOCKERFILE)
    assert (
        "COPY common/config/environment.py /workspace/common/config/environment.py"
        in stt_dockerfile
    )
    assert (
        "COPY common/postgres/json_adapter.py /workspace/common/postgres/json_adapter.py"
        in stt_dockerfile
    )
    assert (
        "COPY common/postgres/runtime.py /workspace/common/postgres/runtime.py"
        in stt_dockerfile
    )
    assert "COPY common/s3/client.py /workspace/common/s3/client.py" in stt_dockerfile
    assert '"/v1/audio/transcriptions"' in stt_server
    assert "response_model=None" in stt_server
    assert "openapi_url=None" in stt_server


def test_field_capture_images_use_the_shared_kaniko_push() -> None:
    """Keep native builds on the shared template, where Kaniko pushes the image itself."""

    builder = Path("k8s/images/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")
    sources = Path("map/k8s/field-capture-sources.list").read_text(encoding="utf-8")
    assert {
        "common/config/environment.py",
        "common/postgres/json_adapter.py",
        "common/postgres/runtime.py",
        "common/s3/client.py",
    } <= set(sources.splitlines())
    assert 'k8s_image_build_publish "${root}"' in builder
    template = Path("splat/k8s/jobs/build-train-image.job.yaml").read_text(encoding="utf-8")
    renderer = Path("k8s/jobs/manifest_rendering.sh").read_text(encoding="utf-8")

    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in builder
    assert "--skip-push-permission-check" not in builder
    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in renderer
    assert "PUSH_CONTAINER_BLOCK" not in renderer
    assert 'rm -rf "${context}/map/better_auth/node_modules"' in builder
    assert "--tarPath" not in template
    assert "--no-push" not in template
    assert "image-publish" not in template
    assert "- --destination=__DESTINATION_IMAGE__" in template
