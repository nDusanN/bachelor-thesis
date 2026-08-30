#!/usr/bin/env bash

set -Eeuo pipefail

output_path="${1:?usage: $0 OUTPUT_PATH}"
persistent_root="${RUNPOD_PERSIST_ROOT:-/workspace}"
case "${output_path}" in
  "${persistent_root}"/*) ;;
  *) printf 'attestation output must be under the persistent root\n' >&2; exit 1 ;;
esac
command -v nvidia-smi >/dev/null 2>&1 ||
  { printf 'nvidia-smi is unavailable\n' >&2; exit 1; }

gpu_csv="$(
  nvidia-smi \
    --query-gpu=name,memory.total \
    --format=csv,noheader,nounits
)"
gpu_count="$(printf '%s\n' "${gpu_csv}" | awk 'NF {count++} END {print count+0}')"
[[ "${gpu_count}" -eq 1 ]] ||
  { printf 'expected exactly one GPU, found %s\n' "${gpu_count}" >&2; exit 1; }
gpu_name="$(printf '%s\n' "${gpu_csv}" | awk -F, 'NR==1 {gsub(/^ +| +$/, "", $1); print $1}')"
gpu_memory_mib="$(printf '%s\n' "${gpu_csv}" | awk -F, 'NR==1 {gsub(/^ +| +$/, "", $2); print int($2)}')"
[[ "${gpu_name}" == "NVIDIA GeForce RTX 4090" ]] ||
  { printf 'expected NVIDIA GeForce RTX 4090, found %s\n' "${gpu_name}" >&2; exit 1; }
((gpu_memory_mib >= 23000 && gpu_memory_mib <= 26000)) ||
  { printf 'expected nominal 24 GB VRAM, found %s MiB\n' "${gpu_memory_mib}" >&2; exit 1; }

mkdir -p "$(dirname -- "${output_path}")"
temporary="${output_path}.tmp.$$"
printf 'gpu_name=%s\ngpu_count=%s\ngpu_memory_mib=%s\nattested_at=%s\n' \
  "${gpu_name}" \
  "${gpu_count}" \
  "${gpu_memory_mib}" \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"${temporary}"
chmod 600 "${temporary}"
mv "${temporary}" "${output_path}"
sync
