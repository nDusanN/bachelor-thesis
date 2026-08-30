#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

TAIL_LINES=30
if [[ "${1:-}" == "--tail" ]]; then
  TAIL_LINES="${2:?--tail requires a line count}"
  shift 2
fi
[[ $# -eq 0 ]] || die "usage: $0 [--tail N]"
[[ "${TAIL_LINES}" =~ ^[0-9]+$ ]] || die "tail count must be non-negative"

python_bin="${RUNPOD_VENV_DIR}/bin/python"
[[ -x "${python_bin}" ]] || python_bin=python3
"${python_bin}" "${SCRIPT_DIR}/runtime_state.py" status \
  --state-dir "${RUNPOD_STATE_ROOT}" \
  --runs-root "${RUNPOD_RUNS_ROOT}" \
  --tail "${TAIL_LINES}"
