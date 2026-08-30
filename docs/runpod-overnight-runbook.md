# RunPod Secure Cloud overnight runbook

This runbook prepares one on-demand Secure Cloud RTX 4090 pod. It does not
change models, prompts, decoding, preprocessing, matching, or scoring. RunPod is
execution infrastructure, not a research treatment: all nine primary
conditions, the stability subset, and the context ablation must use the same
frozen pod/runtime. Hardware smoke results are diagnostic and unscored.

Nothing in `scripts/runpod/` provisions a resource until the operator explicitly
runs `launch_pod.py` without `--dry-run`. Model pulls require a separate explicit
`--pull-models`; scored inference requires a later explicit `overnight_run.sh`.

## 1. Account and deployment inputs

Use only a fresh API key. Never put it in `deployment.env`, `.env`, a command
argument, a log, or the repository. `launch_pod.py` requires the key in its
process environment because it passes it over SSH standard input to the detached
stop watcher; the watcher retains it only in process environment.

```bash
runpodctl version
# Required by this runbook: runpodctl 2.12.0
runpodctl doctor
runpodctl gpu list --include-unavailable
runpodctl datacenter list

cp scripts/runpod/deployment.env.example scripts/runpod/deployment.env
# Confirm or change RUNPOD_DATACENTER_ID to a Secure DC that currently stocks a 4090.
```

On 2026-08-30 the account showed `$20` balance, `$0` spend, and Secure Cloud
4090 pricing of `$0.74/h`; stock was low in `EUR-IS-1`, `EUR-IS-2`, and
`EUR-NO-1`. Recheck immediately before launch. `$20` is an account-level ceiling,
not a guarantee: storage continues billing after a pod stops.
RunPod currently documents that network volumes do not offer the volume-disk
encryption toggle. Keep the volume account-scoped, expose no data service, and
delete it promptly after verified local sync.

The tracked example pins:

- image `runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404`, the exact image shown
  by live `runpodctl 2.12.0` help;
- Ollama `0.33.2`, released 2026-08-27;
- the official release `install.sh` SHA-256
  `25f64b810b947145095956533e1bdf56eacea2673c55a7e586be4515fc882c9f`.

The bootstrap verifies these values and records the deployed image, network
volume, driver, CUDA compatibility version, GPU/RAM/disk, Python/packages, and
Ollama in `/workspace/runpod-state/runtime-manifest.json`. Direct requirements
are version-pinned; the manifest also records the requirements hash and every
resolved transitive package version.

## 2. Dry-run and one-command launch

The launch creates an 80 GiB network volume in the selected DC, creates one
on-demand Secure Cloud 4090 pod with `--wait`, exposes only SSH TCP, transfers
and hash-verifies a minimal stop guard, immediately arms its 12-hour absolute
deadline, then transfers the allowlisted snapshot and bootstraps the runtime. It
never exposes `11434`, pulls a model, or starts scored inference.

Before creation it refuses to proceed if **any** pod or network volume already
exists, enforcing the one-pod authorization. After creation it reads the price
returned by RunPod and rejects/stops a guarded window projected above `$18`,
leaving at least `$2` under the fixed `$20` account ceiling for storage and
operational margin. The default observed projection is `12 × $0.74 = $8.88`
plus storage.

```bash
python scripts/runpod/launch_pod.py \
  --config scripts/runpod/deployment.env \
  --hard-stop-hours 12 \
  --dry-run

read -rsp 'Fresh RunPod API key: ' RUNPOD_API_KEY && echo
export RUNPOD_API_KEY
python scripts/runpod/launch_pod.py \
  --config scripts/runpod/deployment.env \
  --hard-stop-hours 12
unset RUNPOD_API_KEY
```

The underlying live-compatible creation shape is:

```bash
runpodctl network-volume create \
  --name thesis-overnight --size 80 --data-center-id "$RUNPOD_DATACENTER_ID"

runpodctl pod create \
  --name thesis-overnight \
  --cloud-type SECURE \
  --gpu-id "NVIDIA GeForce RTX 4090" --gpu-count 1 \
  --image runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404 \
  --data-center-ids "$RUNPOD_DATACENTER_ID" \
  --min-cuda-version 12.8 \
  --container-disk-in-gb 20 \
  --network-volume-id "$RUNPOD_NETWORK_VOLUME_ID" \
  --volume-mount-path /workspace \
  --ports 22/tcp --ssh --wait --wait-timeout 15m
```

Do not add `11434/http`. Ollama binds to `127.0.0.1:11434` and the bootstrap
rejects any wildcard/public listener.

`runpodctl 2.12.0 pod create --help` does **not** expose `--terminate-after`, and
the current official `POST /v1/pods` schema has no scheduled-termination field.
This runbook therefore does not invent that flag. Instead, an on-pod watcher
calls the verified official `POST /v1/pods/{podId}/stop` endpoint when a terminal
marker appears or the absolute deadline expires. Stop releases the GPU and keeps
the network volume. It never terminates/deletes the pod.

If setup fails after creation, the launcher requests `runpodctl pod stop`; it
retains the pod and volume and prints their IDs. Follow any printed `URGENT`
command immediately.

## 3. Exact transfer boundary and hashes

The launcher uses `transfer.py` with the exact `ssh_command` returned by
`runpodctl ssh info`. For a manual transfer:

```bash
SSH_COMMAND='ssh -i /exact/key/from/runpodctl root@HOST -p PORT'

python scripts/runpod/transfer.py \
  --ssh-command "$SSH_COMMAND" --dry-run push
python scripts/runpod/transfer.py \
  --ssh-command "$SSH_COMMAND" push
```

The transfer stages only tracked current files, excluding `archive/`,
`data/dataset/human_audit/`, and prior `experiments/results/`, then adds exactly
the four locked ignored inputs:

```text
data/dataset/raw/samples.jsonl
data/dataset/adjudicated/reference-v1.jsonl
data/dataset/calibration/samples.jsonl
data/dataset/calibration/few_shot_examples.jsonl
```

It does not transfer `.env`, credentials, caches, previous results, annotation
work files, or Git history. Before transfer it checks every private SHA-256
against `experiment-lock-v1.json`. After `rsync`, the pod runs
`sha256sum --check` over every transferred file and creates a clean local Git
snapshot; ignored private inputs remain untracked.

## 4. Pull, smoke, and freeze (still no scored inference)

Use the exact SSH command printed by the launcher:

```bash
ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/preflight_and_freeze.sh --dry-run'

ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/preflight_and_freeze.sh --pull-models'
```

The second command is the only workflow that pulls:

```text
qwen2.5-coder:7b
codellama:7b-instruct
llama3.1:8b
```

It verifies that exactly 13 lock fields remain, runs the public smoke and the
unscored 15-program calibration hardware smoke, reads real Ollama
tag/digest/quantization/context metadata and `/api/ps` placement, finalizes all
runtime/model fields, rejects every unresolved placeholder, and commits the
frozen lock before any scored inference. It then runs online preflight for all
three canonical acquisitions.

Fetch and verify the exact frozen commit before launching acquisition:

```bash
mkdir -p runpod-freeze
scp -i /exact/key/from/runpodctl -P PORT \
  root@HOST:/workspace/runpod-state/frozen-lock.bundle \
  root@HOST:/workspace/runpod-state/frozen-lock.bundle.sha256 \
  root@HOST:/workspace/runpod-state/frozen-lock-commit.txt \
  runpod-freeze/
(cd runpod-freeze && shasum -a 256 -c frozen-lock.bundle.sha256)
git clone runpod-freeze/frozen-lock.bundle runpod-freeze/source
git -C runpod-freeze/source rev-parse HEAD
cat runpod-freeze/frozen-lock-commit.txt
```

The last two SHAs must match. That bundle makes the Git SHA embedded in every
run manifest independently recoverable.

## 5. Detached overnight acquisition

Only after reviewing the frozen commit:

```bash
ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/overnight_run.sh --run-id final-20260830'
```

The command starts a `nohup`/`setsid` process and returns. Closing the laptop or
SSH connection does not stop it. It uses separate immutable directories:

```text
/workspace/thesis-runs/final-20260830/primary_matrix/
/workspace/thesis-runs/final-20260830/stability_subset/
/workspace/thesis-runs/final-20260830/ablation_context_reduction/
/workspace/thesis-runs/final-20260830/logs/
/workspace/thesis-runs/final-20260830/terminal.json
```

Each canonical CLI run revalidates the same frozen lock/runtime. Expected
model JSON/schema/transport/task failures are persisted as `failed`, never
scored as success, and later independent tasks continue. There is no automatic
schema retry. Runtime digest/context/placement mismatch, manifest/hash/storage,
configuration, evaluator, or record corruption remains fatal. Any failure keeps
`final_metrics_ready=false`; original attempts remain intact. A retry is an
explicit operator decision:

```bash
ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/overnight_run.sh \
     --run-id final-20260830 --resume --retry-failed'
```

## 6. Status, restart, and stop

```bash
ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'cd /workspace/bachelor-thesis && bash scripts/runpod/status.sh --tail 50'

ssh -i /exact/key/from/runpodctl root@HOST -p PORT \
  'tail -f /workspace/runpod-state/overnight.log'

runpodctl pod stop "$RUNPOD_POD_ID"
```

If the deadline stops an incomplete run, start the same pod, obtain a fresh SSH
command (IP/port may change), restore the container-disk tooling from the
persistent runtime record, and resume without retrying failures:

```bash
runpodctl pod start "$RUNPOD_POD_ID"
runpodctl ssh info "$RUNPOD_POD_ID"

ssh -i /new/exact/key root@NEW_HOST -p NEW_PORT \
  'cd /workspace/bachelor-thesis && bash scripts/runpod/bootstrap.sh'

RUNPOD_API_KEY="$RUNPOD_API_KEY" RUNPOD_POD_ID="$RUNPOD_POD_ID" \
python scripts/runpod/transfer.py \
  --ssh-command 'ssh -i /new/exact/key root@NEW_HOST -p NEW_PORT' \
  arm-stop --max-seconds 43200

ssh -i /new/exact/key root@NEW_HOST -p NEW_PORT \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/overnight_run.sh \
     --run-id final-20260830 --resume'
```

Bootstrap and online preflight compare a SHA-256 fingerprint of the GPU UUID as
well as model, VRAM, driver, CUDA, image, and package facts. If RunPod reallocates
the stopped pod to a different physical GPU, do not combine the acquisitions:
sync the partial run and start a new experiment run/version on one stable device.

## 7. Verified return sync, then cleanup

If the watcher already stopped the pod, restart it and get fresh SSH details.
Then:

```bash
python scripts/runpod/transfer.py \
  --ssh-command 'ssh -i /exact/key root@HOST -p PORT' \
  fetch \
  --run-id final-20260830 \
  --local-output experiments/results/runpod-return/final-20260830
```

The pod first validates all manifests/records/summaries and fsyncs `SHA256SUMS`.
`rsync --checksum` returns all three run trees, the runtime manifest, and an
exact frozen Git bundle; the local side revalidates file hashes and structures.
A structurally complete run with task failures remains explicitly non-final.

Only after that command succeeds and the copied bytes are backed up:

```bash
runpodctl pod stop "$RUNPOD_POD_ID"
# Permanent cleanup only after verified return sync:
runpodctl pod delete "$RUNPOD_POD_ID"
runpodctl network-volume delete "$RUNPOD_NETWORK_VOLUME_ID"
```

Stopping disables GPU billing but retains storage billing. Deleting/terminating
the pod is irreversible for non-network storage; deleting the network volume is
irreversible for this workflow. Never run either delete command before verified
return sync.

Official references:

- [RunPod Pod lifecycle and stop semantics](https://docs.runpod.io/pods/manage-pods)
- [Official `POST /pods/{podId}/stop`](https://docs.runpod.io/api-reference/pods/POST/pods/podId/stop)
- [RunPod storage persistence](https://docs.runpod.io/pods/storage/types)
- [Ollama v0.33.2 release](https://github.com/ollama/ollama/releases/tag/v0.33.2)
