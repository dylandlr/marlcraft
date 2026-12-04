#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export PATH="$root/runtime/node-v22.22.0-linux-x64/bin:$PATH"
if [[ -z "${OPENROUTER_API_KEY:-}" && -r "$root/.openrouter-key" ]]; then
    chmod 600 -- "$root/.openrouter-key"
    OPENROUTER_API_KEY=$(< "$root/.openrouter-key")
    OPENROUTER_API_KEY=${OPENROUTER_API_KEY%$'\r'}
    export OPENROUTER_API_KEY
fi
exec python3 "$root/run-local.py" "$root/mindcraft" "$@"
