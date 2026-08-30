#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
WATCH=false
ALLOW_RUNNING=false
MAX_SECONDS=43200
POLL_SECONDS=30
MARKER_PATH="${RUNPOD_TERMINAL_MARKER:-${RUNPOD_STATE_ROOT}/terminal.json}"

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
[[ "${POLL_SECONDS}" =~ ^[1-9][0-9]*$ ]] || die "--poll-seconds must be positive"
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
  started="${SECONDS}"
  reason=""
  while true; do
    if status="$(marker_status 2>/dev/null)"; then
      reason="terminal marker: ${status}"
      break
    fi
    if ((SECONDS - started >= MAX_SECONDS)); then
      reason="absolute ${MAX_SECONDS}-second cost deadline"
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
  printf 'Would fsync persistent storage and POST the official stop endpoint for pod %s.\n' \
    "${RUNPOD_POD_ID}"
  printf 'No credential would be printed or written to disk; this never terminates the pod.\n'
  exit 0
fi

require_command curl
sync
response_file="$(mktemp)"
trap 'rm -f -- "${response_file:-}"' EXIT
http_status="$(
  curl --config - \
    --output "${response_file}" \
    --write-out '%{http_code}' <<EOF
request = "POST"
url = "https://rest.runpod.io/v1/pods/${RUNPOD_POD_ID}/stop"
header = "Authorization: Bearer ${RUNPOD_API_KEY}"
fail-with-body
silent
show-error
max-time = 30
retry = 3
retry-all-errors
EOF
)" || die "RunPod stop request failed"
[[ "${http_status}" == "200" ]] ||
  die "RunPod stop request returned HTTP ${http_status}"
rm -f -- "${response_file}"
trap - EXIT
log "RunPod accepted the stop request; /workspace remains retained"
