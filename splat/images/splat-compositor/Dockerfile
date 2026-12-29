# Compose trained Splat tile exports on CPU with the pinned SplatTransform compositor.
# Build from the repository root. The repository layout under /opt/ihv lets the composition
# module find splat/tools/compose_splats.mjs.
FROM node:26.15.1-alpine3.25@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33

RUN apk add --no-cache python3=3.14.11-r0 py3-numpy=2.5.5-r0 py3-boto3=1.43.91-r0 py3-six=1.17.0-r1
# Alpine boto3 needs a newer s3transfer and an older dateutil than Alpine ships. pip replaces
# them by hash, and pip check stops the build on any other broken requirement.
COPY splat/images/splat-compositor/compositor-requirements.txt /tmp/compositor-requirements.txt
RUN apk add --no-cache --virtual .pip-replace py3-pip=26.2.1-r1 \
    && python3 -m pip install --no-cache-dir --no-deps --require-hashes \
        --break-system-packages --disable-pip-version-check --root-user-action=ignore \
        -r /tmp/compositor-requirements.txt \
    && python3 -m pip check \
    && apk del .pip-replace \
    && rm /tmp/compositor-requirements.txt

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/ihv
WORKDIR /opt/ihv
COPY splat/tools/package.json splat/tools/package-lock.json /opt/ihv/splat/tools/
RUN npm ci --prefix /opt/ihv/splat/tools --omit=dev --ignore-scripts \
    && npm cache clean --force
COPY splat/tools/compose_splats.mjs splat/tools/spz_copy.mjs splat/tools/splat_files.mjs /opt/ihv/splat/tools/
COPY common/io/file_hashes.py /opt/ihv/common/io/
COPY common/s3/__init__.py common/s3/client.py /opt/ihv/common/s3/
COPY ingestion/workflows/splat_ply.py ingestion/workflows/splat_composition.py ingestion/workflows/splat_cohort_composition.py ingestion/workflows/splat_execution_budget.py /opt/ihv/ingestion/workflows/
RUN python3 -c "import ingestion.workflows.splat_cohort_composition" \
    && node --input-type=module -e "await import('/opt/ihv/splat/tools/node_modules/@playcanvas/splat-transform/package.json', {with: {type: 'json'}})" \
    && node --check /opt/ihv/splat/tools/compose_splats.mjs \
    && node --check /opt/ihv/splat/tools/spz_copy.mjs \
    && node --check /opt/ihv/splat/tools/splat_files.mjs

USER node
ENTRYPOINT ["python3", "-m", "ingestion.workflows.splat_cohort_composition"]
