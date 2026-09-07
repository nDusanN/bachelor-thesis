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
argument, a log, or the repository. The launch command below reads it silently
in Bash and pipes it to `launch_pod.py --api-key-fd 0`; the launcher passes it
over SSH standard input to the detached stop watcher. It is never exported.

```bash
runpodctl version
# Required by this runbook: runpodctl 2.12.0
runpodctl doctor
runpodctl gpu list --include-unavailable
runpodctl datacenter list

cp scripts/runpod/deployment.env.example scripts/runpod/deployment.env
# Confirm or change RUNPOD_DATACENTER_ID to a Secure DC that currently stocks a 4090.
```

On 2026-08-30 the account showed `$20` balance, `$0` hourly spend, and Secure Cloud
4090 pricing of `$0.74/h`; stock was low in `EUR-IS-1`, `EUR-IS-2`, and
`EUR-NO-1`. Recheck immediately before launch. `$20` is an account-level ceiling,
not a guarantee: storage continues billing after a pod stops.
The launcher validates the exact `runpodctl 2.12.0` fields `clientBalance`,
`currentSpendPerHr`, and `spendLimit`; it refuses a balance above the authorized
`$20`, any existing hourly spend, malformed/missing budget fields, or an
insufficient remaining balance. `spendLimit` is checked against projected peak
hourly spend, while `clientBalance` is checked against the total guarded window.
Do not enable automatic balance top-up.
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

The launch creates a 40 GB network volume in the selected DC, creates one
on-demand Secure Cloud 4090 pod with `--wait`, exposes only SSH TCP, then calls
`pod get --include-machine --include-network-volume`. It strictly checks the
image, GPU count, hourly cost, `machine.gpuId`/`gpuDisplayName`,
`machine.secureCloud`, data center, network-volume ID/name/DC/size, mount, ports,
RAM, vCPU, and status. Next it transfers only the minimal tracked stop/attestation
guard, arms its 18-hour deadline, and runs an exact `nvidia-smi` check for one
`NVIDIA GeForce RTX 4090` with 23–26 GB VRAM. Only after that hard gate can the
four private artifacts move. It never exposes `11434`, pulls a model, or starts
scored inference.

Before creation it refuses to proceed if **any** pod or network volume already
exists, enforcing the one-pod authorization. After creation it reads the price
and recalculates the cap. runpodctl 2.12's immediate `create --wait` payload may
drop machine or typed image/count fields; the launcher therefore uses only its
pod ID, then validates the separate enriched `pod get` response fail-closed.
Bootstrap independently repeats the local GPU and configured-image gates. The
budget includes
18 requested GPU hours, two hours for repeated stop attempts, 20 GB container
storage over that GPU window, 40 GB network storage through an extra 24-hour
result-sync window, and a `$1` unspent reserve. At `$0.74/h`, the projected
billable amount is about `$15.02` and the required balance is `$16.02`, below the
hard `$20` authorization.

The 40 GB capacity is evidence-based. The three exact official Ollama manifests
total 13,429,750,048 bytes (4,683,087,074 + 3,825,910,133 +
4,920,752,841). Tracked files are about 2.2 MiB and the four private inputs total
6,442,672 bytes. This leaves over 26.5 GB decimal for the Python environment,
manifests, 1,500-task raw records, logs, checkpoints, and return-sync hashes.

```bash
python scripts/runpod/launch_pod.py \
  --config scripts/runpod/deployment.env \
  --hard-stop-hours 18 \
  --dry-run

/bin/bash -c '
  printf "Fresh RunPod API key: " >&2
  IFS= read -r -s key
  printf "\n" >&2
  printf "%s\n" "$key" |
    python scripts/runpod/launch_pod.py \
      --config scripts/runpod/deployment.env \
      --hard-stop-hours 18 \
      --api-key-fd 0
'
```

The underlying live-compatible creation shape is:

```bash
runpodctl network-volume create \
  --name thesis-overnight --size 40 --data-center-id "$RUNPOD_DATACENTER_ID"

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
the network volume. Each request is bounded by 10-second connect/30-second total
timeouts; an outer backoff loop persists across DNS, 429, 5xx, bad-ID, and
401/403 failures until a 200 acknowledgement. Persistent failures create
`/workspace/runpod-state/stop-retry.json`, emit repeated `URGENT` log lines, and
never silently end the watcher while compute may still run. A lightweight
supervisor restarts an unexpectedly exited stop worker until
`stop-acknowledged.json` exists. It never terminates/deletes the pod.

If setup fails after creation, the launcher requests `runpodctl pod stop`; it
retains the pod and volume and prints their IDs. Follow any printed `URGENT`
command immediately.

### Recover the safely stopped live provisioning attempt

The current recoverable attempt stopped pod `oowhhnnt9mw21t` before transfer and
retained empty volume `f2g2am3q71` in `EU-RO-1`. Set
`RUNPOD_DATACENTER_ID=EU-RO-1` in the ignored `deployment.env` before running
this recovery. The default launcher still refuses any pre-existing
resource. Recovery is explicit and accepts only those exact IDs; it validates
the stopped pod and volume before starting, waits for SSH, validates the running
enriched payload again, arms the guard, attests the physical GPU, and only then
transfers private data:

```bash
python scripts/runpod/launch_pod.py \
  --config scripts/runpod/deployment.env \
  --hard-stop-hours 18 \
  --resume-provisioning \
  --pod-id oowhhnnt9mw21t \
  --volume-id f2g2am3q71 \
  --dry-run

/bin/bash -c '
  printf "Fresh RunPod API key: " >&2
  IFS= read -r -s key
  printf "\n" >&2
  printf "%s\n" "$key" |
    python scripts/runpod/launch_pod.py \
      --config scripts/runpod/deployment.env \
      --hard-stop-hours 18 \
      --resume-provisioning \
      --pod-id oowhhnnt9mw21t \
      --volume-id f2g2am3q71 \
      --api-key-fd 0
'
```

No other existing pod/volume set is accepted. If those resources are deliberately
deleted instead, delete the stopped pod first and then the empty volume; confirm
both lists are empty before using the ordinary create command.

## 3. Exact transfer boundary and hashes

The launcher uses `transfer.py` with the exact `ssh_command` returned by
`runpodctl ssh info`. It accepts only `-i`, `-p`, and `root@HOST`; option
injection is rejected. Before the first connection it runs bounded
`ssh-keyscan` for that exact host/port and writes only
`~/.runpod/ssh/known_hosts/POD_ID/known_hosts` with mode `0600`. Every SSH and
rsync invocation then uses that isolated file with
`StrictHostKeyChecking=yes`; `~/.ssh/known_hosts` is never read or changed.
`ssh-keyscan` banner comments and alias/address variants are ignored rather than
stored. Every record claiming the exact bracketed host/port must contain valid
RSA, ECDSA, or Ed25519 key data, and at least one such exact record is mandatory.
For a manual transfer:

```bash
SSH_COMMAND='ssh -i /exact/key/from/runpodctl root@HOST -p PORT'
RUNPOD_POD_ID='<exact-pod-id>'

python scripts/runpod/transfer.py \
  --pod-id "$RUNPOD_POD_ID" \
  --ssh-command "$SSH_COMMAND" --dry-run push
python scripts/runpod/transfer.py \
  --pod-id "$RUNPOD_POD_ID" \
  --ssh-command "$SSH_COMMAND" push
```

For subsequent direct commands, copy the full `Pinned SSH:` command printed by
the launcher/transfer tool. The examples below spell its mandatory options out
as `PINNED_HOSTS`:

```bash
PINNED_HOSTS="$HOME/.runpod/ssh/known_hosts/$RUNPOD_POD_ID/known_hosts"
test -s "$PINNED_HOSTS"
```

The transfer stages only tracked current files, excluding `archive/`,
`data/dataset/internal/archive/`, and prior `experiments/results/`, then adds
exactly the four locked ignored inputs:

```text
data/dataset/raw/samples.jsonl
data/dataset/reference/benchmark/reference-v1.jsonl
data/dataset/calibration/samples.jsonl
data/dataset/calibration/few_shot_examples.jsonl
```

It does not transfer `.env`, credentials, caches, previous results, annotation
work files, or Git history. Before transfer it checks every private SHA-256
against `experiment-lock-v1.json`. After `rsync`, the pod runs
`sha256sum --check` over every transferred file and creates a clean local Git
snapshot; ignored private inputs remain untracked.

Every rsync direction uses `--archive --no-owner --no-group --no-devices
--no-specials`. Recursion, links, permissions, and timestamps remain preserved,
while RunPod network-volume root-squash is never asked to `chown` or create
special files. Any nonzero status, including code 23 for a real partial transfer,
remains fatal; post-transfer SHA verification is still mandatory.

## 4. Pull, smoke, and freeze (still no scored inference)

Use the exact SSH command printed by the launcher:

```bash
ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/preflight_and_freeze.sh --dry-run'

ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/preflight_and_freeze.sh --pull-models'

# The command above detaches. Follow the durable workflow log:
ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'tail -f /workspace/runpod-state/freeze/freeze.log'
```

The second command is the only workflow that pulls:

```text
qwen2.5-coder:7b
codellama:7b-instruct
llama3.1:8b
```

It verifies that exactly 14 lock fields remain, runs the public smoke and the
unscored 15-program calibration hardware smoke, and reads real Ollama
tag/digest/quantization/context metadata and `/api/ps` placement. Expected
long-band hard context rejection or successful response above the fixed input
budget is a typed capacity finding; all short/medium probes must succeed on GPU.
It then generates/resumes the content-free token census for
1,197 primary requests at temporary 16k context and 134 ablation requests at
32k, with one output token and `truncate=false`; stability reuses its exact
primary-baseline facts.
The census freezes each model-specific prompt count against the final
6,656-token input budget. Finally it resolves the census hash plus all
runtime/model fields, rejects every unresolved placeholder, and commits the lock
before any scored inference. Online preflight for all three acquisitions must
then reproduce the census identities, models, config/prompt hashes, and
eligibility exclusions.

Only after the exact census identities validate does preflight reconcile coarse
character status to frozen token eligibility. A coarse-only exclusion that is
token-eligible becomes sendable with unchanged request/prompt hashes and sizes;
token-ineligible requests retain the frozen token exclusion. This is not a
relaxation when the census is missing: the original character guards remain the
offline/template fail-safe.

At the 32k ablation boundary, Ollama 0.33.2 may JSON-encode its structured
overflow object inside the outer `error` string. The client performs one
bounded decode and one known `error` unwrap, then records
`n_prompt_tokens`/`n_ctx`; malformed or unrelated HTTP 400 errors still abort.

The census generator and lock finalizer sanitize cloud/runtime identity
variables only for internal offline prompt/aggregate preparation. They retain
model-tag and prompt/config inputs; actual Git, Ollama, inspected model, and
final RunPod runtime metadata still come from their authoritative live paths.
Normal preflight and final lock runtime validation are not relaxed.

A hardware-only response-present JSON/schema/completion/coordinate failure is
preserved as `diagnostic_failure` when exact model/context/full-GPU placement is
verified. It is valid placement/latency evidence and an explicit operational
finding, never a valid review. Public smoke remains strict; transport,
no-response, placement, digest, context, and scored failures still abort.

The freeze workflow uses stable `freeze/current` smoke directories and derives
recovery from their manifest/summary, the lock, Git, and the published bundle.
Rerunning the same `--pull-models` command resumes an interrupted smoke, commits
a completely finalized-but-dirty lock, reuses an existing frozen commit, and
atomically republishes its verified bundle. It never finalizes a second lock.
Token-census progress is atomic at
`freeze/current/token-census-progress.json`; final content is copied to
`frozen-token-census.json` without overwriting unrelated diagnostic census data.
Only an inspected smoke failure may be retried, with explicit
`--retry-failed`.

After deploying a capacity-classification fix, resume an existing failed
hardware smoke explicitly:

```bash
bash scripts/runpod/preflight_and_freeze.sh --pull-models --retry-failed
```

The completed public smoke is reused. An incompatible old-commit hardware run
is atomically archived before a clean retry; a same-commit failed attempt uses
the normal preserved-attempt retry path. This flag never makes scored
`ContextBudgetError` continuable.

If census resume reports a metadata mismatch after a deliberate code/config or
model change, preserve the named stale checkpoint before restarting the new
census; never merge entries across metadata:

```bash
mv -- /workspace/runpod-state/freeze/current/token-census-progress.json \
  "/workspace/runpod-state/freeze/current/token-census-progress.stale-$(date -u +%Y%m%dT%H%M%SZ).json"
```

If any pre-freeze census from an older source commit completed or stopped before
lock finalization (including a census whose exact eligibility had not yet been
reconciled), preserve its unscored census/progress and freeze state, then start
from an empty `current` directory on the newly integrated commit:

```bash
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p /workspace/runpod-state/freeze/archived
if [[ -f data/dataset/token_census/token-census-v1.json ]]; then
  mv -- data/dataset/token_census/token-census-v1.json \
    "/workspace/runpod-state/freeze/archived/token-census.incompatible-${stamp}.json"
fi
mv -- /workspace/runpod-state/freeze/current \
  "/workspace/runpod-state/freeze/archived/current.incompatible-${stamp}"
mkdir -p /workspace/runpod-state/freeze/current
sync
bash scripts/runpod/preflight_and_freeze.sh --pull-models
```

Do not use `--resume` or merge the old census entries across the source-commit
boundary. Models, private inputs, and `.venv` remain outside the archived freeze
directory.

Fetch and verify the exact frozen commit before launching acquisition:

```bash
mkdir -p runpod-freeze
scp -i /exact/key/from/runpodctl -P PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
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
ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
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
/workspace/thesis-runs/final-20260830/seal.json
/workspace/thesis-runs/final-20260830/SHA256SUMS
```

Completion is ordered: write the run-local `seal.json`, hash the complete tree,
fsync storage, then atomically publish the watcher-visible
`/workspace/runpod-state/terminal.json`. The stop watcher cannot observe a
terminal state while sealing is still in progress. If sealing itself fails
(including `ENOSPC`), no terminal marker is published; an independent
`stop-request.json` triggers immediate cost containment while preserving the
partial tree for diagnosis.

Each canonical CLI run revalidates the same frozen lock/runtime. Expected
model JSON/schema/transport/task failures are persisted as `failed`, never
scored as success, and later independent tasks continue. There is no automatic
schema retry. Runtime digest/context/placement mismatch, manifest/hash/storage,
configuration, evaluator, or record corruption remains fatal. Any failure keeps
`final_metrics_ready=false`; original attempts remain intact. A retry is an
explicit operator decision:

```bash
ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/overnight_run.sh \
     --run-id final-20260830 --resume --retry-failed'
```

## 6. Status, restart, and stop

```bash
ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'cd /workspace/bachelor-thesis && bash scripts/runpod/status.sh --tail 50'

ssh -i /exact/key/from/runpodctl -p PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@HOST \
  'tail -f /workspace/runpod-state/overnight.log'

runpodctl pod stop "$RUNPOD_POD_ID"
```

If the pod stopped **before** the absolute deadline and an inspected retry is
approved, start the same pod, obtain a fresh SSH command (IP/port may change),
restore the container-disk tooling, and use only the remaining authorized time:

```bash
runpodctl pod start "$RUNPOD_POD_ID"
runpodctl ssh info "$RUNPOD_POD_ID"

RUNPOD_API_KEY="$RUNPOD_API_KEY" RUNPOD_POD_ID="$RUNPOD_POD_ID" \
python scripts/runpod/transfer.py \
  --pod-id "$RUNPOD_POD_ID" \
  --allow-endpoint-change \
  --ssh-command 'ssh -i /new/exact/key root@NEW_HOST -p NEW_PORT' \
  arm-stop --max-seconds 64800

PINNED_HOSTS="$HOME/.runpod/ssh/known_hosts/$RUNPOD_POD_ID/known_hosts"
ssh -i /new/exact/key -p NEW_PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@NEW_HOST \
  'cd /workspace/bachelor-thesis && bash scripts/runpod/bootstrap.sh'

ssh -i /new/exact/key -p NEW_PORT \
  -o "UserKnownHostsFile=$PINNED_HOSTS" -o StrictHostKeyChecking=yes \
  root@NEW_HOST \
  'cd /workspace/bachelor-thesis && \
   bash scripts/runpod/overnight_run.sh \
     --run-id final-20260830 --resume'
```

`stop-deadline.epoch` is created once on the persistent volume. Rearming after a
restart reuses that absolute timestamp and **does not grant another 18 hours**;
if it is already past, stopping begins immediately. A fresh time window requires
new explicit spending consent, not deletion of this deadline during the current
experiment.

If a restarted container presents a different key at the **same** host/port, the
workflow rejects it even under `--allow-endpoint-change`. Do not delete the pin
and retry blindly; stop the pod and independently verify the replacement key or
request a newly allocated endpoint before any private connection.

If the absolute deadline itself stops an incomplete run, do not resume GPU work
under the current authorization. Leave the network volume intact, report the
partial state, and obtain new consent before any further paid execution.

Bootstrap and online preflight compare a SHA-256 fingerprint of the GPU UUID as
well as model, VRAM, driver, CUDA, image, and package facts. If RunPod reallocates
the stopped pod to a different physical GPU, do not combine the acquisitions:
sync the partial run and start a new experiment run/version on one stable device.

## 7. Verified return sync, then cleanup

If the watcher already stopped the pod, restart it and get fresh SSH details.
Then:

```bash
python scripts/runpod/transfer.py \
  --pod-id "$RUNPOD_POD_ID" \
  --allow-endpoint-change \
  --ssh-command 'ssh -i /exact/key root@HOST -p PORT' \
  fetch \
  --run-id final-20260830 \
  --local-output experiments/results/runpod-return/final-20260830
```

The pod first validates all manifests/records/summaries and the existing
`SHA256SUMS`; fetch does not rewrite the completion hash manifest.
`rsync --checksum` returns all three run trees, the runtime manifest, and an
exact frozen Git bundle. It also returns `frozen-token-census.json`, verifies
its SHA against every run manifest, and installs it with mode `0600` at the
ignored canonical census path. The local side revalidates file hashes and structures.
A structurally complete run with task failures remains explicitly non-final.
Raw model strings retain boundary whitespace and non-ASCII content exactly; each
record hashes the UTF-8 bytes of the same stored `raw_response` value. Never
repair a mismatch by trimming or rebuilding hashes.

If `SHA256SUMS` is missing after an independently diagnosed sealing interruption,
`fetch --recover-hashes` is the explicit recovery path. Never use it for a hash
mismatch: rebuilding in that case would mask post-run corruption.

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
- [Qwen 2.5 Coder 7B registry manifest](https://registry.ollama.ai/v2/library/qwen2.5-coder/manifests/7b)
- [Code Llama 7B Instruct registry manifest](https://registry.ollama.ai/v2/library/codellama/manifests/7b-instruct)
- [Llama 3.1 8B registry manifest](https://registry.ollama.ai/v2/library/llama3.1/manifests/8b)
