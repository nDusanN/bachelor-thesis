#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

MAX_SECONDS="${1:-43200}"
[[ "${MAX_SECONDS}" =~ ^[1-9][0-9]*$ ]] || die "max seconds must be positive"
IFS= read -r RUNPOD_API_KEY || die "missing API key on standard input"
IFS= read -r RUNPOD_POD_ID || die "missing pod ID on standard input"
[[ -n "${RUNPOD_API_KEY}" ]] || die "empty API key on standard input"
[[ "${RUNPOD_POD_ID}" =~ ^[A-Za-z0-9_-]+$ ]] || die "invalid pod ID"
export RUNPOD_API_KEY RUNPOD_POD_ID

mkdir -p "${RUNPOD_STATE_ROOT}/logs"
if [[ -f "${RUNPOD_STATE_ROOT}/terminal.json" ]]; then
  mv "${RUNPOD_STATE_ROOT}/terminal.json" \
    "${RUNPOD_STATE_ROOT}/terminal.$(date -u +%Y%m%dT%H%M%SZ).json"
fi
nohup bash "${SCRIPT_DIR}/stop_pod.sh" \
  --watch \
  --max-seconds "${MAX_SECONDS}" \
  >"${RUNPOD_STATE_ROOT}/logs/stop-watcher.log" 2>&1 </dev/null &
printf '%s\n' "$!" >"${RUNPOD_STATE_ROOT}/stop-watcher.pid"
log "Armed detached stop watcher for ${MAX_SECONDS} seconds"
