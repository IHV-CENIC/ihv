"""Regression tests for the shared subprocess helper module and its consumers."""

from __future__ import annotations

import base64
import importlib
import json
import os
import subprocess
from pathlib import Path
import zipfile

from ihv.subprocess_helpers import run_text_command


def test_run_text_command_uses_text_capture_defaults(monkeypatch):
    """Forward the shared text-capture defaults into ``subprocess.run``."""
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record subprocess arguments while returning a fixed successful result."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="ok\n", stderr="warn\n")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_text_command(["tool", "arg"], input_text="payload")

    assert result.stdout == "ok\n"
    assert result.stderr == "warn\n"
    assert recorded["args"] == ["tool", "arg"]
    assert recorded["kwargs"] == {
        "check": False,
        "capture_output": True,
        "text": True,
        "input": "payload",
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_run_text_command_honors_check_flag(monkeypatch):
    """Propagate the caller's ``check`` preference into ``subprocess.run``."""
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Capture kwargs for the ``check=True`` path."""
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="done", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_text_command(["tool"], check=True)

    assert recorded["kwargs"] == {
        "check": True,
        "capture_output": True,
        "text": True,
        "input": None,
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_retry_k8s_job_uses_shared_runner(monkeypatch):
    """Route retry-job kubectl calls through the shared subprocess helper."""
    retry_k8s_job = importlib.import_module("retry_k8s_job")
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record kubectl calls while returning minimal fake Job payloads."""
        calls = recorded.setdefault("calls", [])
        if not isinstance(calls, list):
            raise AssertionError("calls record must be a list")
        calls.append((args, kwargs))
        if args[3:6] == ["get", "job", "source-job"]:
            return subprocess.CompletedProcess(args, 0, stdout='{"kind":"Job"}', stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(retry_k8s_job, "run_text_command", fake_run)

    job = retry_k8s_job.load_job("ns", "source-job")
    assert job == {"kind": "Job"}

    retry_k8s_job.create_job("ns", {"metadata": {"name": "new-job"}})

    calls = recorded["calls"]
    assert calls[0][0] == ["kubectl", "-n", "ns", "get", "job", "source-job", "-o", "json"]
    assert calls[0][1] == {"check": True}
    assert calls[1][0] == ["kubectl", "-n", "ns", "create", "-f", "-"]
    assert calls[1][1] == {
        "check": True,
        "input_text": '{"metadata": {"name": "new-job"}}',
    }


def test_kmz_source_uses_shared_runner_and_extracts_placemarks(tmp_path: Path, monkeypatch):
    """Use the shared runner for KMZ discovery while preserving placemark extraction."""
    kmz_source = importlib.import_module("ihv_sorter.kmz_source")
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Return a deterministic S3 listing for the KMZ discovery path."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        payload = {
            "Contents": [
                {"Key": "exports/older.kmz", "LastModified": "2025-01-01T00:00:00Z"},
                {"Key": "exports/newer.kmz", "LastModified": "2025-01-02T00:00:00Z"},
            ]
        }
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(kmz_source, "run_text_command", fake_run)

    assert kmz_source.select_latest_kmz_key("bucket", "exports/", None) == "exports/newer.kmz"
    assert recorded["args"] == [
        "aws",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "bucket",
        "--prefix",
        "exports/",
        "--output",
        "json",
    ]
    assert recorded["kwargs"] == {"check": True}

    kmz_path = tmp_path / "sample.kmz"
    with zipfile.ZipFile(kmz_path, "w") as archive:
        archive.writestr(
            "doc.kml",
            """<?xml version='1.0' encoding='UTF-8'?>
<kml xmlns='http://www.opengis.net/kml/2.2'>
  <Document>
    <Placemark>
      <name>Block A</name>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing>
            <coordinates>
              -122.0,38.0,0 -122.0,38.1,0 -122.1,38.1,0 -122.0,38.0,0
            </coordinates>
          </LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
  </Document>
</kml>
""",
        )

    output_dir = tmp_path / "out"
    output_dir.mkdir()
    assert kmz_source.extract_kmz_placemarks(kmz_path, output_dir) == 1
    assert (output_dir / "Block_A.kml").exists()


def test_check_registry_access_uses_shared_runner(monkeypatch, capsys):
    """Use the shared runner when the registry access helper reads Kubernetes secrets."""
    check_registry_access = importlib.import_module("dev.check_registry_access")
    secret_payload = {
        "data": {
            ".dockerconfigjson": base64.b64encode(
                json.dumps(
                    {"auths": {"gitlab-registry.nrp-nautilus.io": {"password": "token-value"}}}
                ).encode("utf-8")
            ).decode("utf-8")
        }
    }
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Return a deterministic secret payload for the registry access helper."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=json.dumps(secret_payload),
            stderr="",
        )

    monkeypatch.setattr(check_registry_access, "run_text_command", fake_run)
    monkeypatch.setattr(
        check_registry_access,
        "fetch",
        lambda url, token: (
            (
                200,
                json.dumps(
                    {
                        "id": 42,
                        "path_with_namespace": "ihv-cenic/ihv",
                        "container_registry_enabled": True,
                        "container_registry_access_level": "enabled",
                    }
                ),
            )
            if url.endswith("/projects/ihv-cenic%2Fihv")
            else (200, json.dumps([{"path": "repo", "status": "ready", "location": "loc"}]))
        ),
    )

    cfg = check_registry_access.get_secret_config()
    assert cfg["auths"]["gitlab-registry.nrp-nautilus.io"]["password"] == "token-value"
    assert recorded["args"] == [
        "kubectl",
        "-n",
        "ihv-cenic",
        "get",
        "secret",
        "gitlab-registry-push",
        "-o",
        "json",
    ]
    assert recorded["kwargs"] == {"check": True}

    exit_code = check_registry_access.main()
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "PROJECT_STATUS 200" in output
    assert "REPOS_COUNT 1" in output


def test_common_sh_bootstraps_incluster_kubectl_config(tmp_path: Path, monkeypatch):
    """Bootstrap an in-cluster kubeconfig before copying a secret across namespaces."""
    common_sh = Path("/Users/josephording/Downloads/ihv/splat/scripts/common.sh")
    serviceaccount_dir = tmp_path / "serviceaccount"
    serviceaccount_dir.mkdir()
    (serviceaccount_dir / "token").write_text("token-value", encoding="utf-8")
    (serviceaccount_dir / "ca.crt").write_text("ca-value", encoding="utf-8")
    (serviceaccount_dir / "namespace").write_text("source-ns", encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    kubeconfig_state = tmp_path / "kubeconfig.state"
    fake_kubectl = fake_bin / "kubectl"
    fake_kubectl.write_text(
        "#!/usr/bin/env python3\n"
        "from pathlib import Path\n"
        "import os\n"
        "import sys\n"
        "log_path = Path(os.environ['KUBECTL_LOG'])\n"
        "log_path.parent.mkdir(parents=True, exist_ok=True)\n"
        "with log_path.open('a', encoding='utf-8') as handle:\n"
        "    handle.write(' '.join(sys.argv[1:]) + '\\n')\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['config', 'current-context']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    if state.exists() and state.read_text(encoding='utf-8').strip():\n"
        "        print('incluster')\n"
        "        raise SystemExit(0)\n"
        "    raise SystemExit(1)\n"
        "if args[:2] == ['config', 'view']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    if state.exists():\n"
        "        print(state.read_text(encoding='utf-8'), end='')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-cluster']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    state.write_text('cluster: set\\n', encoding='utf-8')\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-credentials']:\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'set-context']:\n"
        "    state = Path(os.environ['KUBECONFIG_STATE'])\n"
        "    state.write_text(\n"
        "        'current-context: incluster\\n  namespace: source-ns\\n',\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "    raise SystemExit(0)\n"
        "if args[:2] == ['config', 'use-context']:\n"
        "    raise SystemExit(0)\n"
        "if len(args) >= 4 and args[0] == '-n' and args[2] == 'get' and args[3] == 'secret':\n"
        "    if args[1] != 'source-ns' or args[4] != 's3-credentials':\n"
        "        raise SystemExit(2)\n"
        "    raise SystemExit(0)\n"
        "if len(args) >= 4 and args[0] == '-n' and args[2] == 'apply' and args[3] == '-f':\n"
        "    if args[1] != 'target-ns':\n"
        "        raise SystemExit(2)\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(2)\n",
        encoding="utf-8",
    )
    fake_kubectl.chmod(0o755)

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECONFIG_STATE": str(kubeconfig_state),
            "KUBERNETES_SERVICEACCOUNT_DIR": str(serviceaccount_dir),
            "KUBERNETES_SERVICE_HOST": "kubernetes.default.svc",
            "KUBERNETES_SERVICE_PORT": "443",
        }
    )

    script = f"""
        set -euo pipefail
        source '{common_sh}'
        namespace="$(current_kubectl_namespace)"
        ensure_secret_in_namespace s3-credentials target-ns "$namespace"
        printf '%s\n' "$namespace"
    """

    proc = subprocess.run(
        ["bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines()[-1] == "source-ns"
    log = kubectl_log.read_text(encoding="utf-8")
    assert "config set-cluster" in log
    assert "-n source-ns get secret s3-credentials" in log
    assert "-n target-ns apply -f -" in log


def test_common_sh_rejects_missing_nerfstudio_permissions(tmp_path: Path, monkeypatch):
    """Emit the permission hint when Nerfstudio submit RBAC is missing."""
    common_sh = Path("/Users/josephording/Downloads/ihv/splat/scripts/common.sh")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_kubectl = fake_bin / "kubectl"
    fake_kubectl.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "if args[:2] == ['auth', 'can-i']:\n"
        "    print('no')\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(0)\n",
        encoding="utf-8",
    )
    fake_kubectl.chmod(0o755)

    env = os.environ.copy()
    env.update({"PATH": f"{fake_bin}:{env.get('PATH', '')}"})

    script = f"""
        set -euo pipefail
        source '{common_sh}'
        ensure_nerfstudio_submit_permissions ihv-cenic
    """

    proc = subprocess.run(
        ["bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 1
    assert "Nerfstudio notebook permissions are missing" in proc.stderr
    assert "kubectl auth can-i get configmaps -n ihv-cenic" in proc.stderr


def test_common_sh_normalizes_s3_prefixes(tmp_path: Path):
    """Normalize leading and trailing slashes in S3-style prefix values."""
    common_sh = Path("/Users/josephording/Downloads/ihv/splat/scripts/common.sh")

    script = f"""
        set -euo pipefail
        source '{common_sh}'
        printf '%s\n' "$(normalize_s3_prefix '/IHV_UPLOAD/input///')"
        printf '%s\n' "$(normalize_s3_prefix 'IHV_UPLOAD/output')"
    """

    proc = subprocess.run(
        ["bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == ["IHV_UPLOAD/input/", "IHV_UPLOAD/output/"]
