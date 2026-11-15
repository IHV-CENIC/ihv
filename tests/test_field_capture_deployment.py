"""Field Capture manifests, image boundaries, and build-path regressions."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlencode

import pytest
import yaml

from map.field_capture.stt_runtime import CANARY_QWEN_MODEL
from map.scripts.verify_cilogon_callback import (
    CallbackVerificationError,
    verify_cilogon_callback,
)


def test_field_capture_manifest_wires_secrets_and_explicit_migration() -> None:
    """The API and explicit schema Job use verified TLS without startup DDL."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/field-capture.yaml").read_text())
        if document
    ]
    deployment = next(document for document in documents if document["kind"] == "Deployment")
    service = next(document for document in documents if document["kind"] == "Service")
    pod_spec = deployment["spec"]["template"]["spec"]
    migration = yaml.safe_load(Path("map/k8s/field-capture-schema-migration.yaml").read_text())
    migration_pod = migration["spec"]["template"]["spec"]
    migration_container = migration_pod["containers"][0]
    api = pod_spec["containers"][0]

    assert deployment["metadata"]["name"] == "map-field-capture-api"
    assert migration_container["command"] == ["python", "-m", "map.field_capture.migrate"]
    assert migration_container["image"] == "__MAP_FIELD_CAPTURE_IMAGE__"
    assert api["readinessProbe"]["httpGet"]["path"] == "/healthz"
    assert pod_spec["automountServiceAccountToken"] is False
    assert not pod_spec.get("initContainers")
    assert migration["spec"]["backoffLimit"] == 0
    assert migration["spec"]["activeDeadlineSeconds"] == 660
    assert migration_pod["restartPolicy"] == "Never"
    assert migration_pod["automountServiceAccountToken"] is False
    assert (
        migration_pod["volumes"]
        == pod_spec["volumes"]
        == [
            {
                "name": "db-ca",
                "secret": {
                    "secretName": "map-postgis-native-ca",
                    "items": [{"key": "tls.crt", "path": "tls.crt"}],
                },
            }
        ]
    )
    for container in (migration_container, api):
        assert [item["secretRef"]["name"] for item in container["envFrom"]] == [
            "map-field-capture-runtime"
        ]
        env = {item["name"]: item for item in container["env"]}
        assert env["FIELD_CAPTURE_S3_BUCKET"]["value"] == "ihv-cenic"
        assert env["FIELD_CAPTURE_S3_REGION"]["value"] == "us-west-2"
        assert env["FIELD_CAPTURE_S3_ENDPOINT_URL"]["value"] == (
            "https://s3-west.nrp-nautilus.io"
        )
        assert env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis"
        assert env["FIELD_CAPTURE_POSTGRES_PORT"]["value"] == "5432"
        assert env["PGSSLMODE"]["value"] == "verify-full"
        assert env["PGSSLROOTCERT"]["value"] == "/db-ca/tls.crt"
        assert env["PGCONNECT_TIMEOUT"]["value"] == "5"
        assert container["volumeMounts"] == [
            {"name": "db-ca", "mountPath": "/db-ca", "readOnly": True}
        ]
        assert {
            name: item["valueFrom"]["secretKeyRef"]
            for name, item in env.items()
            if "valueFrom" in item
        } == {
            "FIELD_CAPTURE_S3_ACCESS_KEY_ID": {
                "name": "s3-credentials",
                "key": "AWS_ACCESS_KEY_ID",
            },
            "FIELD_CAPTURE_S3_SECRET_ACCESS_KEY": {
                "name": "s3-credentials",
                "key": "AWS_SECRET_ACCESS_KEY",
            },
            "FIELD_CAPTURE_POSTGRES_DATABASE": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_DB",
            },
            "FIELD_CAPTURE_POSTGRES_USER": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_USER",
            },
            "FIELD_CAPTURE_POSTGRES_PASSWORD": {
                "name": "map-postgis-credentials",
                "key": "POSTGRES_PASSWORD",
            },
        }
        assert not {"POSTGRES_HOST", "PGPORT", "S3_BUCKET", "AWS_DEFAULT_REGION"} & set(env)
    assert service["spec"]["selector"] == {"app": "map-field-capture-api"}
    assert {document["kind"] for document in documents} == {"Deployment", "Service"}


def test_better_auth_broker_owns_same_origin_sessions_and_jwks() -> None:
    """Better Auth supports CILogon and local accounts while FastAPI verifies JWTs locally."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/better-auth.yaml").read_text())
        if document
    ]
    deployment = next(document for document in documents if document["kind"] == "Deployment")
    service = next(document for document in documents if document["kind"] == "Service")
    auth = Path("map/better_auth/src/auth_options.js").read_text()
    bootstrap = Path("map/better_auth/src/auth.js").read_text()
    config = Path("map/better_auth/src/config.js").read_text()
    email = Path("map/better_auth/src/email.js").read_text()
    email_url = Path("map/better_auth/src/email_url.js").read_text()
    oauth_callback = Path("map/better_auth/src/oauth_callback.js").read_text()
    server = Path("map/better_auth/src/server.js").read_text()
    migration = Path("map/better_auth/src/migrate.js").read_text()
    issuer_migration = Path("map/better_auth/src/account_issuer_migration.js").read_text()
    dockerfile = Path("map/k8s/Dockerfile.better-auth").read_text()
    package = json.loads(Path("map/better_auth/package.json").read_text())
    verifier = Path("map/field_capture/auth.py").read_text()

    assert deployment["metadata"]["name"] == "map-better-auth"
    assert deployment["spec"]["template"]["spec"]["automountServiceAccountToken"] is False
    assert deployment["spec"]["template"]["spec"]["initContainers"][0]["command"] == [
        "node",
        "src/migrate.js",
    ]
    for container in [
        deployment["spec"]["template"]["spec"]["initContainers"][0],
        deployment["spec"]["template"]["spec"]["containers"][0],
    ]:
        cilogon_secret = next(
            item
            for item in container["env"]
            if item["name"] == "BETTER_AUTH_CILOGON_CLIENT_SECRET"
        )
        assert cilogon_secret["valueFrom"]["secretKeyRef"] == {
            "name": "cilogon-oauth",
            "key": "client-secret",
        }
        assert [item["secretRef"]["name"] for item in container["envFrom"]] == [
            "map-better-auth-runtime",
            "map-better-auth-email",
            "map-postgis-credentials",
        ]
    assert service["spec"]["type"] == "ClusterIP"
    assert 'basePath: "/api/auth"' in auth
    assert 'providerId: "cilogon"' in auth
    assert "emailAndPassword" in auth
    assert "enabled: true" in auth
    assert "minPasswordLength: 8" in auth
    assert "requireEmailVerification: true" in auth
    assert "revokeSessionsOnPasswordReset: true" in auth
    assert "sendResetPassword: sendPasswordResetEmail" in auth
    assert "sendOnSignIn: true" in auth
    assert "sendVerificationEmail," in auth
    assert 'trustedProxies: ["10.0.0.0/8"]' in auth
    assert 'audience: "field-capture-api"' in auth
    assert "BETTER_AUTH_ALLOWED_EMAIL_DOMAINS" in config
    assert "BETTER_AUTH_SMTP_PASSWORD" in config
    assert "BETTER_AUTH_EMAIL_FROM" in config
    assert "must be at least 32 characters" in config
    assert "nodemailer" in package["dependencies"]
    assert 'import { brokerActionUrl } from "./email_url.js"' in email
    assert "repeatedAuthPath" in email_url
    assert "destination.pathname = `${authPath}${destination.pathname}`" in email_url
    assert "verifyTransactionalEmailTransport" in email
    assert 'registeredOAuthCallbackUrl(config.baseURL, "cilogon")' in auth
    assert "coreOAuthCallbackUrl(context.req.url, config.baseURL)" in server
    assert "REGISTERED_CALLBACK_PREFIX" in oauth_callback
    assert "WORKDIR /app" in dockerfile
    assert (
        "FROM node:26.7.0-alpine3.24@"
        "sha256:aadf416b2cdce311a8811ba3f0608a61b77dbf997500e2eafe781b51f6a0b019" in dockerfile
    )
    assert "ARG NPM_VERSION=12.0.2" in dockerfile
    assert 'npm install --global "npm@${NPM_VERSION}"' in dockerfile
    assert "&& npm ci --omit=dev" in dockerfile
    assert 'app.on(["GET", "POST"], "/api/auth/*"' in server
    assert "create schema if not exists auth" in migration
    assert "prepareAccountIssuerMigration(pool)" in migration
    assert "betterAuth(authOptions)" in bootstrap
    assert "getMigrations(authOptions)" in migration
    assert 'from "./auth.js"' not in migration
    assert "drop not null" in issuer_migration
    assert "account_providerId_accountId_uidx" in issuer_migration
    assert "BetterAuthTokenVerifier" in verifier
    assert 'algorithms=["EdDSA"]' in verifier


def _callback_probe_responses(
    authorization_url: str, authorization_html: str
) -> list[MagicMock]:
    """Return context-manager responses for Better Auth and CILogon callback probes."""

    responses = []
    for payload in (
        json.dumps({"url": authorization_url}).encode(),
        authorization_html.encode(),
    ):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = payload
        responses.append(response)
    return responses


def test_cilogon_callback_probe_verifies_better_auth_and_upstream_registration() -> None:
    """The deployment probe derives the redirect from Better Auth before checking CILogon."""

    base_url = "https://map.example.test"
    callback_url = f"{base_url}/api/auth/oauth2/callback/cilogon"
    authorization_url = "https://cilogon.org/authorize?" + urlencode(
        {
            "client_id": "cilogon:/client_id/example",
            "redirect_uri": callback_url,
            "response_type": "code",
        }
    )
    responses = _callback_probe_responses(
        authorization_url,
        "<h4>Select an Identity Provider</h4>",
    )

    with patch(
        "map.scripts.verify_cilogon_callback.urllib.request.urlopen",
        side_effect=responses,
    ) as urlopen:
        assert verify_cilogon_callback(base_url) == callback_url

    request = urlopen.call_args_list[0].args[0]
    assert request.full_url == f"{base_url}/api/auth/sign-in/social"
    assert json.loads(request.data) == {
        "provider": "cilogon",
        "callbackURL": "/field-capture",
        "disableRedirect": True,
        "errorCallbackURL": "/field-capture",
    }
    assert urlopen.call_args_list[1].args == (authorization_url,)


def test_cilogon_callback_probe_reports_unregistered_redirect() -> None:
    """CILogon's HTTP-200 invalid-redirect page remains a deployment failure."""

    base_url = "https://map.example.test"
    callback_url = f"{base_url}/api/auth/oauth2/callback/cilogon"
    authorization_url = "https://cilogon.org/authorize?" + urlencode(
        {
            "client_id": "cilogon:/client_id/example",
            "redirect_uri": callback_url,
        }
    )
    responses = _callback_probe_responses(
        authorization_url,
        "Failed to initialize OIDC flow. The given redirect_uri is not valid for this client.",
    )

    with (
        patch(
            "map.scripts.verify_cilogon_callback.urllib.request.urlopen",
            side_effect=responses,
        ),
        pytest.raises(CallbackVerificationError, match="has not registered"),
    ):
        verify_cilogon_callback(base_url)


def test_stack_deployment_runs_live_cilogon_callback_verification() -> None:
    """A healthy rollout is incomplete until CILogon accepts Better Auth's callback."""

    deploy = Path("map/scripts/deploy_map_stack.sh").read_text()

    assert 'python3 "$repo_root/map/scripts/verify_cilogon_callback.py"' in deploy
    assert '--base-url "${MAP_PUBLIC_URL:-https://map-ihv-cenic.nrp-nautilus.io}"' in deploy
    assert deploy.index("verify_cilogon_callback.py") > deploy.index(
        "map-field-capture-api rollout did not retain requested image digest"
    )


def test_stack_deployment_updates_scaled_to_zero_field_capture_images() -> None:
    """The release path must update dormant workers before Dagster scales them."""

    deploy = Path("map/scripts/deploy_map_stack.sh").read_text()

    assert '"${MAP_FIELD_CAPTURE_STT_IMAGE:?' in deploy
    assert '"${MAP_FIELD_CAPTURE_WORKER_IMAGE:?' in deploy
    assert "map/k8s/field-capture-stt.yaml" in deploy
    assert "MAP_FIELD_CAPTURE_STT_IMAGE must be an immutable image digest" in deploy
    assert "MAP_FIELD_CAPTURE_WORKER_IMAGE must be an immutable image digest" in deploy
    assert "map-field-capture-stt did not retain requested image digest" in deploy
    assert "map-field-capture-media-worker did not retain requested image digest" in deploy


def test_canary_manifest_is_gpu_backed_and_has_no_public_ingress() -> None:
    """The Dagster daemon starts the worker and GPU endpoint from durable queue state."""

    documents = [
        document
        for document in yaml.safe_load_all(Path("map/k8s/field-capture-stt.yaml").read_text())
        if document
    ]
    deployments = [document for document in documents if document["kind"] == "Deployment"]
    deployment = next(
        document
        for document in deployments
        if document["metadata"]["name"] == "map-field-capture-stt"
    )
    worker = next(
        document
        for document in deployments
        if document["metadata"]["name"] == "map-field-capture-media-worker"
    )
    service = next(document for document in documents if document["kind"] == "Service")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    worker_container = worker["spec"]["template"]["spec"]["containers"][0]

    assert {document["kind"] for document in documents} == {
        "Deployment",
        "Service",
    }
    assert deployment["metadata"]["name"] == "map-field-capture-stt"
    assert deployment["spec"]["replicas"] == 0
    assert container["image"] == "__MAP_FIELD_CAPTURE_STT_IMAGE__"
    assert container["resources"]["requests"]["nvidia.com/gpu"] == "1"
    stt_env = {item["name"]: item for item in container["env"]}
    assert stt_env["FIELD_CAPTURE_STT_MODEL"]["value"] == CANARY_QWEN_MODEL
    assert stt_env["NUMBA_DISABLE_JIT"]["value"] == "1"
    assert service["spec"]["type"] == "ClusterIP"
    assert worker["spec"]["replicas"] == 0
    assert worker_container["command"] == ["python", "-m", "map.field_capture.worker"]
    assert [item["secretRef"]["name"] for item in worker_container["envFrom"]] == [
        "map-field-capture-runtime"
    ]
    worker_env = {item["name"]: item for item in worker_container["env"]}
    assert worker_env["FIELD_CAPTURE_S3_BUCKET"]["value"] == "ihv-cenic"
    assert worker_env["FIELD_CAPTURE_POSTGRES_HOST"]["value"] == "map-postgis"
    assert worker_env["FIELD_CAPTURE_S3_ACCESS_KEY_ID"]["valueFrom"]["secretKeyRef"] == {
        "name": "s3-credentials",
        "key": "AWS_ACCESS_KEY_ID",
    }
    assert worker_env["FIELD_CAPTURE_POSTGRES_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
        "name": "map-postgis-credentials",
        "key": "POSTGRES_PASSWORD",
    }
    assert not {"POSTGRES_HOST", "PGPORT", "S3_BUCKET", "AWS_DEFAULT_REGION"} & set(worker_env)
    assert "FIELD_CAPTURE_KEDA_POSTGRES_PASSWORD" not in stt_env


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

    source = Path("k8s/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")

    assert 'WAIT_TIMEOUT="${WAIT_TIMEOUT:-2h}"' in source
    assert '"${root}/k8s/wait_job.sh" "${job_name}" "${K8S_NAMESPACE}"' in source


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
    assert "COPY common/__init__.py common/environment.py /workspace/common/" in dockerfile
    assert "COPY map/postgres_json.py /workspace/map/postgres_json.py" in dockerfile
    assert "COPY map/postgres_runtime.py /workspace/map/postgres_runtime.py" in dockerfile
    assert "COPY storage/s3_client.py /workspace/storage/s3_client.py" in dockerfile
    assert 'app.post("/v1/media/presign"' in media_routes
    assert 'app.post("/v1/media/{media_id}/complete"' in media_routes
    assert 'app.get("/healthz"' in api
    assert "openapi_url=None" in api

    stt_dockerfile = Path("map/k8s/Dockerfile.field-capture-stt").read_text()
    stt_server = Path("map/field_capture/stt_server.py").read_text()
    assert "nemo_toolkit[asr]==3.0.0" in stt_dockerfile
    assert "COPY common/__init__.py common/environment.py /workspace/common/" in stt_dockerfile
    assert "COPY map/postgres_json.py /workspace/map/postgres_json.py" in stt_dockerfile
    assert "COPY map/postgres_runtime.py /workspace/map/postgres_runtime.py" in stt_dockerfile
    assert "COPY storage/s3_client.py /workspace/storage/s3_client.py" in stt_dockerfile
    assert '"/v1/audio/transcriptions"' in stt_server
    assert "response_model=None" in stt_server
    assert "openapi_url=None" in stt_server


def test_field_capture_images_use_kaniko_tar_and_shared_publisher() -> None:
    """Keep native builds on the established Kaniko-to-tar publisher path."""

    builder = Path("k8s/build_runtime_image_in_k8s.sh").read_text(encoding="utf-8")
    assert 'cp "${root}/common/environment.py"' in builder
    assert 'cp "${root}/map/postgres_json.py"' in builder
    assert 'cp "${root}/map/postgres_runtime.py"' in builder
    assert 'cp "${root}/storage/s3_client.py"' in builder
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


def test_upload_cors_preserves_existing_rules_and_requires_signed_headers() -> None:
    """CORS permits one browser origin without granting object access."""
    from map.scripts.configure_field_capture_cors import reconcile_upload_cors

    client = MagicMock()
    existing = {"ID": "public-tiles", "AllowedOrigins": ["*"], "AllowedMethods": ["GET"]}
    client.get_bucket_cors.return_value = {"CORSRules": [existing]}
    reconcile_upload_cors(client, "ihv-cenic", "https://map.example.test")
    rules = client.put_bucket_cors.call_args.kwargs["CORSConfiguration"]["CORSRules"]
    assert rules[0] == existing
    assert rules[1]["AllowedOrigins"] == ["https://map.example.test"]
    assert rules[1]["AllowedMethods"] == ["PUT"]
    assert set(rules[1]["AllowedHeaders"]) == {
        "content-type",
        "x-amz-meta-field-capture-owner",
        "x-amz-meta-field-capture-media",
    }
    client.reset_mock()
    client.get_bucket_cors.return_value = {"CORSRules": rules}
    reconcile_upload_cors(client, "ihv-cenic", "https://map.example.test")
    client.put_bucket_cors.assert_not_called()


@pytest.mark.parametrize("code", ["NoSuchCORSConfiguration", "AccessDenied"])
def test_upload_cors_only_treats_missing_configuration_as_empty(code: str) -> None:
    """Authorization errors must not overwrite a policy the caller cannot read."""
    from botocore.exceptions import ClientError
    from map.scripts.configure_field_capture_cors import reconcile_upload_cors

    client = MagicMock()
    client.get_bucket_cors.side_effect = ClientError(
        {"Error": {"Code": code}}, "GetBucketCors"
    )
    if code == "AccessDenied":
        with pytest.raises(ClientError):
            reconcile_upload_cors(client, "private", "https://map.example.test")
        client.put_bucket_cors.assert_not_called()
    else:
        reconcile_upload_cors(client, "private", "https://map.example.test")
        assert (
            len(client.put_bucket_cors.call_args.kwargs["CORSConfiguration"]["CORSRules"]) == 1
        )
