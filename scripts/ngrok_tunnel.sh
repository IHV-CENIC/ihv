#!/usr/bin/env sh
set -eu

PORT="${1:-9291}"

if ! command -v ngrok >/dev/null 2>&1; then
  echo "ngrok is not installed or not on PATH." >&2
  echo "Install it from https://ngrok.com/download (or via your package manager)." >&2
  exit 1
fi

echo "Starting ngrok tunnel to localhost:${PORT} ..."
echo "When ngrok prints a URL, use: https://<domain>/sse"

ngrok http "127.0.0.1:${PORT}"
