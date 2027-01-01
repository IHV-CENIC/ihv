#!/usr/bin/env python3
# Check the Nerfstudio notebook image: its Jupyter package versions and the Hub single-user
# server. The Pod in pod.yaml runs this file.
import sys
import subprocess
from importlib.metadata import version

print("Python:", sys.version)
pkgs = ["jupyterhub", "jupyter_server", "jupyter_client", "notebook", "jupyterlab"]
for p in pkgs:
    try:
        mod = __import__(p.replace("-", "_"))
        print(f"{p}: {getattr(mod, '__version__', 'installed')}")
    except ImportError as e:
        print(f"{p}: MISSING ({e})")
expected_versions = {
    "jupyterhub": "5.5.1",
    "jupyter-server-terminals": "0.5.4",
    "jupyterlab": "4.6.7",
    "notebook": "7.6.6",
    "jupyter-server": "2.21.3",
    "jupyterlab-server": "2.29.0",
    "jupyter-builder": "1.3.0",
    "typing-extensions": "4.16.0",
    "ninja": "1.13.2",
    "pip": "26.3.1",
}
for distribution, expected in expected_versions.items():
    actual = version(distribution)
    print(f"{distribution}: {actual}")
    if actual != expected:
        raise SystemExit(f"{distribution}: expected {expected}, found {actual}")
subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
# Check jupyterhub-singleuser exists
import shutil

print("jupyterhub-singleuser:", shutil.which("jupyterhub-singleuser"))
# Try importing the singleuser app
try:
    from jupyterhub import singleuser

    print("singleuser module: OK")
except Exception as e:
    print(f"singleuser module: ERROR {e}")
