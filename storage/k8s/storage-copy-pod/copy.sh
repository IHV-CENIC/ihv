#!/bin/sh
# Copy the papers and the index state of the old MCP claim to their new claims. The Pod in
# pod.yaml runs this file.
set -euo pipefail
echo "== old root ==";
ls -la /old || true
echo "== old papers ==";
ls -la /old/papers || true
echo "== old data ==";
ls -la /old/data || true

mkdir -p /new_papers
mkdir -p /new_state

echo "== copying papers ==";
cp -a /old/papers/. /new_papers/

if [ -f /old/data/index_state.json ]; then
  echo "== copying index_state.json ==";
  cp -a /old/data/index_state.json /new_state/index_state.json
else
  echo "WARN: /old/data/index_state.json not found"
fi

echo "== done ==";
echo "new papers file count:"; find /new_papers -type f | wc -l
echo "new_state listing:"; ls -la /new_state || true
