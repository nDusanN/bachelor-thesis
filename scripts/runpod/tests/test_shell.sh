#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../../.." && pwd -P)"
RUNPOD_DIR="${REPO_ROOT}/scripts/runpod"

for script in \
  common.sh \
  bootstrap.sh \
  gpu_attest.sh \
  arm_stop_watcher.sh \
  preflight_and_freeze.sh \
  overnight_run.sh \
  status.sh \
  stop_pod.sh \
  stop_supervisor.sh; do
  bash -n "${RUNPOD_DIR}/${script}"
done
bash -n "${SCRIPT_DIR}/test_stop.sh"
bash -n "${SCRIPT_DIR}/test_gpu_attest.sh"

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
grep -q "no scored private inference would run" <<<"${freeze_output}"
retry_freeze_output="$(
  bash "${RUNPOD_DIR}/preflight_and_freeze.sh" --dry-run --retry-failed
)"
grep -q "completed smoke runs stay reused" <<<"${retry_freeze_output}"

bash "${SCRIPT_DIR}/test_stop.sh"
bash "${SCRIPT_DIR}/test_gpu_attest.sh"

printf 'RunPod shell tests passed\n'
