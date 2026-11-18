"""Field Capture image dependencies, exports and shared publishing contracts."""

from pathlib import Path


def test_canary_image_installs_only_the_required_nemo_asr_extra() -> None:
    """Avoid NeMo TTS dependencies that need a compiler in the runtime image."""

    dockerfile = Path("map/k8s/Dockerfile.field-capture-stt").read_text(encoding="utf-8")

    assert "pytorch/pytorch:2.13.0-cuda12.6-cudnn9-runtime@sha256:" in dockerfile
    assert '"huggingface-hub==1.28.0"' in dockerfile
    assert '"nemo_toolkit[asr]==3.0.0"' in dockerfile
    assert '"peft==0.20.0"' in dockerfile
    assert "git+https://github.com/NVIDIA/NeMo.git" not in dockerfile
    assert "python3 -m venv /opt/venv" in dockerfile
    assert "--system-site-packages" not in dockerfile
    assert "setuptools==84.0.0" in dockerfile
    assert "global_site=/usr/local/lib/python3.12/dist-packages" in dockerfile
    assert "for pattern in cuda 'cuda_*' nvidia 'nvidia_*' torch 'torch-*'" in dockerfile
    assert "spin" not in dockerfile.lower()
    assert "python -m pip check" in dockerfile
    assert "      git \\" not in dockerfile
    assert "nemo_toolkit[asr,tts]" not in dockerfile


def test_field_capture_image_builder_allows_large_gpu_archives_to_publish() -> None:
    """Keep the wrapper alive beyond the generic Job wait for CUDA image exports."""

    source = Path("k8s/images/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")

    assert 'WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}"' in source
    assert '"${root}/k8s/jobs/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"' in source


def test_field_capture_image_has_only_its_runtime_dependencies() -> None:
    """The independently deployable image contains the API's runtime contracts."""

    dockerfile = Path("map/k8s/Dockerfile.field-capture").read_text()
    api = Path("map/field_capture/api.py").read_text()
    media_routes = Path("map/field_capture/api_authenticated_media_routes.py").read_text()

    assert '"fastapi>=0.141.1,<1"' in dockerfile
    assert '"PyJWT[crypto]>=2.13.0,<3"' in dockerfile
    assert '"psycopg2-binary>=2.9.12,<3"' in dockerfile
    assert '"boto3>=1.43.74,<2"' in dockerfile
    assert '"requests>=2.34.2,<3"' in dockerfile
    assert '"uvicorn[standard]>=0.52.3,<1"' in dockerfile
    assert (
        "COPY common/config/environment.py /workspace/common/config/environment.py"
        in dockerfile
    )
    assert (
        "COPY map/postgres/postgres_json.py /workspace/map/postgres/postgres_json.py"
        in dockerfile
    )
    assert (
        "COPY map/postgres/postgres_runtime.py /workspace/map/postgres/postgres_runtime.py"
        in dockerfile
    )
    assert "COPY storage/s3/s3_client.py /workspace/storage/s3/s3_client.py" in dockerfile
    assert 'app.post("/v1/media/presign"' in media_routes
    assert 'app.post("/v1/media/{media_id}/complete"' in media_routes
    assert 'app.get("/healthz"' in api
    assert "openapi_url=None" in api

    stt_dockerfile = Path("map/k8s/Dockerfile.field-capture-stt").read_text()
    stt_server = Path("map/field_capture/stt_server.py").read_text()
    assert "nemo_toolkit[asr]==3.0.0" in stt_dockerfile
    assert (
        "COPY common/config/environment.py /workspace/common/config/environment.py"
        in stt_dockerfile
    )
    assert (
        "COPY map/postgres/postgres_json.py /workspace/map/postgres/postgres_json.py"
        in stt_dockerfile
    )
    assert (
        "COPY map/postgres/postgres_runtime.py /workspace/map/postgres/postgres_runtime.py"
        in stt_dockerfile
    )
    assert "COPY storage/s3/s3_client.py /workspace/storage/s3/s3_client.py" in stt_dockerfile
    assert '"/v1/audio/transcriptions"' in stt_server
    assert "response_model=None" in stt_server
    assert "openapi_url=None" in stt_server


def test_field_capture_images_use_kaniko_tar_and_shared_publisher() -> None:
    """Keep native builds on the established Kaniko-to-tar publisher path."""

    builder = Path("k8s/images/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/envi'
        'ronment.py"'
    ) in builder
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postg'
        'res_json.py"'
    ) in builder
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "map/postgres/postg'
        'res_runtime.py"'
    ) in builder
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "storage/s3/s3_client.py"'
        in builder
    )
    assert 'IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}"' in builder
    template = Path("splat/k8s/jobs/build-train-image.job.yaml").read_text(encoding="utf-8")
    renderer = Path("splat/scripts/manifest_rendering.sh").read_text(encoding="utf-8")

    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in builder
    assert "--skip-push-permission-check" not in builder
    assert "KANIKO_OUTPUT_ARGS_BLOCK" not in renderer
    assert "PUSH_CONTAINER_BLOCK" not in renderer
    assert '"${tmpdir}/context/map/better_auth/node_modules"' in builder
    assert "- --tarPath=/workspace/image.tar" in template
    assert "- --no-push" in template
    assert "name: image-publish" in template
    assert 'command: ["/usr/local/bin/publish-image-archive"]' in template
    assert "value: /workspace/image.tar" in template
    assert "skopeo copy" not in template
