#!/usr/bin/env bash
set -euo pipefail

# load_yaml_env imports one YAML mapping into the current shell environment.
# Usage:
#   load_yaml_env <config_path> [override]
# Args:
#   $1: YAML config path.
#   $2: Optional override flag; set to 1 to let YAML replace existing shell exports.
#
# Expected schemas:
# - a top-level `env:` mapping (preferred for scene manifests), or
# - a flat top-level mapping (used by smaller helper configs).
#
# The helper stays shell-first: the embedded Python only normalizes YAML into safe
# `export KEY=value` lines, then the caller's shell decides whether to preserve or override any
# existing environment values.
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
        return 1
    fi

    local helper_dir repo_root python_bin
    helper_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    repo_root="$(cd "${helper_dir}/../.." && pwd)"
    python_bin="${PYTHON_BIN:-${PYTHON:-}}"
    if [[ -z "${python_bin}" ]]; then
        if [[ -x "${repo_root}/.venv/bin/python" ]]; then
            python_bin="${repo_root}/.venv/bin/python"
        else
            python_bin="python3"
        fi
    fi
    if ! command -v "${python_bin}" >/dev/null 2>&1; then
        echo "Missing Python interpreter (${python_bin}); cannot load YAML config." >&2
        return 2
    fi

    local exports
    exports="$(${python_bin} - "${config_path}" "${override}" <<'PY'
import json
import os
import shlex
import sys
import yaml

path = sys.argv[1]
override = sys.argv[2] == "1"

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
        # Preserve an existing non-empty shell export unless the caller explicitly asked YAML to
        # win. This lets operators override scene defaults from the command line for one run.
        continue
    lines.append(f"export {key}={shlex.quote(value)}")

print("\n".join(lines))
PY
)"

    if [[ -n "${exports}" ]]; then
        # The Python helper emits fully shell-quoted export statements, so one eval cleanly imports
        # the selected YAML values into the current shell context.
        eval "${exports}"
    fi
}

# load_yaml_env_if_present loads one YAML config when it exists, otherwise emits a warning.
# Args:
#   $1: YAML config path
#   $2: Optional override flag; set to 1 to let YAML replace existing shell exports.
#   $3: Optional config label used in the warning message.
load_yaml_env_if_present() {
    local config_path="$1"
    local override="${2:-0}"
    local config_label="${3:-config}"

    if [[ -z "${config_path}" ]]; then
        return 0
    fi
    if [[ -f "${config_path}" ]]; then
        load_yaml_env "${config_path}" "${override}"
    else
        echo "WARN: ${config_label} config not found at ${config_path}" >&2
    fi
}
