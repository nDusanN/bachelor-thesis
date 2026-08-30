#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

MAX_SECONDS="${1:-64800}"
[[ "${MAX_SECONDS}" =~ ^[1-9][0-9]*$ ]] || die "max seconds must be positive"
IFS= read -r RUNPOD_API_KEY || die "missing API key on standard input"
IFS= read -r RUNPOD_POD_ID || die "missing pod ID on standard input"
[[ -n "${RUNPOD_API_KEY}" ]] || die "empty API key on standard input"
[[ "${RUNPOD_POD_ID}" =~ ^[A-Za-z0-9_-]+$ ]] || die "invalid pod ID"
export RUNPOD_API_KEY RUNPOD_POD_ID

mkdir -p "${RUNPOD_STATE_ROOT}/logs"
stop_reserve="${RUNPOD_STATE_ROOT}/.stop-request-reserve.json"
if [[ ! -f "${stop_reserve}" ]]; then
  stop_reserve_temporary="${stop_reserve}.tmp.$$"
  printf '%s\n' \
    '{"schema_version":"runpod-emergency-stop-v1.0.0","message":"reserved emergency stop"}' \
    >"${stop_reserve_temporary}"
  chmod 600 "${stop_reserve_temporary}"
  mv "${stop_reserve_temporary}" "${stop_reserve}"
  sync
fi
read -r deadline_epoch remaining_seconds < <(
  python3 "${SCRIPT_DIR}/cost_deadline.py" \
    --path "${RUNPOD_STATE_ROOT}/stop-deadline.epoch" \
    --max-seconds "${MAX_SECONDS}"
)
if [[ -f "${RUNPOD_STATE_ROOT}/terminal.json" ]]; then
  mv "${RUNPOD_STATE_ROOT}/terminal.json" \
    "${RUNPOD_STATE_ROOT}/terminal.$(date -u +%Y%m%dT%H%M%SZ).json"
fi
if [[ -f "${RUNPOD_STATE_ROOT}/stop-acknowledged.json" ]]; then
  mv "${RUNPOD_STATE_ROOT}/stop-acknowledged.json" \
    "${RUNPOD_STATE_ROOT}/stop-acknowledged.$(date -u +%Y%m%dT%H%M%SZ).json"
fi
nohup bash "${SCRIPT_DIR}/stop_supervisor.sh" \
  "${deadline_epoch}" \
  >"${RUNPOD_STATE_ROOT}/logs/stop-watcher.log" 2>&1 </dev/null &
watcher_pid=$!
printf '%s\n' "${watcher_pid}" >"${RUNPOD_STATE_ROOT}/stop-watcher.pid"
sleep 1
if ! kill -0 "${watcher_pid}" 2>/dev/null; then
  [[ -f "${RUNPOD_STATE_ROOT}/stop-acknowledged.json" ]] ||
    die "stop supervisor exited during startup; inspect stop-watcher.log"
fi
log "Armed detached stop watcher; ${remaining_seconds}s remain before the fixed deadline"
