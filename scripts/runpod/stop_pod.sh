#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
WATCH=false
ALLOW_RUNNING=false
MAX_SECONDS=64800
DEADLINE_EPOCH=""
POLL_SECONDS=30
MARKER_PATH="${RUNPOD_TERMINAL_MARKER:-${RUNPOD_STATE_ROOT}/terminal.json}"
RETRY_INITIAL_SECONDS="${RUNPOD_STOP_RETRY_INITIAL_SECONDS:-5}"
RETRY_MAX_SECONDS="${RUNPOD_STOP_RETRY_MAX_SECONDS:-60}"
ALERT_AFTER_SECONDS="${RUNPOD_STOP_ALERT_AFTER_SECONDS:-600}"
RETRY_STATUS_PATH="${RUNPOD_STATE_ROOT}/stop-retry.json"
STOP_REQUEST_PATH="${RUNPOD_STOP_REQUEST:-${RUNPOD_STATE_ROOT}/stop-request.json}"
ACK_PATH="${RUNPOD_STATE_ROOT}/stop-acknowledged.json"

while (($#)); do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      ;;
    --watch)
      WATCH=true
      ;;
    --allow-running)
      ALLOW_RUNNING=true
      ;;
    --max-seconds)
      shift
      MAX_SECONDS="${1:?--max-seconds requires a value}"
      ;;
    --deadline-epoch)
      shift
      DEADLINE_EPOCH="${1:?--deadline-epoch requires a value}"
      ;;
    --poll-seconds)
      shift
      POLL_SECONDS="${1:?--poll-seconds requires a value}"
      ;;
    --marker)
      shift
      MARKER_PATH="${1:?--marker requires a value}"
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
  shift
done

[[ "${MAX_SECONDS}" =~ ^[1-9][0-9]*$ ]] || die "--max-seconds must be positive"
if [[ -n "${DEADLINE_EPOCH}" ]]; then
  [[ "${DEADLINE_EPOCH}" =~ ^[1-9][0-9]*$ ]] ||
    die "--deadline-epoch must be a positive Unix timestamp"
fi
[[ "${POLL_SECONDS}" =~ ^[1-9][0-9]*$ ]] || die "--poll-seconds must be positive"
[[ "${RETRY_INITIAL_SECONDS}" =~ ^[0-9]+$ ]] ||
  die "RUNPOD_STOP_RETRY_INITIAL_SECONDS must be non-negative"
[[ "${RETRY_MAX_SECONDS}" =~ ^[0-9]+$ ]] ||
  die "RUNPOD_STOP_RETRY_MAX_SECONDS must be non-negative"
[[ "${ALERT_AFTER_SECONDS}" =~ ^[0-9]+$ ]] ||
  die "RUNPOD_STOP_ALERT_AFTER_SECONDS must be non-negative"
((RETRY_INITIAL_SECONDS <= RETRY_MAX_SECONDS)) ||
  die "initial stop retry delay cannot exceed its maximum"
[[ -n "${RUNPOD_API_KEY:-}" ]] || die "RUNPOD_API_KEY must be supplied via environment"
[[ "${RUNPOD_POD_ID:-}" =~ ^[A-Za-z0-9_-]+$ ]] ||
  die "RUNPOD_POD_ID must be supplied via environment"

marker_status() {
  [[ -f "${MARKER_PATH}" ]] || return 1
  python3 - "${MARKER_PATH}" <<'PY'
import json
import sys

value = json.load(open(sys.argv[1], encoding="utf-8"))
status = value.get("status")
if status not in {"complete", "failed"}:
    raise SystemExit(1)
print(status)
PY
}

if "${WATCH}"; then
  if [[ -z "${DEADLINE_EPOCH}" ]]; then
    DEADLINE_EPOCH="$(($(date +%s) + MAX_SECONDS))"
  fi
  reason=""
  while true; do
    if [[ -f "${STOP_REQUEST_PATH}" ]]; then
      reason="explicit emergency stop request"
      ALLOW_RUNNING=true
      break
    fi
    if status="$(marker_status 2>/dev/null)"; then
      reason="terminal marker: ${status}"
      break
    fi
    if (($(date +%s) >= DEADLINE_EPOCH)); then
      reason="persisted absolute cost deadline ${DEADLINE_EPOCH}"
      ALLOW_RUNNING=true
      break
    fi
    sleep "${POLL_SECONDS}"
  done
  log "Stop watcher triggered by ${reason}"
fi

if ! "${ALLOW_RUNNING}" && ! status="$(marker_status)"; then
  die "refusing to stop without a complete/failed terminal marker"
fi

if "${DRY_RUN}"; then
  printf 'Would fsync persistent storage and retry the official stop endpoint until acknowledged.\n'
  printf 'No credential would be printed or written to disk; this never terminates the pod.\n'
  exit 0
fi

require_command curl
sync
response_file="$(mktemp)"
curl_error_file="$(mktemp)"
trap 'rm -f -- "${response_file:-}" "${curl_error_file:-}"' EXIT

write_retry_status() {
  local attempt=$1
  local elapsed=$2
  local curl_status=$3
  local http_status=$4
  local temporary_status="${RETRY_STATUS_PATH}.tmp.$$"
  local write_status
  set +e
  mkdir -p "${RUNPOD_STATE_ROOT}"
  printf '%s\n' \
    '{' \
    '  "schema_version": "runpod-stop-retry-v1.0.0",' \
    "  \"attempt\": ${attempt}," \
    "  \"elapsed_seconds\": ${elapsed}," \
    "  \"curl_exit\": ${curl_status}," \
    "  \"http_status\": \"${http_status}\"," \
    "  \"updated_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"" \
    '}' >"${temporary_status}"
  write_status=$?
  if [[ "${write_status}" -eq 0 ]]; then
    chmod 600 "${temporary_status}" &&
      mv "${temporary_status}" "${RETRY_STATUS_PATH}"
    write_status=$?
  fi
  rm -f -- "${temporary_status}"
  set -e
  if [[ "${write_status}" -ne 0 ]]; then
    log "URGENT: could not persist stop retry status; safety retries continue"
  fi
  return 0
}

attempt_stop() {
  local attempt=$1
  local elapsed=$2
  local curl_status
  local http_status

  : >"${response_file}"
  : >"${curl_error_file}"
  set +e
  http_status="$(
    curl --config - \
      --output "${response_file}" \
      --write-out '%{http_code}' \
      2>"${curl_error_file}" <<EOF
request = "POST"
url = "https://rest.runpod.io/v1/pods/${RUNPOD_POD_ID}/stop"
header = "Authorization: Bearer ${RUNPOD_API_KEY}"
fail-with-body
silent
show-error
connect-timeout = 10
max-time = 30
EOF
  )"
  curl_status=$?
  set -e
  [[ "${http_status}" =~ ^[0-9]{3}$ ]] || http_status="000"
  if [[ "${curl_status}" -eq 0 && "${http_status}" == "200" ]]; then
    return 0
  fi

  write_retry_status "${attempt}" "${elapsed}" "${curl_status}" "${http_status}"
  case "${http_status}" in
    400)
      log "Stop attempt ${attempt} rejected the pod ID (HTTP 400); safety loop remains active"
      ;;
    401 | 403)
      log "Stop attempt ${attempt} was unauthorized (HTTP ${http_status}); safety loop remains active"
      ;;
    429 | 5??)
      log "Stop attempt ${attempt} received retryable HTTP ${http_status}; retrying"
      ;;
    000)
      log "Stop attempt ${attempt} could not reach RunPod (curl ${curl_status}); retrying"
      ;;
    *)
      log "Stop attempt ${attempt} failed (curl ${curl_status}, HTTP ${http_status}); retrying"
      ;;
  esac
  if ((elapsed >= ALERT_AFTER_SECONDS)); then
    log "URGENT: RunPod has not acknowledged stop after ${elapsed}s; manual stop is required while retries continue"
  fi
  return 1
}

attempt=0
retry_delay="${RETRY_INITIAL_SECONDS}"
retry_started="${SECONDS}"
until attempt_stop "$((attempt += 1))" "$((SECONDS - retry_started))"; do
  sleep "${retry_delay}"
  if ((retry_delay < RETRY_MAX_SECONDS)); then
    if ((retry_delay == 0)); then
      retry_delay=1
    else
      retry_delay=$((retry_delay * 2))
    fi
    ((retry_delay <= RETRY_MAX_SECONDS)) || retry_delay="${RETRY_MAX_SECONDS}"
  fi
done

ack_temporary="${ACK_PATH}.tmp.$$"
printf '%s\n' \
  '{' \
  '  "schema_version": "runpod-stop-acknowledgement-v1.0.0",' \
  "  \"acknowledged_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"" \
  '}' >"${ack_temporary}"
chmod 600 "${ack_temporary}"
mv "${ack_temporary}" "${ACK_PATH}"
sync
rm -f -- \
  "${response_file}" \
  "${curl_error_file}" \
  "${RETRY_STATUS_PATH}" \
  "${STOP_REQUEST_PATH}"
trap - EXIT
log "RunPod accepted the stop request; /workspace remains retained"
