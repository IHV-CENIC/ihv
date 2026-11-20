"""Pin the JupyterHub chart adapter's scope and rejection of chart drift."""

import hashlib
from pathlib import Path

import pytest

from notebooks.scripts.prepare_jupyterhub_chart import SCRIPTS, prepare_chart


IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:" + "f" * 64
DEPLOYMENT = """      volumes:
        - name: config
          configMap:
            name: {{ include "jupyterhub.hub.fullname" . }}
        - name: secret
      {{- with .Values.hub.initContainers }}
      initContainers:
        {{- . | toYaml | nindent 8 }}
      {{- end }}
      containers:
          volumeMounts:
            - mountPath: /usr/local/etc/jupyterhub/jupyterhub_config.py
              subPath: jupyterhub_config.py
              name: config
            - mountPath: /usr/local/etc/jupyterhub/z2jh.py
              subPath: z2jh.py
              name: config
            - mountPath: /usr/local/etc/jupyterhub/config/
              name: config
"""


@pytest.fixture
def chart(tmp_path: Path) -> Path:
    """Make a chart with the upstream deployment seams and two chart files."""
    deployment = tmp_path / "templates/hub/deployment.yaml"
    deployment.parent.mkdir(parents=True)
    deployment.write_text(DEPLOYMENT)
    source = tmp_path / "files/hub"
    source.mkdir(parents=True)
    for script in ("jupyterhub_config", "z2jh"):
        (source / f"{script}.py").write_bytes((SCRIPTS / script).read_bytes())
    return tmp_path


def test_moves_only_the_code_mounts(chart: Path) -> None:
    """Keep settings and user-set init containers available."""
    prepare_chart(chart, IMAGE)
    deployment = (chart / "templates/hub/deployment.yaml").read_text()
    assert deployment.count("              name: chart-scripts") == 2
    assert (
        "mountPath: /usr/local/etc/jupyterhub/config/\n              name: config"
        in deployment
    )
    assert 'has $key (list "jupyterhub_config.py" "z2jh.py")' in deployment
    assert "with .Values.hub.initContainers" in deployment
    assert IMAGE in deployment
    for script in ("jupyterhub_config", "z2jh"):
        assert hashlib.sha256((SCRIPTS / script).read_bytes()).hexdigest() in deployment


def test_refuses_moved_mount_or_changed_script(chart: Path) -> None:
    """Reject an upstream change before editing the deployment."""
    deployment = chart / "templates/hub/deployment.yaml"
    (chart / "files/hub/z2jh.py").write_text("# changed\n")
    with pytest.raises(ValueError, match="JupyterHub chart file changed: z2jh.py"):
        prepare_chart(chart, IMAGE)
    assert deployment.read_text() == DEPLOYMENT


def test_refuses_mutable_image(chart: Path) -> None:
    """Require a pinned digest before enabling image-owned code."""
    with pytest.raises(ValueError, match="digest-pinned operations image"):
        prepare_chart(chart, IMAGE.split("@", maxsplit=1)[0] + ":latest")
