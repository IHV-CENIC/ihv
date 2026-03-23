#!/usr/bin/env bash
set -euo pipefail

# load_yaml_env <config_path> [override]
# Read a YAML config file and export its values as environment variables.
#
# Expected schemas:
# - a top-level `env:` mapping (preferred for scene manifests), or
# - a flat top-level mapping (used by smaller helper configs).
#
# Behavior:
# - empty/null values are skipped so shell defaults can still apply
# - lists/dicts are serialized to JSON strings
# - if override=1, YAML values replace already-exported environment variables
load_yaml_env() {
	local config_path="$1"
	local override="${2:-0}"

	if [[ -z "${config_path}" ]]; then
		return 0
	fi
	if [[ ! -f "${config_path}" ]]; then
		echo "Config file not found: ${config_path}" >&2
		return 2
	fi

	local python_bin="${PYTHON_BIN:-python3}"
	if ! command -v "${python_bin}" >/dev/null 2>&1; then
		echo "Missing python3; cannot load YAML config." >&2
		return 2
	fi

	local exports
	exports="$("${python_bin}" - "${config_path}" "${override}" <<'PY'
import json
import os
import shlex
import sys

path = sys.argv[1]
override = sys.argv[2] == "1"

try:
    import yaml
except Exception as exc:
    raise SystemExit("Missing PyYAML. Install with: pip install pyyaml") from exc

with open(path, "r", encoding="utf-8") as f:
    data = yaml.safe_load(f) or {}

env = data.get("env", data) if isinstance(data, dict) else data
if not isinstance(env, dict):
    raise SystemExit("Config must be a mapping or contain top-level 'env' mapping.")

lines = []
for key, value in env.items():
    if not isinstance(key, str):
        continue
    if value is None:
        continue
    if isinstance(value, bool):
        value = "1" if value else "0"
    elif isinstance(value, (dict, list)):
        value = json.dumps(value)
    else:
        value = str(value)

    if value == "":
        # Treat empty as unset to preserve script defaults.
        continue
    if not override and os.environ.get(key):
        continue
    lines.append(f"export {key}={shlex.quote(value)}")

print("\n".join(lines))
PY
)"

	if [[ -n "${exports}" ]]; then
		eval "${exports}"
	fi
}
