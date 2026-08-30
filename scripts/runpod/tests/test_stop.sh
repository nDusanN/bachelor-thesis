#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../../.." && pwd -P)"
RUNPOD_DIR="${REPO_ROOT}/scripts/runpod"
temporary="$(mktemp -d)"
trap 'rm -rf -- "${temporary}"' EXIT
mkdir -p "${temporary}/bin"

cat >"${temporary}/bin/curl" <<'SH'
#!/usr/bin/env bash
set -u
count=0
[[ ! -f "${FAKE_CURL_COUNT}" ]] || count="$(cat "${FAKE_CURL_COUNT}")"
count=$((count + 1))
printf '%s\n' "${count}" >"${FAKE_CURL_COUNT}"
printf '%s\n' "$@" >"${FAKE_CURL_ARGS}.${count}"
cat >"${FAKE_CURL_CONFIG}.${count}"
output=""
while (($#)); do
  if [[ "$1" == "--output" ]]; then
    shift
    output=$1
  fi
  shift
done
: >"${output}"
line="$(sed -n "${count}p" "${FAKE_CURL_SEQUENCE}")"
[[ -n "${line}" ]] || line="$(tail -n 1 "${FAKE_CURL_SEQUENCE}")"
curl_exit="${line%% *}"
http_status="${line#* }"
printf '%s' "${http_status}"
exit "${curl_exit}"
SH
chmod +x "${temporary}/bin/curl"

make_marker() {
  local state_root=$1
  mkdir -p "${state_root}"
  cat >"${state_root}/terminal.json" <<'JSON'
{"schema_version":"runpod-overnight-marker-v1.0.0","run_id":"test","status":"complete","message":"sealed","updated_at":"2026-08-30T20:00:00+00:00"}
JSON
}

run_stop() {
  local state_root=$1
  local sequence=$2
  shift 2
  PATH="${temporary}/bin:${PATH}" \
  FAKE_CURL_ARGS="${state_root}/curl.args" \
  FAKE_CURL_CONFIG="${state_root}/curl.config" \
  FAKE_CURL_COUNT="${state_root}/curl.count" \
  FAKE_CURL_SEQUENCE="${sequence}" \
  RUNPOD_STATE_ROOT="${state_root}" \
  RUNPOD_API_KEY="dummy-test-key" \
  RUNPOD_POD_ID="test-pod" \
  RUNPOD_STOP_RETRY_INITIAL_SECONDS=0 \
  RUNPOD_STOP_RETRY_MAX_SECONDS=0 \
  RUNPOD_STOP_ALERT_AFTER_SECONDS=0 \
    bash "${RUNPOD_DIR}/stop_pod.sh" "$@"
}

transient_state="${temporary}/transient"
make_marker "${transient_state}"
cat >"${temporary}/transient.sequence" <<'EOF'
22 503
6 000
0 200
EOF
run_stop "${transient_state}" "${temporary}/transient.sequence"
[[ "$(cat "${transient_state}/curl.count")" == "3" ]]
test ! -e "${transient_state}/stop-retry.json"
test -f "${transient_state}/stop-acknowledged.json"
! grep -q "dummy-test-key" "${transient_state}/curl.args.1"
grep -q "Authorization: Bearer dummy-test-key" \
  "${transient_state}/curl.config.1"

backoff_state="${temporary}/backoff"
make_marker "${backoff_state}"
printf '22 503\n22 503\n0 200\n' >"${temporary}/backoff.sequence"
mkdir -p "${temporary}/backoff-bin"
ln -s "${temporary}/bin/curl" "${temporary}/backoff-bin/curl"
cat >"${temporary}/backoff-bin/sleep" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$1" >>"${FAKE_SLEEP_ARGS}"
SH
chmod +x "${temporary}/backoff-bin/sleep"
PATH="${temporary}/backoff-bin:${PATH}" \
FAKE_CURL_ARGS="${backoff_state}/curl.args" \
FAKE_CURL_CONFIG="${backoff_state}/curl.config" \
FAKE_CURL_COUNT="${backoff_state}/curl.count" \
FAKE_CURL_SEQUENCE="${temporary}/backoff.sequence" \
FAKE_SLEEP_ARGS="${backoff_state}/sleep.args" \
RUNPOD_STATE_ROOT="${backoff_state}" \
RUNPOD_API_KEY="dummy-test-key" \
RUNPOD_POD_ID="test-pod" \
RUNPOD_STOP_RETRY_INITIAL_SECONDS=0 \
RUNPOD_STOP_RETRY_MAX_SECONDS=60 \
RUNPOD_STOP_ALERT_AFTER_SECONDS=600 \
  bash "${RUNPOD_DIR}/stop_pod.sh"
[[ "$(cat "${backoff_state}/sleep.args")" == $'0\n1' ]]

assert_persistent() {
  local name=$1
  local result=$2
  local expected_log=$3
  local state_root="${temporary}/${name}"
  local sequence="${temporary}/${name}.sequence"
  make_marker "${state_root}"
  printf '%s\n' "${result}" >"${sequence}"
  PATH="${temporary}/bin:${PATH}" \
  FAKE_CURL_ARGS="${state_root}/curl.args" \
  FAKE_CURL_CONFIG="${state_root}/curl.config" \
  FAKE_CURL_COUNT="${state_root}/curl.count" \
  FAKE_CURL_SEQUENCE="${sequence}" \
  RUNPOD_STATE_ROOT="${state_root}" \
  RUNPOD_API_KEY="dummy-test-key" \
  RUNPOD_POD_ID="test-pod" \
  RUNPOD_STOP_RETRY_INITIAL_SECONDS=0 \
  RUNPOD_STOP_RETRY_MAX_SECONDS=0 \
  RUNPOD_STOP_ALERT_AFTER_SECONDS=0 \
    bash "${RUNPOD_DIR}/stop_pod.sh" >"${state_root}/stdout" \
      2>"${state_root}/stderr" &
  local watcher_pid=$!
  for _ in $(seq 1 100); do
    if [[ -f "${state_root}/curl.count" ]] &&
      (( $(cat "${state_root}/curl.count") >= 3 )); then
      break
    fi
    sleep 0.02
  done
  kill -0 "${watcher_pid}"
  test -f "${state_root}/stop-retry.json"
  grep -q "${expected_log}" "${state_root}/stderr"
  kill "${watcher_pid}"
  wait "${watcher_pid}" 2>/dev/null || true
  sleep 0.1
}

assert_persistent persistent-5xx "22 503" "retryable HTTP 503"
assert_persistent persistent-dns "6 000" "could not reach RunPod"
assert_persistent persistent-auth "22 401" "safety loop remains active"

missing_state="${temporary}/missing-marker"
mkdir -p "${missing_state}"
printf '0 200\n' >"${temporary}/missing.sequence"
if run_stop "${missing_state}" "${temporary}/missing.sequence" \
  >"${missing_state}/stdout" 2>"${missing_state}/stderr"; then
  echo "stop unexpectedly ran without a terminal marker" >&2
  exit 1
fi
test ! -e "${missing_state}/curl.count"

deadline_state="${temporary}/deadline"
mkdir -p "${deadline_state}"
printf '0 200\n' >"${temporary}/deadline.sequence"
run_stop "${deadline_state}" "${temporary}/deadline.sequence" \
  --watch --max-seconds 1 --poll-seconds 1
[[ "$(cat "${deadline_state}/curl.count")" == "1" ]]
test -f "${deadline_state}/stop-acknowledged.json"

emergency_state="${temporary}/emergency"
mkdir -p "${emergency_state}"
printf '{"schema_version":"runpod-emergency-stop-v1.0.0"}\n' \
  >"${emergency_state}/stop-request.json"
printf '0 200\n' >"${temporary}/emergency.sequence"
run_stop "${emergency_state}" "${temporary}/emergency.sequence" \
  --watch --max-seconds 60 --poll-seconds 1
[[ "$(cat "${emergency_state}/curl.count")" == "1" ]]
test ! -e "${emergency_state}/stop-request.json"
test -f "${emergency_state}/stop-acknowledged.json"

supervisor_state="${temporary}/supervisor"
mkdir -p "${supervisor_state}"
cat >"${temporary}/fake-stop-worker" <<'SH'
#!/usr/bin/env bash
count=0
[[ ! -f "${RUNPOD_STATE_ROOT}/worker.count" ]] ||
  count="$(cat "${RUNPOD_STATE_ROOT}/worker.count")"
count=$((count + 1))
printf '%s\n' "${count}" >"${RUNPOD_STATE_ROOT}/worker.count"
if ((count == 1)); then
  exit 1
fi
printf '{"schema_version":"runpod-stop-acknowledgement-v1.0.0"}\n' \
  >"${RUNPOD_STATE_ROOT}/stop-acknowledged.json"
SH
chmod +x "${temporary}/fake-stop-worker"
RUNPOD_STATE_ROOT="${supervisor_state}" \
RUNPOD_STOP_WORKER="${temporary}/fake-stop-worker" \
RUNPOD_SUPERVISOR_RESTART_SECONDS=0 \
  bash "${RUNPOD_DIR}/stop_supervisor.sh" "$(($(date +%s) + 60))"
[[ "$(cat "${supervisor_state}/worker.count")" == "2" ]]

printf 'RunPod stop tests passed\n'
