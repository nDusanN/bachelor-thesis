#!/usr/bin/env bash

set -Eeuo pipefail

RUNPOD_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${RUNPOD_SCRIPT_DIR}/../.." && pwd -P)"
RUNPOD_STATE_ROOT="${RUNPOD_STATE_ROOT:-/workspace/runpod-state}"
RUNPOD_RUNS_ROOT="${RUNPOD_RUNS_ROOT:-/workspace/thesis-runs}"
RUNPOD_RUNTIME_ENV="${RUNPOD_RUNTIME_ENV:-${RUNPOD_STATE_ROOT}/runtime.env}"
RUNPOD_RUNTIME_MANIFEST="${RUNPOD_RUNTIME_MANIFEST:-${RUNPOD_STATE_ROOT}/runtime-manifest.json}"
RUNPOD_VENV_DIR="${RUNPOD_VENV_DIR:-${REPO_ROOT}/.venv}"
OLLAMA_MODELS="${OLLAMA_MODELS:-/workspace/ollama/models}"

log() {
  printf '[runpod] %s\n' "$*" >&2
}

die() {
  log "ERROR: $*"
  exit 1
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || die "required command is unavailable: $1"
}

load_runtime_env() {
  [[ -f "${RUNPOD_RUNTIME_ENV}" ]] || die "runtime environment is missing: ${RUNPOD_RUNTIME_ENV}"
  # The file is generated locally by runtime_state.py and contains no credentials.
  # shellcheck disable=SC1090
  source "${RUNPOD_RUNTIME_ENV}"
}

require_workspace_path() {
  case "$1" in
    /workspace | /workspace/*) ;;
    *) die "persistent RunPod paths must be under /workspace: $1" ;;
  esac
}

require_clean_tree() {
  git -C "${REPO_ROOT}" diff --quiet -- &&
    git -C "${REPO_ROOT}" diff --cached --quiet -- ||
    die "tracked worktree must be clean"
}
