"""Probe the exact comparison runtime before requesting another GPU."""

import importlib
from importlib.metadata import version
import json

for module in ("boto3", "numpy", "PIL", "torch", "transformers"):
    importlib.import_module(module)
    print(json.dumps({"import": module, "status": "passed"}), flush=True)

from transformers import Sam3Model, Sam3Processor

print(json.dumps({"Sam3Model": Sam3Model.__name__, "Sam3Processor": Sam3Processor.__name__, "torch": version("torch"), "transformers": version("transformers"), "status": "cpu_import_preflight_passed"}), flush=True)
