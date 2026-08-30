#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
RUNPOD_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd -P)"
temporary="$(mktemp -d)"
trap 'rm -rf -- "${temporary}"' EXIT
mkdir -p "${temporary}/bin" "${temporary}/workspace"

cat >"${temporary}/bin/nvidia-smi" <<'SH'
#!/usr/bin/env bash
printf '%b\n' "${FAKE_NVIDIA_SMI_OUTPUT}"
SH
chmod +x "${temporary}/bin/nvidia-smi"

run_attestation() {
  PATH="${temporary}/bin:${PATH}" \
  RUNPOD_PERSIST_ROOT="${temporary}/workspace" \
  FAKE_NVIDIA_SMI_OUTPUT="$1" \
    bash "${RUNPOD_DIR}/gpu_attest.sh" \
      "${temporary}/workspace/gpu-attestation.txt"
}

run_attestation "NVIDIA GeForce RTX 4090, 24564"
grep -q '^gpu_name=NVIDIA GeForce RTX 4090$' \
  "${temporary}/workspace/gpu-attestation.txt"
grep -q '^gpu_count=1$' "${temporary}/workspace/gpu-attestation.txt"
grep -q '^gpu_memory_mib=24564$' \
  "${temporary}/workspace/gpu-attestation.txt"

for invalid in \
  "NVIDIA A40, 46068" \
  "NVIDIA GeForce RTX 4090, 22000" \
  $'NVIDIA GeForce RTX 4090, 24564\nNVIDIA GeForce RTX 4090, 24564'; do
  if run_attestation "${invalid}" >/dev/null 2>&1; then
    printf 'invalid GPU attestation unexpectedly passed: %s\n' "${invalid}" >&2
    exit 1
  fi
done

printf 'RunPod GPU attestation tests passed\n'
