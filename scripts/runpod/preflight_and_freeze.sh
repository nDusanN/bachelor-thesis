#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
PULL_MODELS=false
FOREGROUND=false
RETRY_FAILED=false
while (($#)); do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      ;;
    --pull-models)
      PULL_MODELS=true
      ;;
    --foreground)
      FOREGROUND=true
      ;;
    --retry-failed)
      RETRY_FAILED=true
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
  shift
done

if "${DRY_RUN}"; then
  cat <<EOF
Would derive recovery state from the lock, Git, stable smoke directories, and bundle.
Would pull only when the clean lock is still a template:
  qwen2.5-coder:7b
  codellama:7b-instruct
  llama3.1:8b
Would run or resume the public smoke and unscored calibration hardware smoke.
Would finalize all 14 remaining lock fields from observed census/model/runtime facts.
Would recover a frozen-but-uncommitted lock, verify a prior lock commit, run all
online preflights, and atomically republish the exact Git bundle.
With --retry-failed, completed smoke runs stay reused while failed attempts are
archived and retried explicitly.
The real workflow detaches; no scored private inference would run.
EOF
  exit 0
fi

"${PULL_MODELS}" ||
  die "the initial model acquisition requires the explicit --pull-models flag"
load_runtime_env
require_workspace_path "${RUNPOD_STATE_ROOT}"
require_command git
require_command ollama
require_command setsid
require_command awk
require_command df
python_bin="${RUNPOD_VENV_DIR}/bin/python"
[[ -x "${python_bin}" ]] || die "Python environment is missing: ${python_bin}"

freeze_root="${RUNPOD_STATE_ROOT}/freeze"
freeze_dir="${freeze_root}/current"
freeze_log="${freeze_root}/freeze.log"
freeze_pid="${freeze_root}/freeze.pid"
lock_path="${REPO_ROOT}/experiments/experiment-lock-v1.json"
token_census_path="${REPO_ROOT}/data/dataset/token_census/token-census-v1.json"
recovery=(
  "${python_bin}"
  "${SCRIPT_DIR}/freeze_recovery.py"
)
mkdir -p "${freeze_dir}"

if ! "${FOREGROUND}"; then
  if [[ -f "${freeze_pid}" ]]; then
    previous_pid="$(cat "${freeze_pid}")"
    if [[ "${previous_pid}" =~ ^[0-9]+$ ]] &&
      kill -0 "${previous_pid}" 2>/dev/null &&
      ps -p "${previous_pid}" -o command= |
        grep -Fq "preflight_and_freeze.sh"; then
      die "freeze workflow is already running as PID ${previous_pid}"
    fi
  fi
  command=("$0" --foreground --pull-models)
  "${RETRY_FAILED}" && command+=(--retry-failed)
  nohup setsid "${command[@]}" >>"${freeze_log}" 2>&1 </dev/null &
  freeze_process=$!
  printf '%s\n' "${freeze_process}" >"${freeze_pid}"
  sleep 1
  if ! kill -0 "${freeze_process}" 2>/dev/null; then
    freeze_status=0
    wait "${freeze_process}" || freeze_status=$?
    [[ "${freeze_status}" -eq 0 ]] ||
      die "freeze workflow exited during startup; inspect ${freeze_log}"
    printf 'Preflight/freeze completed before detachment check\n'
    exit 0
  fi
  printf 'Detached preflight/freeze as PID %s\n' "${freeze_process}"
  printf 'Status log: tail -f %s\n' "${freeze_log}"
  exit 0
fi

trap 'rm -f -- "${freeze_pid}"' EXIT
cd "${REPO_ROOT}"

run_smoke() {
  local name=$1
  local config=$2
  local run_dir="${freeze_dir}/${name}"
  local mode
  local archived
  local -a mode_args
  mode_args=(
    "${recovery[@]}"
    run-mode
    --run-dir "${run_dir}"
    --repo "${REPO_ROOT}"
  )
  "${RETRY_FAILED}" && mode_args+=(--retry-failed)
  mode="$("${mode_args[@]}")"
  case "${mode}" in
    new)
      "${python_bin}" "${REPO_ROOT}/cli.py" run \
        "${REPO_ROOT}/${config}" \
        --run-dir "${run_dir}"
      ;;
    resume)
      args=(
        "${python_bin}"
        "${REPO_ROOT}/cli.py"
        run
        "${REPO_ROOT}/${config}"
        --run-dir
        "${run_dir}"
        --resume
      )
      "${RETRY_FAILED}" && args+=(--retry-failed)
      "${args[@]}"
      ;;
    complete)
      log "Reusing completed ${name} smoke"
      ;;
    archive-new)
      archived="$(
        "${recovery[@]}" archive-run \
          --run-dir "${run_dir}" \
          --archive-root "${freeze_root}/archived"
      )"
      log "Archived incompatible ${name} smoke at ${archived}"
      "${python_bin}" "${REPO_ROOT}/cli.py" run \
        "${REPO_ROOT}/${config}" \
        --run-dir "${run_dir}"
      ;;
    *)
      die "unsupported smoke recovery mode: ${mode}"
      ;;
  esac
}

validate_smoke_placement() {
  "${python_bin}" - \
    "${freeze_dir}/public-smoke" \
    "${freeze_dir}/calibration-hardware-smoke" <<'PY'
import sys
from pathlib import Path

from src.reviewer.artifacts import RunArtifactStore
from src.reviewer.hardware import validate_hardware_smoke_run

for index, raw_path in enumerate(sys.argv[1:]):
    path = Path(raw_path)
    store = RunArtifactStore(path)
    manifest = store.load_manifest()
    records = store.ordered_records(manifest)
    if len(records) != len(manifest.schedule):
        raise SystemExit(f"{path}: smoke run is incomplete")
    if index == 1:
        validate_hardware_smoke_run(manifest, records)
        continue
    observed_slots = set()
    for record in records:
        if record.status == "excluded":
            continue
        if record.status == "failed":
            raise SystemExit(f"{path}: smoke contains a failed task")
        if record.response is None or record.response.runtime_processor != "gpu":
            raise SystemExit(
                f"{path}: {record.task.task_id} did not verify full GPU placement"
            )
        observed_slots.add(record.task.model_slot)
    if observed_slots != {"model_1", "model_2", "model_3"}:
        raise SystemExit(f"{path}: smoke did not exercise every model slot")
PY
}

phase="$("${recovery[@]}" inspect --repo "${REPO_ROOT}" --lock "${lock_path}")"
if [[ "${phase}" == "template" ]]; then
  "${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" \
    verify --allow-unresolved
  models=(
    qwen2.5-coder:7b
    codellama:7b-instruct
    llama3.1:8b
  )
  models_available=true
  for model in "${models[@]}"; do
    if ! OLLAMA_HOST=http://127.0.0.1:11434 \
      OLLAMA_MODELS="${OLLAMA_MODELS}" \
      ollama show "${model}" >/dev/null 2>&1; then
      models_available=false
    fi
  done
  if [[ ! -f "${freeze_dir}/models-ready" ]] || ! "${models_available}"; then
    for model in "${models[@]}"; do
      log "Pulling explicitly authorized candidate ${model}"
      OLLAMA_HOST=http://127.0.0.1:11434 \
        OLLAMA_MODELS="${OLLAMA_MODELS}" \
        ollama pull "${model}"
    done
    models_ready_temporary="${freeze_dir}/.models-ready.$$"
    printf 'qwen2.5-coder:7b\ncodellama:7b-instruct\nllama3.1:8b\n' \
      >"${models_ready_temporary}"
    mv "${models_ready_temporary}" "${freeze_dir}/models-ready"
    sync
  fi
  workspace_free_kib="$(df -Pk /workspace | awk 'NR==2 {print $4}')"
  ((workspace_free_kib >= 15 * 1024 * 1024)) ||
    die "at least 15 GiB must remain after model acquisition"
  run_smoke public-smoke experiments/configs/smoke.yaml
  run_smoke \
    calibration-hardware-smoke \
    experiments/configs/hardware_benchmark.yaml
  validate_smoke_placement
  if [[ ! -f "${token_census_path}" ]]; then
    "${python_bin}" "${REPO_ROOT}/scripts/token_census.py" \
      --output "${token_census_path}" \
      --progress "${freeze_dir}/token-census-progress.json"
  fi
  "${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" finalize
  phase="$("${recovery[@]}" inspect --repo "${REPO_ROOT}" --lock "${lock_path}")"
fi

case "${phase}" in
  frozen-uncommitted | frozen-committed)
    "${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" verify
    ;;
  *)
    die "freeze recovery reached invalid lock phase: ${phase}"
    ;;
esac

frozen_commit="$(
  "${recovery[@]}" commit-lock \
    --repo "${REPO_ROOT}" \
    --lock "${lock_path}"
)"
census_state="${RUNPOD_STATE_ROOT}/frozen-token-census.json"
census_temporary="${census_state}.tmp"
rm -f -- "${census_temporary}"
cp -- "${token_census_path}" "${census_temporary}"
chmod 0600 "${census_temporary}"
sync
mv -f -- "${census_temporary}" "${census_state}"
sync

for name in primary_matrix stability_subset ablation_context_reduction; do
  "${python_bin}" "${REPO_ROOT}/cli.py" preflight \
    "${REPO_ROOT}/experiments/configs/${name}.yaml" \
    --output "${freeze_dir}/${name}-preflight.json"
done

published_commit="$(
  "${recovery[@]}" publish-bundle \
    --repo "${REPO_ROOT}" \
    --lock "${lock_path}" \
    --bundle "${RUNPOD_STATE_ROOT}/frozen-lock.bundle" \
    --hash "${RUNPOD_STATE_ROOT}/frozen-lock.bundle.sha256" \
    --commit "${RUNPOD_STATE_ROOT}/frozen-lock-commit.txt"
)"
[[ "${published_commit}" == "${frozen_commit}" ]] ||
  die "published bundle commit differs from frozen lock commit"
sync
log "Frozen lock commit: ${frozen_commit}"
log "No scored private inference was started"
