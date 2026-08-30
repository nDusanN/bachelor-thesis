#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DEADLINE_EPOCH="${1:?usage: $0 DEADLINE_EPOCH}"
[[ "${DEADLINE_EPOCH}" =~ ^[1-9][0-9]*$ ]] ||
  die "deadline must be a positive Unix timestamp"
ack_path="${RUNPOD_STATE_ROOT}/stop-acknowledged.json"
stop_worker="${RUNPOD_STOP_WORKER:-${SCRIPT_DIR}/stop_pod.sh}"
restart_seconds="${RUNPOD_SUPERVISOR_RESTART_SECONDS:-5}"
[[ -x "${stop_worker}" ]] || die "stop worker is not executable: ${stop_worker}"
[[ "${restart_seconds}" =~ ^[0-9]+$ ]] ||
  die "supervisor restart delay must be non-negative"

while [[ ! -f "${ack_path}" ]]; do
  stop_status=0
  "${stop_worker}" \
    --watch \
    --deadline-epoch "${DEADLINE_EPOCH}" || stop_status=$?
  [[ -f "${ack_path}" ]] && exit 0
  log "URGENT: stop worker exited ${stop_status} without acknowledgement; restarting"
  sleep "${restart_seconds}"
done
