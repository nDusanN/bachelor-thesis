#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
FOREGROUND=false
RESUME=false
RETRY_FAILED=false
AUTO_STOP=false
RUN_ID=""

while (($#)); do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      ;;
    --foreground)
      FOREGROUND=true
      ;;
    --resume)
      RESUME=true
      ;;
    --retry-failed)
      RETRY_FAILED=true
      RESUME=true
      ;;
    --auto-stop)
      AUTO_STOP=true
      ;;
    --run-id)
      shift
      RUN_ID="${1:?--run-id requires a value}"
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
  shift
done

[[ "${RUN_ID}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] ||
  die "--run-id must contain only letters, digits, dot, underscore, or hyphen"
require_workspace_path "${RUNPOD_RUNS_ROOT}"
require_workspace_path "${RUNPOD_STATE_ROOT}"

validate_start() {
  load_runtime_env
  require_clean_tree
  "${RUNPOD_VENV_DIR}/bin/python" "${REPO_ROOT}/scripts/experiment_lock.py" verify
  if "${AUTO_STOP}"; then
    [[ -n "${RUNPOD_API_KEY:-}" ]] ||
      die "--auto-stop requires RUNPOD_API_KEY via environment"
    [[ -n "${RUNPOD_POD_ID:-}" ]] ||
      die "--auto-stop requires RUNPOD_POD_ID via environment"
  fi
  if "${RESUME}"; then
    [[ -d "${RUNPOD_RUNS_ROOT}/${RUN_ID}" ]] ||
      die "resume root does not exist: ${RUNPOD_RUNS_ROOT}/${RUN_ID}"
  else
    [[ ! -e "${RUNPOD_RUNS_ROOT}/${RUN_ID}" ]] ||
      die "new run ID already exists: ${RUNPOD_RUNS_ROOT}/${RUN_ID}"
  fi
}

validate_start

if "${DRY_RUN}"; then
  printf 'Validated frozen lock, clean tree, runtime environment, and run ID %s.\n' \
    "${RUN_ID}"
  for name in primary_matrix stability_subset ablation_context_reduction; do
    optional_args=()
    "${RESUME}" && optional_args+=(--resume)
    "${RETRY_FAILED}" && optional_args+=(--retry-failed)
    printf '%s/cli.py run experiments/configs/%s.yaml --run-dir %s/%s/%s' \
      "${REPO_ROOT}" \
      "${name}" \
      "${RUNPOD_RUNS_ROOT}" \
      "${RUN_ID}" \
      "${name}"
    if ((${#optional_args[@]})); then
      printf ' %s' "${optional_args[@]}"
    fi
    printf '\n'
  done
  exit 0
fi

if ! "${FOREGROUND}"; then
  mkdir -p "${RUNPOD_STATE_ROOT}"
  log_path="${RUNPOD_STATE_ROOT}/overnight.log"
  command=("$0" --foreground --run-id "${RUN_ID}")
  "${RESUME}" && command+=(--resume)
  "${RETRY_FAILED}" && command+=(--retry-failed)
  "${AUTO_STOP}" && command+=(--auto-stop)
  nohup setsid "${command[@]}" >"${log_path}" 2>&1 </dev/null &
  pid=$!
  printf '%s\n' "${pid}" >"${RUNPOD_STATE_ROOT}/overnight.pid"
  sleep 1
  kill -0 "${pid}" 2>/dev/null ||
    die "detached process exited early; inspect ${log_path}"
  printf 'Detached overnight run %s as PID %s\n' "${RUN_ID}" "${pid}"
  printf 'Status: %s/status.sh\n' "${SCRIPT_DIR}"
  printf 'Log: tail -f %s\n' "${log_path}"
  exit 0
fi

run_root="${RUNPOD_RUNS_ROOT}/${RUN_ID}"
mkdir -p "${run_root}/logs" "${RUNPOD_STATE_ROOT}"
python_bin="${RUNPOD_VENV_DIR}/bin/python"
terminal_marker="${RUNPOD_STATE_ROOT}/terminal.json"
running_marker="${RUNPOD_STATE_ROOT}/running.json"

finish() {
  local exit_code=$1
  local status=$2
  local message=$3
  "${python_bin}" "${SCRIPT_DIR}/runtime_state.py" marker \
    --path "${terminal_marker}" \
    --status "${status}" \
    --run-id "${RUN_ID}" \
    --message "${message}"
  "${python_bin}" "${SCRIPT_DIR}/runtime_state.py" marker \
    --path "${run_root}/terminal.json" \
    --status "${status}" \
    --run-id "${RUN_ID}" \
    --message "${message}"
  PYTHONPATH="${REPO_ROOT}" "${python_bin}" - "${run_root}" <<'PY'
import sys
from pathlib import Path

from scripts.runpod.verify_outputs import write_hashes

write_hashes(Path(sys.argv[1]))
PY
  sync
  if "${AUTO_STOP}"; then
    "${SCRIPT_DIR}/stop_pod.sh" --marker "${terminal_marker}" || true
  fi
  return "${exit_code}"
}

on_failure() {
  local exit_code=$?
  trap - EXIT
  finish "${exit_code}" failed "overnight orchestration aborted; inspect overnight.log"
  exit "${exit_code}"
}
trap on_failure EXIT

"${python_bin}" "${SCRIPT_DIR}/runtime_state.py" marker \
  --path "${running_marker}" \
  --status running \
  --run-id "${RUN_ID}" \
  --message "primary, stability, and context-ablation acquisition in progress"

for name in primary_matrix stability_subset ablation_context_reduction; do
  args=(
    "${python_bin}"
    "${REPO_ROOT}/cli.py"
    run
    "${REPO_ROOT}/experiments/configs/${name}.yaml"
    --run-dir
    "${run_root}/${name}"
  )
  "${RESUME}" && args+=(--resume)
  "${RETRY_FAILED}" && args+=(--retry-failed)
  "${args[@]}" 2>&1 | tee -a "${run_root}/logs/${name}.log"
done

verify_status=0
"${python_bin}" "${SCRIPT_DIR}/verify_outputs.py" \
  --runs-root "${run_root}" \
  --write-hashes || verify_status=$?
trap - EXIT
case "${verify_status}" in
  0)
    finish 0 complete "all scheduled tasks completed and output hashes were fsynced"
    ;;
  2)
    finish 2 failed "acquisition completed non-final with preserved task failures"
    ;;
  *)
    finish "${verify_status}" failed "output verification failed"
    ;;
esac
