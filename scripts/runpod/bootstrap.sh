#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=true
  shift
fi
[[ $# -eq 0 ]] || die "usage: $0 [--dry-run]"

if [[ -f "${RUNPOD_RUNTIME_ENV}" ]]; then
  load_runtime_env
fi
: "${OLLAMA_VERSION:?set OLLAMA_VERSION to an exact release, for example 0.x.y}"
: "${OLLAMA_INSTALLER_SHA256:?set OLLAMA_INSTALLER_SHA256 to the official release asset digest}"
: "${RUNPOD_IMAGE_REF:?set RUNPOD_IMAGE_REF to the exact deployed image tag or digest}"
: "${RUNPOD_DATACENTER_ID:?set RUNPOD_DATACENTER_ID to the pod data center}"
: "${RUNPOD_NETWORK_VOLUME_ID:?set RUNPOD_NETWORK_VOLUME_ID to the attached persistent volume}"
: "${RUNPOD_HOURLY_COST_USD:?set RUNPOD_HOURLY_COST_USD to the observed pod price}"
RUNPOD_CLOUD_TYPE="${RUNPOD_CLOUD_TYPE:-SECURE}"
MIN_WORKSPACE_GIB="${MIN_WORKSPACE_GIB:-20}"
MIN_RAM_GIB="${MIN_RAM_GIB:-24}"

[[ "${RUNPOD_CLOUD_TYPE}" == "SECURE" ]] ||
  die "this workflow requires RunPod Secure Cloud"
case "$(printf '%s' "${RUNPOD_IMAGE_REF}" | tr '[:upper:]' '[:lower:]')" in
  *:latest) die "RUNPOD_IMAGE_REF must not use :latest" ;;
esac
[[ "${RUNPOD_IMAGE_REF}" == *:* || "${RUNPOD_IMAGE_REF}" == *@sha256:* ]] ||
  die "RUNPOD_IMAGE_REF must contain an explicit tag or digest"
[[ "${OLLAMA_INSTALLER_SHA256}" =~ ^[a-f0-9]{64}$ ]] ||
  die "OLLAMA_INSTALLER_SHA256 must be a lowercase SHA-256 digest"

if "${DRY_RUN}"; then
  cat <<EOF
Would validate one NVIDIA GeForce RTX 4090 with nominal 24 GB VRAM.
Would require at least ${MIN_RAM_GIB} GiB RAM and ${MIN_WORKSPACE_GIB} GiB /workspace.
Would install Ollama ${OLLAMA_VERSION} only if no Ollama binary exists.
Would verify installer SHA-256 ${OLLAMA_INSTALLER_SHA256}.
Would bind Ollama only to 127.0.0.1:11434.
Would create ${RUNPOD_VENV_DIR} from pinned requirements.txt.
Would record image ${RUNPOD_IMAGE_REF} and template ${RUNPOD_TEMPLATE_ID:-none}.
Would record network volume ${RUNPOD_NETWORK_VOLUME_ID}.
Would record hourly GPU cost ${RUNPOD_HOURLY_COST_USD} USD.
Would write ${RUNPOD_RUNTIME_MANIFEST} and ${RUNPOD_RUNTIME_ENV}.
No model would be pulled and no inference would run.
EOF
  exit 0
fi

require_workspace_path "${REPO_ROOT}"
require_workspace_path "${RUNPOD_STATE_ROOT}"
require_workspace_path "${OLLAMA_MODELS}"
require_command nvidia-smi
require_command awk
require_command df

gpu_csv="$(
  nvidia-smi \
    --query-gpu=name,driver_version,memory.total,memory.free,uuid \
    --format=csv,noheader,nounits
)"
gpu_count="$(printf '%s\n' "${gpu_csv}" | awk 'NF {count++} END {print count+0}')"
[[ "${gpu_count}" -eq 1 ]] || die "expected exactly one GPU, found ${gpu_count}"
gpu_name="$(printf '%s\n' "${gpu_csv}" | awk -F, 'NR==1 {gsub(/^ +| +$/, "", $1); print $1}')"
gpu_memory_mib="$(printf '%s\n' "${gpu_csv}" | awk -F, 'NR==1 {gsub(/^ +| +$/, "", $3); print int($3)}')"
[[ "${gpu_name}" == "NVIDIA GeForce RTX 4090" ]] ||
  die "expected NVIDIA GeForce RTX 4090, found ${gpu_name}"
(( gpu_memory_mib >= 23000 && gpu_memory_mib <= 26000 )) ||
  die "expected nominal 24 GB VRAM, found ${gpu_memory_mib} MiB"

ram_kib="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)"
workspace_kib="$(df -Pk /workspace | awk 'NR==2 {print $4}')"
(( ram_kib >= MIN_RAM_GIB * 1024 * 1024 )) ||
  die "at least ${MIN_RAM_GIB} GiB RAM is required"
(( workspace_kib >= MIN_WORKSPACE_GIB * 1024 * 1024 )) ||
  die "at least ${MIN_WORKSPACE_GIB} GiB free under /workspace is required"

missing_packages=()
for command in curl git rsync ssh ss python3 setsid sha256sum tee; do
  command -v "${command}" >/dev/null 2>&1 || missing_packages+=("${command}")
done
if ! python3 -c 'import venv' >/dev/null 2>&1; then
  missing_packages+=("python3-venv")
fi
if ((${#missing_packages[@]})); then
  [[ "$(id -u)" -eq 0 ]] || die "root is required to install missing system packages"
  log "Installing missing Ubuntu packages"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y --no-install-recommends \
    ca-certificates coreutils curl git iproute2 openssh-client python3 \
    python3-venv rsync util-linux
fi

require_command curl
require_command ss
require_command python3
require_command setsid
require_command sha256sum
require_command tee

ollama_api_healthy=false
if curl --fail --silent --show-error \
  http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  ollama_api_healthy=true
fi
if "${ollama_api_healthy}" && [[ ! -f "${RUNPOD_RUNTIME_MANIFEST}" ]]; then
  die "found a healthy untracked Ollama service; refusing to overwrite or adopt it"
fi

if command -v ollama >/dev/null 2>&1; then
  installed_ollama_version="$(
    ollama --version 2>&1 |
      grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' |
      head -n 1
  )"
  [[ "${installed_ollama_version}" == "${OLLAMA_VERSION#v}" ]] ||
    die "existing Ollama ${installed_ollama_version:-unknown} differs from requested ${OLLAMA_VERSION#v}; refusing to overwrite it"
elif "${ollama_api_healthy}"; then
  die "a healthy Ollama API exists but its executable/version cannot be verified"
else
  log "Installing pinned Ollama ${OLLAMA_VERSION#v}"
  installer="$(mktemp)"
  trap 'rm -f -- "${installer:-}"' EXIT
  curl --fail --silent --show-error --location \
    "https://github.com/ollama/ollama/releases/download/v${OLLAMA_VERSION#v}/install.sh" \
    --output "${installer}"
  printf '%s  %s\n' "${OLLAMA_INSTALLER_SHA256}" "${installer}" |
    sha256sum --check --status
  OLLAMA_NO_START=1 OLLAMA_VERSION="${OLLAMA_VERSION#v}" sh "${installer}"
  rm -f -- "${installer}"
  trap - EXIT
fi

if ! "${ollama_api_healthy}"; then
  mkdir -p "${OLLAMA_MODELS}" "${RUNPOD_STATE_ROOT}/logs"
  chmod 700 "${OLLAMA_MODELS}" "${RUNPOD_STATE_ROOT}"
  log "Starting Ollama on loopback"
  (
    umask 077
    nohup env \
      OLLAMA_HOST=127.0.0.1:11434 \
      OLLAMA_MODELS="${OLLAMA_MODELS}" \
      ollama serve \
      >"${RUNPOD_STATE_ROOT}/logs/ollama.log" 2>&1 </dev/null &
    printf '%s\n' "$!" >"${RUNPOD_STATE_ROOT}/ollama.pid"
  )
  for _ in $(seq 1 60); do
    if curl --fail --silent --show-error \
      http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
      ollama_api_healthy=true
      break
    fi
    sleep 1
  done
fi
"${ollama_api_healthy}" || die "Ollama did not become healthy; inspect ${RUNPOD_STATE_ROOT}/logs/ollama.log"

listeners="$(ss -H -ltn | awk '$4 ~ /:11434$/ {print $4}')"
[[ -n "${listeners}" ]] || die "Ollama API is healthy but port 11434 is not listening"
while IFS= read -r listener; do
  case "${listener}" in
    127.0.0.1:11434 | "[::1]:11434") ;;
    *) die "Ollama port 11434 is publicly bound at ${listener}" ;;
  esac
done <<<"${listeners}"

mkdir -p "${RUNPOD_VENV_DIR}"
if [[ ! -x "${RUNPOD_VENV_DIR}/bin/python" ]]; then
  python3 -m venv "${RUNPOD_VENV_DIR}"
fi
"${RUNPOD_VENV_DIR}/bin/python" -m pip install --disable-pip-version-check \
  --quiet --requirement "${REPO_ROOT}/requirements.txt"
"${RUNPOD_VENV_DIR}/bin/python" -m pip check

mkdir -p "${RUNPOD_STATE_ROOT}"
export OLLAMA_MODELS RUNPOD_RUNTIME_MANIFEST
"${RUNPOD_VENV_DIR}/bin/python" "${SCRIPT_DIR}/runtime_state.py" capture \
  --output "${RUNPOD_RUNTIME_MANIFEST}" \
  --env-output "${RUNPOD_RUNTIME_ENV}"

log "Bootstrap complete; no models were pulled"
