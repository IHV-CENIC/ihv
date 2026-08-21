#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-ihv-cenic}"
RELEASE="${RELEASE:-cvat}"
CHART_VERSION="${CHART_VERSION:-2.73.0}"
CHART_REF="${CHART_REF:-oci://registry-1.docker.io/cvat/cvat}"
# The direct gateway combines SAM3 interactive annotation with parked YOLO26
# detector services. Native Nuclio remains an explicit opt-in because it needs
# cluster-scoped CRDs.
CVAT_ENABLE_NUCLIO="${CVAT_ENABLE_NUCLIO:-0}"
CVAT_ENABLE_SAM3_SHIM="${CVAT_ENABLE_SAM3_SHIM:-1}"
CVAT_ENABLE_SERVERLESS_GATEWAY="${CVAT_ENABLE_SERVERLESS_GATEWAY:-1}"
CVAT_ENABLE_YOLO26_SHIMS="${CVAT_ENABLE_YOLO26_SHIMS:-1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
YOLO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
CHART_WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/ihv-cvat-chart.XXXXXX")"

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

  kubectl -n "${NAMESPACE}" create secret generic "${name}" "$@"
}

kubectl get namespace "${NAMESPACE}" >/dev/null

ensure_secret cvat-postgres-secret \
  --from-literal=database=cvat \
  --from-literal=username=cvat \
  --from-literal=password="$(random_secret)" \
  --from-literal=postgres-password="$(random_secret)" \
  --from-literal=replication-password="$(random_secret)"

ensure_secret cvat-redis-secret \
  --from-literal=password="$(random_secret)"

ensure_secret cvat-kvrocks-secret \
  --from-literal=password="$(random_secret)"

ensure_secret cvat-analytics-secret \
  --from-literal=CLICKHOUSE_DB=cvat \
  --from-literal=CLICKHOUSE_USER=user \
  --from-literal=CLICKHOUSE_PASSWORD="$(random_secret)" \
  --from-literal=CLICKHOUSE_HOST=cvat-clickhouse \
  --from-literal=CLICKHOUSE_PORT=8123

values_args=(-f "${YOLO_DIR}/k8s/cvat-values.yaml")
# The import-worker liveness window is deliberately re-applied after Helm below. Resolve the
# one field's managed-owner conflict first, then restore the guarded value in this same run.
helm_args=(upgrade --install "${RELEASE}" "${CHART_WORKDIR}/cvat" --namespace "${NAMESPACE}" --server-side=true --force-conflicts)
set_args=()

if [[ "${CVAT_ENABLE_NUCLIO}" == "1" ]]; then
  missing_crds=()
  for crd in \
    nuclioapigateways.nuclio.io \
    nucliofunctionevents.nuclio.io \
    nucliofunctions.nuclio.io \
    nuclioprojects.nuclio.io; do
    if ! kubectl get crd "${crd}" >/dev/null 2>&1; then
      missing_crds+=("${crd}")
    fi
  done
  if ((${#missing_crds[@]})); then
    echo "CVAT_ENABLE_NUCLIO=1 requires cluster-admin-installed Nuclio CRDs" >&2
    printf 'Missing CRD: %s\n' "${missing_crds[@]}" >&2
    echo "Ask a cluster admin to run:" >&2
    echo "  yolo/scripts/render_nuclio_crds.sh | kubectl apply -f -" >&2
    exit 1
  fi
  values_args+=(-f "${YOLO_DIR}/k8s/cvat-nuclio-values.yaml")
  set_args+=(--set-string "nuclio.controller.namespace=${NAMESPACE}")
fi

helm pull "${CHART_REF}" \
  --version "${CHART_VERSION}" \
  --untar \
  --untardir "${CHART_WORKDIR}"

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

if [[ "${CVAT_ENABLE_SERVERLESS_GATEWAY}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/cvat-serverless-gateway.yaml"
fi
if [[ "${CVAT_ENABLE_YOLO26_SHIMS}" == "1" ]]; then
  kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/cvat-yolo26-shims.yaml"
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

path.write_text("".join(patched))
PY

helm "${helm_args[@]}" "${values_args[@]}" "${set_args[@]}"

# The chart shares a short worker liveness probe across all queue types. A
# high-resolution I360 import can consume its full CPU allocation while still
# making progress, so apply the guarded, import-only health window after Helm.
kubectl -n "${NAMESPACE}" patch deployment cvat-backend-worker-import \
  --type=strategic \
  --patch-file "${YOLO_DIR}/k8s/cvat-import-worker-liveness-patch.yaml"

# The import worker's 4-CPU/8-GiB exception is needed only while RQ has queued
# or active imports. Package the direct queue-and-active-aware controller as a
# ConfigMap and let its minute CronJob own the zero-or-one replica count.
kubectl -n "${NAMESPACE}" create configmap cvat-import-worker-autoscaler \
  --from-file=autoscaler.py="${YOLO_DIR}/scripts/cvat_import_worker_autoscaler.py" \
  --dry-run=client \
  -o yaml | kubectl -n "${NAMESPACE}" apply -f -
kubectl -n "${NAMESPACE}" apply -f "${YOLO_DIR}/k8s/cvat-import-worker-autoscaler.yaml"

kubectl apply -f "${YOLO_DIR}/k8s/cvat-ingress.yaml"
if [[ "${CVAT_ENABLE_SAM3_SHIM}" == "1" ]]; then
  kubectl apply -f "${YOLO_DIR}/k8s/cvat-sam3-shim.yaml"
fi

kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-postgresql --timeout=10m
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-redis-master --timeout=10m
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-clickhouse-shard0 --timeout=10m
kubectl -n "${NAMESPACE}" rollout status statefulset/cvat-kvrocks --timeout=10m
kubectl -n "${NAMESPACE}" rollout status deployment -l app.kubernetes.io/instance=cvat --timeout=10m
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

# The IHV startup hook is baked into cvat-server-ihv. Remove the retired runtime source only
# after every backend Deployment has accepted the replacement image.
kubectl -n "${NAMESPACE}" delete configmap cvat-insv-mime --ignore-not-found

echo "CVAT is deployed at https://cvat-ihv-cenic.nrp-nautilus.io/"
