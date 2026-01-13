#!/usr/bin/env bash
set -euo pipefail

CHART_DIR="${1:-./splat/helm/splat-argo}"

if [[ ! -d "$CHART_DIR" ]]; then
  echo "Chart directory not found: $CHART_DIR" >&2
  exit 2
fi

# Guard against an editor/formatter rewriting Helm delimiters into invalid YAML.
if rg -n "\\{ \\{" "$CHART_DIR/templates" >/dev/null 2>&1; then
  echo "Found invalid Helm delimiters ('{ {') under $CHART_DIR/templates" >&2
  rg -n "\\{ \\{" "$CHART_DIR/templates" >&2
  exit 3
fi

echo "Rendering Helm chart: $CHART_DIR"
helm template splat-argo "$CHART_DIR" >/dev/null

echo "OK: helm template succeeded"