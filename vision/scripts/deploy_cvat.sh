#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

NAMESPACE="${NAMESPACE:-ihv-cenic}"
RELEASE="${RELEASE:-cvat}"
CHART_VERSION="${CHART_VERSION:-2.84.0}"
CHART_REF="${CHART_REF:-oci://registry-1.docker.io/cvat/cvat}"
CVAT_PUBLIC_HOST="${CVAT_PUBLIC_HOST:-cvat-ihv-cenic.nrp-nautilus.io}"
CVAT_DATABASE_SCRIPTS_IMAGE="${CVAT_DATABASE_SCRIPTS_IMAGE:-gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:5cb177484e4b1c2d1ba28131a43461c4d25f434243b75a6691631350278a5efd}"
# The direct gateway combines SAM3 interactive annotation with parked YOLO26
# detector services. Native function building is intentionally unsupported;
# repository-owned images use the shared in-cluster archive publisher.
CVAT_ENABLE_SAM3_SHIM="${CVAT_ENABLE_SAM3_SHIM:-1}"
CVAT_ENABLE_SERVERLESS_GATEWAY="${CVAT_ENABLE_SERVERLESS_GATEWAY:-1}"
CVAT_ENABLE_YOLO26_SHIMS="${CVAT_ENABLE_YOLO26_SHIMS:-1}"
CVAT_ENABLE_SEMANTIC_LAUNCHER="${CVAT_ENABLE_SEMANTIC_LAUNCHER:-1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
mkdir -p "${YOLO_DIR}/../tmp"
CHART_WORKDIR="$(mktemp -d "${YOLO_DIR}/../tmp/ihv-cvat-chart.XXXXXX")"

cleanup() {
  rm -rf "${CHART_WORKDIR}"
}
trap cleanup EXIT

random_secret() {
  openssl rand -hex 24
}

ensure_secret() {
  local name="$1"
  shift

  if kubectl -n "${NAMESPACE}" get secret "${name}" >/dev/null 2>&1; then
    echo "Secret ${name} already exists"
    return
  fi

  local secret_file="${CHART_WORKDIR}/${name}.env" entry
  : >"${secret_file}"
  for entry in "$@"; do
    if [[ "${entry}" == *=* ]]; then
      printf '%s\n' "${entry}" >>"${secret_file}"
    else
      printf '%s=%s\n' "${entry}" "$(random_secret)" >>"${secret_file}"
    fi
  done
  kubectl -n "${NAMESPACE}" create secret generic "${name}" --from-env-file="${secret_file}"
  rm -f "${secret_file}"
}

kubectl get namespace "${NAMESPACE}" >/dev/null
kubectl -n "${NAMESPACE}" get secret jhub-hub-restart-email >/dev/null

POSTGRES_VALUES_MODE="$(python3 "${YOLO_DIR}/cvat/cvat_postgres_deployment.py" \
  --namespace "${NAMESPACE}" --release "${RELEASE}")"

ensure_secret cvat-postgres-secret \
  database=cvat username=cvat password postgres-password replication-password

ensure_secret cvat-redis-secret \
  password

ensure_secret cvat-kvrocks-secret \
  password

ensure_secret cvat-analytics-secret \
  CLICKHOUSE_DB=cvat CLICKHOUSE_USER=user CLICKHOUSE_PASSWORD \
  CLICKHOUSE_HOST=cvat-clickhouse CLICKHOUSE_PORT=8123

values_args=(-f "${YOLO_DIR}/k8s/cvat-values.yaml")
if [[ "${POSTGRES_VALUES_MODE}" == "regional" ]]; then
  values_args+=(-f "${YOLO_DIR}/k8s/cvat-postgres-regional-source-values.yaml")
fi
# The import-worker liveness window is deliberately re-applied after Helm below. Resolve the
# one field's managed-owner conflict first, then restore the guarded value in this same run.
helm_args=(upgrade --install "${RELEASE}" "${CHART_WORKDIR}/cvat" --namespace "${NAMESPACE}" --server-side=true --force-conflicts)

helm pull "${CHART_REF}" \
  --version "${CHART_VERSION}" \
  --untar \
  --untardir "${CHART_WORKDIR}"

python3 "${YOLO_DIR}/cvat/cvat_backend_storage.py" "${CHART_WORKDIR}/cvat"
script_values="${CHART_WORKDIR}/database-scripts.json"
python3 "${YOLO_DIR}/cvat/cvat_database_scripts.py" "${CHART_WORKDIR}/cvat" \
  "${CVAT_DATABASE_SCRIPTS_IMAGE}" > "${script_values}"
values_args+=(-f "${script_values}")

# The upstream chart always joins the backend image and tag with a colon. This deployment pins
# the complete custom backend reference by digest, so remove that join from every backend
# workload in the temporary chart copy. Keep the exact replacement count as a chart-drift guard.
python3 - "${CHART_WORKDIR}/cvat/templates/cvat_backend" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
old = "{{ .Values.cvat.backend.image }}:{{ .Values.cvat.backend.tag }}"
new = "{{ .Values.cvat.backend.image }}"
replacement_count = 0
for path in root.rglob("*.yml"):
    text = path.read_text()
    replacement_count += text.count(old)
    path.write_text(text.replace(old, new))

if replacement_count != 11:
    raise SystemExit(f"expected 11 CVAT backend image references, found {replacement_count}")
PY

# Keep the public frontend available while replacing its single replica.
# Apply the digest-only image reference here as well.
python3 - "${CHART_WORKDIR}/cvat/templates/cvat_frontend/deployment.yml" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
old = "{{ .Values.cvat.frontend.image }}:{{ .Values.cvat.frontend.tag }}"
new = "{{ .Values.cvat.frontend.image }}"
text = path.read_text()
if text.count(old) != 1:
    raise SystemExit(f"expected one CVAT frontend image reference, found {text.count(old)}")
strategy = "  strategy:\n    type: Recreate\n"
rolling = (
    "  strategy:\n"
    "    type: RollingUpdate\n"
    "    rollingUpdate:\n"
    "      maxSurge: 1\n"
    "      maxUnavailable: 0\n"
)
if text.count(strategy) != 1:
    raise SystemExit("expected one CVAT frontend update strategy")
path.write_text(text.replace(old, new).replace(strategy, rolling))
PY

if [[ "${CVAT_ENABLE_SERVERLESS_GATEWAY}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/cvat-serverless-gateway.yaml"
fi
if [[ "${CVAT_ENABLE_YOLO26_SHIMS}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/cvat-yolo26-shims.yaml"
fi
if [[ "${CVAT_ENABLE_SEMANTIC_LAUNCHER}" == "1" ]]; then
  NAMESPACE="${NAMESPACE}" bash "${SCRIPT_DIR}/deploy_cvat_semantic_launcher.sh"
fi

python3 - "${CHART_WORKDIR}/cvat/templates/cvat_backend/server/deployment.yml" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
lines = path.read_text().splitlines(keepends=True)
patched = []
in_nginx = False
inserted = False
container_indent = ""
resources = [
    "          resources:\n",
    "            requests:\n",
    # The namespace LimitRange requires at least 1m CPU and 5Mi memory for every
    # container. The backend request is correspondingly reduced by that amount
    # in cvat-values.yaml so their Pod total remains exactly 1 CPU and 2 GiB.
    "              cpu: 1m\n",
    "              memory: 5Mi\n",
    "            limits:\n",
    "              cpu: 200m\n",
    # 429,496,730 bytes rounds 0.4 GiB up to the nearest whole byte. Together
    # with the backend's 2 GiB limit this is the requested 1.2x Pod limit.
    "              memory: \"429496730\"\n",
]

for line in lines:
    stripped = line.lstrip()
    indent = line[: len(line) - len(stripped)]
    if in_nginx and stripped.startswith("- name:") and indent == container_indent:
        in_nginx = False
    patched.append(line)
    if stripped == "- name: cvat-nginx\n":
        in_nginx = True
        inserted = False
        container_indent = indent
        continue
    if in_nginx and not inserted and stripped.startswith("imagePullPolicy:"):
        patched.extend(resources)
        inserted = True

if not inserted:
    raise SystemExit("failed to patch cvat-nginx resources")

template = "".join(patched)
nginx_header = f"{container_indent}- name: cvat-nginx\n"
before, _, remaining = template.partition(nginx_header)
nginx, next_container, after = remaining.partition(f"\n{container_indent}- name:")
http_liveness = (
    "          livenessProbe:\n"
    "            httpGet:\n"
    "              path: /api/server/about\n"
    "              port: 8080\n"
)
tcp_liveness = (
    "          livenessProbe:\n"
    "            tcpSocket:\n"
    "              port: 8080\n"
)
if nginx.count(http_liveness) != 1:
    raise SystemExit("Expected one HTTP liveness probe for cvat-nginx.")

# Keep application failures in readiness. Restart nginx when its listener stops.
nginx = nginx.replace(http_liveness, tcp_liveness)
path.write_text(before + nginx_header + nginx + next_container + after)
PY

helm "${helm_args[@]}" "${values_args[@]}"

# The chart shares a short worker liveness probe across all queue types. A
# high-resolution I360 import can consume its full CPU allocation while still
# making progress, so apply the guarded, import-only health window after Helm.
kubectl -n "${NAMESPACE}" patch deployment cvat-backend-worker-import \
  --type=strategic \
  --patch-file "${YOLO_DIR}/k8s/cvat-import-worker-liveness-patch.yaml"

# The import worker's 4-CPU/8-GiB exception is needed only while RQ has queued
# or active imports. The pinned operations image contains the controller.
# Its minute CronJob owns the zero-or-one replica count.
python3 "${YOLO_DIR}/../k8s/runtime/manifest_namespace.py" --namespace "${NAMESPACE}" \
  "${YOLO_DIR}/k8s/cvat-import-worker-autoscaler.yaml" | kubectl -n "${NAMESPACE}" apply -f -

kubectl apply -f "${YOLO_DIR}/k8s/cvat-ingress.yaml"
if [[ "${CVAT_ENABLE_SAM3_SHIM}" == "1" ]]; then
  kubectl apply -f "${YOLO_DIR}/k8s/cvat-sam3-shim.yaml"
fi

kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-postgresql --timeout=10m
if [[ "${POSTGRES_VALUES_MODE}" == "regional" ]]; then
  python3 "${YOLO_DIR}/../k8s/runtime/manifest_namespace.py" --namespace "${NAMESPACE}" \
    "${YOLO_DIR}/k8s/cvat-postgres-tls-health.yaml" | kubectl -n "${NAMESPACE}" apply -f -
fi
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-redis-master --timeout=10m
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-clickhouse-shard0 --timeout=10m
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-kvrocks --timeout=10m
kubectl -n "${NAMESPACE}" rollout status deployment -l app.kubernetes.io/instance=cvat --timeout=10m
# Django's default site is example.com. Allauth uses the active Site when it
# creates invitation and account email links, so keep it aligned with ingress.
kubectl -n "${NAMESPACE}" exec deployment/cvat-backend-server -c cvat-backend -- \
  python3 -c 'import django, sys; django.setup(); from django.contrib.sites.models import Site; Site.objects.update_or_create(pk=1, defaults={"domain": sys.argv[1], "name": "CVAT IHV"})' \
  "${CVAT_PUBLIC_HOST}"
if [[ "${CVAT_ENABLE_SAM3_SHIM}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-sam3-shim --timeout=15m
fi
if [[ "${CVAT_ENABLE_SERVERLESS_GATEWAY}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-serverless-gateway --timeout=10m
fi
if [[ "${CVAT_ENABLE_YOLO26_SHIMS}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-yolo26-sem-shim --timeout=10m
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-yolo26-seg-shim --timeout=10m
fi
if [[ "${CVAT_ENABLE_SEMANTIC_LAUNCHER}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" rollout status deployment/cvat-semantic-launcher --timeout=10m
fi

# The IHV startup hook is baked into cvat-server-ihv. Remove the retired runtime source only
# after every backend Deployment has accepted the replacement image.
kubectl -n "${NAMESPACE}" delete configmap cvat-insv-mime --ignore-not-found

echo "CVAT is deployed at https://cvat-ihv-cenic.nrp-nautilus.io/"
