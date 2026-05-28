#!/usr/bin/env bash
set -euo pipefail

# Validate the experimental splat Argo Helm chart renders cleanly.
#
# Usage:
#   splat/_wip/validate_helm_splat_argo.sh [chart-dir]
#
# This lightweight helper catches one recurring template corruption mode before invoking Helm:
# formatters or manual edits that rewrite `{{` delimiters into `{ {`, which produces invalid
# YAML long before the Argo chart can be applied.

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
