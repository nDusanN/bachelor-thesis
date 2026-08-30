#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../../.." && pwd -P)"
RUNPOD_DIR="${REPO_ROOT}/scripts/runpod"

for script in \
  common.sh \
  bootstrap.sh \
  arm_stop_watcher.sh \
  preflight_and_freeze.sh \
  overnight_run.sh \
  status.sh \
  stop_pod.sh; do
  bash -n "${RUNPOD_DIR}/${script}"
done

bootstrap_output="$(
  OLLAMA_VERSION=0.11.0 \
  OLLAMA_INSTALLER_SHA256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  RUNPOD_IMAGE_REF=runpod/pytorch:pinned \
  RUNPOD_DATACENTER_ID=EU-TEST-1 \
  RUNPOD_NETWORK_VOLUME_ID=volume-test \
  RUNPOD_HOURLY_COST_USD=0.74 \
  bash "${RUNPOD_DIR}/bootstrap.sh" --dry-run
)"
grep -q "No model would be pulled" <<<"${bootstrap_output}"

freeze_output="$(bash "${RUNPOD_DIR}/preflight_and_freeze.sh" --dry-run)"
grep -q "No scored private inference would run" <<<"${freeze_output}"

temporary="$(mktemp -d)"
trap 'rm -rf -- "${temporary}"' EXIT
mkdir -p "${temporary}/bin" "${temporary}/state"
cat >"${temporary}/bin/curl" <<'SH'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$@" >"${FAKE_CURL_ARGS}"
cat >"${FAKE_CURL_STDIN}"
output=""
while (($#)); do
  if [[ "$1" == "--output" ]]; then
    shift
    output=$1
  fi
  shift
done
: >"${output}"
printf '200'
SH
chmod +x "${temporary}/bin/curl"
cat >"${temporary}/state/terminal.json" <<'JSON'
{"schema_version":"runpod-overnight-marker-v1.0.0","run_id":"test","status":"complete","message":"done","updated_at":"2026-08-30T20:00:00+00:00"}
JSON

PATH="${temporary}/bin:${PATH}" \
FAKE_CURL_ARGS="${temporary}/curl.args" \
FAKE_CURL_STDIN="${temporary}/curl.stdin" \
RUNPOD_STATE_ROOT="${temporary}/state" \
RUNPOD_API_KEY="dummy-test-key" \
RUNPOD_POD_ID="test-pod" \
bash "${RUNPOD_DIR}/stop_pod.sh"

! grep -q "dummy-test-key" "${temporary}/curl.args"
grep -q "Authorization: Bearer dummy-test-key" "${temporary}/curl.stdin"
grep -q "https://rest.runpod.io/v1/pods/test-pod/stop" "${temporary}/curl.stdin"
test ! -e "${temporary}/state/API_KEY"

printf 'RunPod shell tests passed\n'
