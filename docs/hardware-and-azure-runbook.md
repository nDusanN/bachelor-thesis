# Hardware preflight and Azure fallback runbook

This runbook is operational support, not a separate thesis contribution. No
Azure resource is provisioned by this repository. Freeze the three-model matrix
and a measured p90 cost estimate **before** creating a VM.

## Hardware decision boundary

Known candidate machines:

| Environment | Known capacity | Current interpretation |
|---|---|---|
| Overnight work PC | NVIDIA T400 4 GB, 384 CUDA cores, 80 GB/s, 30 W; 128 GB RAM | Candidate only after placement smoke; model weights plus 8k KV cache may exceed VRAM and partially offload to CPU |
| MacBook Air M2 | 8 GB unified RAM; 70 GiB free | Development-only by default. A `llama3:latest` 4.7 GB median-sample run at 8k context exceeded 6 minutes, loaded as 6.1 GB, and induced 4.15 GB swap |
| Azure PAYG fallback | `Standard_NC4as_T4_v3`, Linux, 1× T4 16 GB | Primary cloud fallback; author-provided West Europe retail snapshot is about **$0.658/hour**, to be rechecked before creation |

CPU and OS for the work PC are not yet recorded. Online preflight records them
automatically. The Mac observation is diagnostic, not comparable benchmark
evidence, because it was not run through the frozen hardware config.

**Scientific rule:** all cells entering one paired/final comparison must run on
one fixed hardware and software environment: same VM SKU/host class, OS, NVIDIA
driver, Ollama version, Python packages, exact model tags/digests/quantization,
context, output cap, seed, prompt, preprocessor and warm-up policy. Do not mix
Mac, work-PC and Azure rows. Do not interpret cross-hardware latency differences
as model effects.

## Matched hardware smoke

`hardware_benchmark.yaml` deterministically selects exactly one syntax-valid
`short`, `medium` and `long` program from the **non-scored calibration pool** by
frozen seed. The manifest records their IDs and source hashes. Predictions are
persisted for timing/placement diagnosis but are never matched to references and
no TP/FP/FN/F1 is computed. This prevents benchmark-result inspection before
the experiment lock is frozen. It uses the same three model slots, 8192 context,
1536 output cap, seed 42, decoding settings and one warm-up as the main matrix.
Its `summary.json` therefore reports `final_metrics_ready=false` by design, not
as a failed hardware smoke.

On every machine, create the same `.env` with exact tags and install the pinned
requirements. Use a **fresh run directory name per machine**; the examples below
are portable across Windows PowerShell, Linux and macOS:

```text
python cli.py preflight experiments/configs/hardware_benchmark.yaml --output experiments/results/hardware-preflight-<machine>.json
python cli.py run experiments/configs/hardware_benchmark.yaml --run-dir experiments/results/hardware-<machine>
```

The online preflight must show identical selected hashes, model digest,
quantization, decoding settings and contract hashes.

After placing two or more result directories on one controlled machine:

```text
python cli.py hardware-report \
  experiments/results/hardware-t400 \
  experiments/results/hardware-azure-t4 \
  --output experiments/results/hardware-feasibility.json
```

The command refuses mismatched samples, model digests/quantization, software,
context/output settings, warm-up or schedule. It reports:

- GPU name/driver and total/free dedicated VRAM when `nvidia-smi` exposes it;
- whether model weights alone exceed detected VRAM;
- actual Ollama `/api/ps` processor placement (`gpu`, `cpu`, or
  `partial_gpu_cpu`) and median model VRAM fraction;
- per-machine p50/p90 latency marked **diagnostic only**.

Choose the final environment from capacity, stability, expected duration and
cost. Then run every final paired condition there. The Mac can remain the
development/test machine.

Before creating Azure resources, freeze the model matrix and a conservative
compute ceiling using the slowest completed matched local smoke (or another
explicitly documented upper-bound assumption) multiplied by `$0.658/h`. This is
the authorization/budget gate, not a claim about T4 speed. After provisioning,
run the same three-sample Azure smoke and replace the operational p50/p90
estimate before scored inference; no model, condition, metric, or statistical
choice may change.

If Azure is selected, finalize and commit
`experiments/experiment-lock-v1.json` on that exact VM/runtime after the smoke
and before the first scored call, following the
[freeze checklist](checklista-zamrzavanja-eksperimenta.md).

Set the final VM identity in its ignored `.env` so the lock can reject another
SKU or acquisition mode:

```text
EXPERIMENT_ENVIRONMENT_ID=azure-nc4as-t4-v3-final-v1
CLOUD_PROVIDER=azure
CLOUD_REGION=westeurope
CLOUD_VM_SKU=Standard_NC4as_T4_v3
CLOUD_PURCHASE_MODEL=on_demand
```

## Runtime and cost estimate

After the measured hardware smoke on the chosen final environment:

```text
python cli.py estimate \
  experiments/results/hardware-benchmark \
  experiments/configs/rq1_model_comparison.yaml \
  experiments/configs/rq2_zero_vs_few.yaml \
  experiments/configs/rq3_raw_vs_static.yaml \
  experiments/configs/stability_subset.yaml \
  experiments/configs/ablation_context_reduction.yaml \
  --hourly-rate-usd 0.658 \
  --output experiments/results/final-execution-estimate.json
```

The estimator rejects different decoding or warm-up settings and extrapolates
both measured p50 and p90 latency by model slot. Use the p90 total for scheduling
and budget. Compute cost excludes managed disks, public IP, egress, tax and
future price changes.

At the author-provided `$0.658/h` snapshot:

| Alert | Approximate compute hours |
|---:|---:|
| $15 | 22.80 h |
| $25 | 37.99 h |
| $40 | 60.79 h |

Recheck the live PAYG price and selected currency immediately before provisioning.

## Azure preflight (no provisioning)

The following uses Azure CLI in Bash or Azure Cloud Shell. Select the intended
subscription explicitly:

```bash
python scripts/azure/preflight.py \
  --subscription "<subscription-id>" \
  --location westeurope \
  --sku Standard_NC4as_T4_v3 \
  --hourly-rate-usd 0.658 \
  --output experiments/results/azure-preflight.json
```

The script is read-only, exits nonzero on missing family/total quota or SKU
restriction, and writes the raw Azure evidence. Its underlying checks are:

```bash
az login
az account set --subscription "<subscription-id>"
az account show --query "{name:name,id:id,tenant:tenantId}" -o json

az vm list-usage --location westeurope -o table
az vm list-skus --location westeurope --size Standard_NC4as_T4_v3 --all \
  --query "[].{name:name,restrictions:restrictions}" -o json
```

Confirm both total regional vCPU quota and `NCasT4_v3` family quota permit four
vCPUs, and that the SKU has no current West Europe restriction. Quota approval
does not guarantee spot or on-demand capacity. If quota is zero, request the
minimum family quota before creating anything.

## Budget alerts and hard stop

Create one dedicated resource group and a monthly $40 budget with actual-cost
notifications at 37.5%, 62.5% and 100%—exactly $15, $25 and $40. Azure CLI
notification syntax changes between releases; verify the generated budget in
Cost Management after creation:

```bash
az consumption budget create \
  --budget-name thesis-gpu-40 \
  --amount 40 \
  --category cost \
  --time-grain Monthly \
  --resource-group "<resource-group>" \
  --start-date "<first-day-of-current-month>" \
  --end-date "<first-day-after-budget-period>" \
  --notifications '{
    "Actual_GreaterThan_37_5_Percent":{
      "enabled":true,"operator":"GreaterThan","threshold":37.5,
      "contactEmails":["<author-email>"]
    },
    "Actual_GreaterThan_62_5_Percent":{
      "enabled":true,"operator":"GreaterThan","threshold":62.5,
      "contactEmails":["<author-email>"]
    },
    "Actual_GreaterThan_100_Percent":{
      "enabled":true,"operator":"GreaterThan","threshold":100,
      "contactEmails":["<author-email>"]
    }
  }'
```

Budget alerts are delayed notifications, **not** a hard spending cap. Before the
run, schedule Azure auto-shutdown beyond the measured p90 window:

```bash
az vm auto-shutdown \
  --resource-group "<resource-group>" \
  --name "<vm-name>" \
  --time "<HHMM-UTC>"
```

At completion, failure, $40 alert, or the planned hard-stop time, deallocate from
Azure—not merely inside Ubuntu:

```bash
az vm deallocate --resource-group "<resource-group>" --name "<vm-name>"
az vm get-instance-view --resource-group "<resource-group>" --name "<vm-name>" \
  --query "instanceView.statuses[?starts_with(code,'PowerState')].displayStatus" \
  -o tsv
```

Only `VM deallocated` stops compute billing. Managed disks and static networking
can still incur charges.

## Minimal on-demand VM setup

Use a dedicated resource group, Standard public IP, and an NSG that permits SSH
only from the operator's known CIDR. Do not open port 11434; Ollama should remain
bound to loopback and be reached through SSH if needed.

```bash
RG="<resource-group>"
VM="<vm-name>"
ADMIN_CIDR="<trusted-public-ip>/32"

az vm image list --location westeurope --publisher Canonical \
  --offer 0001-com-ubuntu-server-jammy --sku 22_04-lts-gen2 --all -o table
az vm extension image list-versions --location westeurope \
  --publisher Microsoft.HpcCompute --name NvidiaGpuDriverLinux -o table

az group create --name "$RG" --location westeurope
az network nsg create --resource-group "$RG" --name thesis-nsg
az network nsg rule create --resource-group "$RG" --nsg-name thesis-nsg \
  --name ssh-from-author --priority 100 \
  --source-address-prefixes "$ADMIN_CIDR" \
  --destination-port-ranges 22 --access Allow --protocol Tcp

IMAGE_URN="<freeze-an-exact-Ubuntu-22.04-image-URN-version>"
NVIDIA_EXT_VERSION="<freeze-an-exact-extension-version>"

az vm create --resource-group "$RG" --name "$VM" \
  --location westeurope --size Standard_NC4as_T4_v3 \
  --image "$IMAGE_URN" --admin-username azureuser \
  --ssh-key-values "<public-key-path>" \
  --os-disk-size-gb 128 --storage-sku Premium_LRS \
  --public-ip-sku Standard --nsg thesis-nsg

az vm extension set --resource-group "$RG" --vm-name "$VM" \
  --publisher Microsoft.HpcCompute --name NvidiaGpuDriverLinux \
  --version "$NVIDIA_EXT_VERSION"
```

After the extension finishes, reboot once, reconnect, and verify:

```bash
nvidia-smi
sudo apt-get update
sudo apt-get install -y ca-certificates curl git jq python3-venv
curl -fsSL https://ollama.com/install.sh -o /tmp/install-ollama.sh
OLLAMA_VERSION="<freeze-version>" sh /tmp/install-ollama.sh
ollama --version
systemctl status ollama --no-pager
ss -ltn | grep 11434  # must show loopback, not 0.0.0.0
```

Clone only the tracked platform, create a venv, install `requirements.txt`, and
pull the already frozen exact model tags. Run online preflight and compare its
Ollama version, digest, quantization and NVIDIA driver against the approved
condition before any full experiment.

Managed disks are encrypted at rest by Azure by default. Use SSH/SCP or SFTP for
the authorized transfer; do not expose Ollama or an unauthenticated file service.
Authorization to process the anonymized student code on Azure is
**author-reported**; no documentary approval details are currently stored in
this repository. This runbook does not add a separate anonymization or compliance
subsystem.

## On-demand versus Spot

| Option | Cost | Reliability | Use |
|---|---|---|---|
| PAYG on-demand | About $0.658/h at the supplied snapshot | Capacity can still vary, but no price eviction | Preferred final environment |
| Spot | Usually cheaper; price/availability vary | Can be evicted at any time | Optional feasibility or final run only if the entire comparable matrix uses the same fixed Spot SKU/runtime and interruptions are accepted |

For Spot, use `--priority Spot --eviction-policy Deallocate` and a deliberate
maximum price when creating the same SKU. Never mix Spot and on-demand result
rows. The runner's immutable manifest, per-task atomic records, checkpoints and
`--resume` are suitable for interruption, but eviction can delay reallocation
and invalidate latency interpretation around restarts. On-demand is therefore
the recommended final condition.

## Output retrieval and deletion

On the VM, archive only the run artifacts and compute a hash:

```bash
tar -C "<repo>" -czf thesis-results.tgz experiments/results
sha256sum thesis-results.tgz > thesis-results.tgz.sha256
```

Download both files over SSH/SCP. Verify locally with `sha256sum -c` on Linux,
`shasum -a 256` on macOS, or `Get-FileHash -Algorithm SHA256` in PowerShell;
validate each manifest/record through `python cli.py analyze`, and only then
deallocate.

After verified download, delete the complete dedicated resource group:

```bash
az vm deallocate --resource-group "$RG" --name "$VM"
az group delete --name "$RG" --yes
az group wait --name "$RG" --deleted
az group exists --name "$RG"  # must print false
```

Confirm the VM, disks, public IP, NIC and NSG are gone in the portal/CLI. Keep no
cloud resource merely for convenience after the authorized run.
