#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
PULL_MODELS=false
while (($#)); do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      ;;
    --pull-models)
      PULL_MODELS=true
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
  shift
done
if ! "${DRY_RUN}" && ! "${PULL_MODELS}"; then
  die "model pulls require the explicit --pull-models flag"
fi

if "${DRY_RUN}"; then
  cat <<EOF
Would require the transferred private artifacts and a clean tracked tree.
Would pull only:
  qwen2.5-coder:7b
  codellama:7b-instruct
  llama3.1:8b
Would run the public smoke and unscored calibration hardware smoke.
Would finalize all 13 remaining lock fields from observed Ollama/runtime facts.
Would reject any unresolved placeholder, commit the frozen lock, run online
preflight for all three canonical acquisitions, and create a Git bundle.
No scored private inference would run.
EOF
  exit 0
fi

load_runtime_env
cd "${REPO_ROOT}"
require_clean_tree
require_command ollama
require_command git
lock_path="${REPO_ROOT}/experiments/experiment-lock-v1.json"
python_bin="${RUNPOD_VENV_DIR}/bin/python"

"${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" \
  verify --allow-unresolved
"${python_bin}" - "${lock_path}" <<'PY'
import sys
from pathlib import Path

from src.reviewer.experiment_lock import load_experiment_lock

lock = load_experiment_lock(Path(sys.argv[1]))
if lock.status != "template":
    raise SystemExit("experiment lock is already frozen")
if len(lock.unresolved_fields) != 13:
    raise SystemExit(
        f"expected exactly 13 remaining lock fields, found {len(lock.unresolved_fields)}"
    )
PY

for model in \
  qwen2.5-coder:7b \
  codellama:7b-instruct \
  llama3.1:8b; do
  log "Pulling explicitly authorized candidate ${model}"
  OLLAMA_HOST=http://127.0.0.1:11434 \
    OLLAMA_MODELS="${OLLAMA_MODELS}" \
    ollama pull "${model}"
done

freeze_id="$(date -u +%Y%m%dT%H%M%SZ)"
freeze_dir="${RUNPOD_STATE_ROOT}/freeze/${freeze_id}"
mkdir -p "${freeze_dir}"

"${python_bin}" "${REPO_ROOT}/cli.py" run \
  "${REPO_ROOT}/experiments/configs/smoke.yaml" \
  --run-dir "${freeze_dir}/public-smoke"
"${python_bin}" "${REPO_ROOT}/cli.py" run \
  "${REPO_ROOT}/experiments/configs/hardware_benchmark.yaml" \
  --run-dir "${freeze_dir}/calibration-hardware-smoke"
"${python_bin}" - \
  "${freeze_dir}/public-smoke" \
  "${freeze_dir}/calibration-hardware-smoke" <<'PY'
import sys
from pathlib import Path

from src.reviewer.artifacts import RunArtifactStore

for raw_path in sys.argv[1:]:
    path = Path(raw_path)
    store = RunArtifactStore(path)
    manifest = store.load_manifest()
    records = store.ordered_records(manifest)
    if len(records) != len(manifest.schedule):
        raise SystemExit(f"{path}: smoke run is incomplete")
    observed_slots = set()
    for record in records:
        if record.status == "excluded":
            continue
        if record.response is None or record.response.runtime_processor != "gpu":
            raise SystemExit(
                f"{path}: {record.task.task_id} did not verify full GPU placement"
            )
        observed_slots.add(record.task.model_slot)
    if observed_slots != {"model_1", "model_2", "model_3"}:
        raise SystemExit(f"{path}: smoke did not exercise every model slot")
PY

"${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" finalize
"${python_bin}" "${REPO_ROOT}/scripts/experiment_lock.py" verify
"${python_bin}" - "${lock_path}" <<'PY'
import sys
from pathlib import Path

from src.reviewer.experiment_lock import load_experiment_lock

lock = load_experiment_lock(Path(sys.argv[1]))
if lock.status != "frozen" or lock.unresolved_fields:
    raise SystemExit("experiment lock did not freeze completely")
PY

git -C "${REPO_ROOT}" add -- experiments/experiment-lock-v1.json
git -C "${REPO_ROOT}" -c user.name="RunPod Experiment" \
  -c user.email="runpod-experiment@localhost" \
  commit -m "Freeze experiment lock on RunPod" \
  -m "Co-authored-by: Copilot App <223556219+Copilot@users.noreply.github.com>"
require_clean_tree

for name in primary_matrix stability_subset ablation_context_reduction; do
  "${python_bin}" "${REPO_ROOT}/cli.py" preflight \
    "${REPO_ROOT}/experiments/configs/${name}.yaml" \
    --output "${freeze_dir}/${name}-preflight.json"
done

git -C "${REPO_ROOT}" bundle create "${freeze_dir}/frozen-lock.bundle" HEAD
(
  cd "${freeze_dir}"
  sha256sum frozen-lock.bundle >frozen-lock.bundle.sha256
)
git -C "${REPO_ROOT}" rev-parse HEAD >"${freeze_dir}/frozen-lock-commit.txt"
cp "${freeze_dir}/frozen-lock.bundle" "${RUNPOD_STATE_ROOT}/frozen-lock.bundle"
cp "${freeze_dir}/frozen-lock.bundle.sha256" \
  "${RUNPOD_STATE_ROOT}/frozen-lock.bundle.sha256"
cp "${freeze_dir}/frozen-lock-commit.txt" \
  "${RUNPOD_STATE_ROOT}/frozen-lock-commit.txt"
sync
log "Frozen lock commit: $(git -C "${REPO_ROOT}" rev-parse HEAD)"
log "No scored private inference was started"
