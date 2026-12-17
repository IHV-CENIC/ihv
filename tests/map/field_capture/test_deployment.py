"""Field Capture manifests, image boundaries, and build-path regressions."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlencode

import pytest
import yaml
from map.field_capture.stt.runtime import CANARY_QWEN_MODEL
from map.scripts.map_stack_images import DEPLOYMENTS
from map.scripts.verify_cilogon_callback import (
    CallbackVerificationError,
    verify_cilogon_callback,
)

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned, from_images
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def test_field_capture_manifest_wires_secrets_and_explicit_migration() -> None:
    """The API and explicit schema Job use verified TLS without startup DDL."""

    documents = manifest_documents(Path("map/k8s/field-capture.yaml"))
    deployment = manifest_resource(documents, "Deployment")
    service = manifest_resource(documents, "Service")
    pod_spec = pod_spec_of(deployment)
    migration = yaml.safe_load(Path("map/k8s/field-capture-schema-migration.yaml").read_text())
    migration_pod = pod_spec_of(migration)
    migration_container = migration_pod["containers"][0]
    api = pod_spec["containers"][0]

    assert deployment["metadata"]["name"] == "map-field-capture-api"
    assert migration_container["command"] == ["python", "-m", "map.field_capture.migrate"]
    assert_pinned(api["image"], OUR_REGISTRY + "ihv-map-field-capture")
    assert migration_container["image"] == api["image"]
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

    documents = manifest_documents(Path("map/k8s/better-auth.yaml"))
    deployment = manifest_resource(documents, "Deployment")
    service = manifest_resource(documents, "Service")
    pod = pod_spec_of(deployment)
    images = {item["image"] for item in pod["initContainers"] + pod["containers"]}
    assert len(images) == 1
    assert_pinned(images.pop(), OUR_REGISTRY + "ihv-map-better-auth")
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
    assert pod_spec_of(deployment)["automountServiceAccountToken"] is False
    assert pod_spec_of(deployment)["initContainers"][0]["command"] == [
        "node",
        "src/migrate.js",
    ]
    for container in [
        pod_spec_of(deployment)["initContainers"][0],
        pod_spec_of(deployment)["containers"][0],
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
    ((base, _stage),) = from_images(dockerfile)
    assert_pinned(base, "node", r"26\.\d+\.\d+-alpine3\.\d+")
    assert "COPY dev/install/install_npm.sh /usr/local/src/install_npm.sh" in dockerfile
    assert "RUN npm ci --omit=dev" in dockerfile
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
    verify = deploy.index("-m map.scripts.map_stack_images verify")
    assert (
        deploy.rindex("rollout status") < verify < deploy.index("verify_cilogon_callback.py")
    )


def test_stack_deployment_updates_scaled_to_zero_field_capture_images() -> None:
    """The release path must update dormant workers before Dagster scales them."""

    deploy = Path("map/scripts/deploy_map_stack.sh").read_text()
    verified = {(item.manifest, item.workload) for item in DEPLOYMENTS}

    assert "map/k8s/field-capture-stt.yaml" in deploy
    assert 'apply -f "$repo_root/$field_capture_stt_manifest"' in deploy
    assert ("map/k8s/field-capture-stt.yaml", "map-field-capture-stt") in verified
    assert ("map/k8s/field-capture-stt.yaml", "map-field-capture-media-worker") in verified


def test_canary_manifest_is_gpu_backed_and_has_no_public_ingress() -> None:
    """The Dagster daemon starts the worker and GPU endpoint from durable queue state."""

    documents = manifest_documents(Path("map/k8s/field-capture-stt.yaml"))
    deployment = manifest_resource(documents, "Deployment", "map-field-capture-stt")
    worker = manifest_resource(documents, "Deployment", "map-field-capture-media-worker")
    service = manifest_resource(documents, "Service")
    container = pod_spec_of(deployment)["containers"][0]
    worker_container = pod_spec_of(worker)["containers"][0]

    assert {document["kind"] for document in documents} == {
        "Deployment",
        "Service",
    }
    assert deployment["metadata"]["name"] == "map-field-capture-stt"
    assert deployment["spec"]["replicas"] == 0
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-map-field-capture-stt")
    api = manifest_resource(
        manifest_documents(Path("map/k8s/field-capture.yaml")), "Deployment"
    )
    assert worker_container["image"] == pod_spec_of(api)["containers"][0]["image"]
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
