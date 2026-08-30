#!/usr/bin/env python3
"""One-command Secure Cloud pod setup; never starts scored inference."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.runpod.transfer import (  # noqa: E402
    arm_stop_watcher,
    attest_gpu,
    install_stop_guard,
    parse_ssh_command,
    pin_ssh_host,
    push,
    validate_remote_path,
)


EXPECTED_RUNPODCTL_VERSION = "runpodctl 2.12.0"
MAX_AUTHORIZED_SPEND_USD = 20.0
MIN_UNSPENT_MARGIN_USD = 1.0
STOP_RETRY_RESERVE_HOURS = 2.0
RESULT_SYNC_STORAGE_RESERVE_HOURS = 24.0
NETWORK_STORAGE_USD_PER_GB_MONTH = 0.07
CONTAINER_STORAGE_USD_PER_GB_MONTH = 0.10
BILLING_HOURS_PER_MONTH = 730.0
DEFAULT_CONFIG = Path(__file__).with_name("deployment.env")
REQUIRED = (
    "OLLAMA_VERSION",
    "OLLAMA_INSTALLER_SHA256",
    "RUNPOD_IMAGE_REF",
    "RUNPOD_DATACENTER_ID",
    "RUNPOD_EXPECTED_GPU_COST_USD",
)
ALLOWED_CONFIG_KEYS = frozenset(
    {
        *REQUIRED,
        "RUNPOD_CLOUD_TYPE",
        "RUNPOD_MIN_CUDA_VERSION",
        "RUNPOD_CONTAINER_DISK_GIB",
        "RUNPOD_VOLUME_GIB",
        "RUNPOD_VOLUME_NAME",
        "RUNPOD_WAIT_TIMEOUT",
        "RUNPOD_POD_NAME",
        "MIN_WORKSPACE_GIB",
        "MIN_RAM_GIB",
    }
)
SAFE_CONFIG_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./:@+-]*$")


@dataclass(frozen=True)
class AccountBudget:
    client_balance: float
    current_spend_per_hour: float
    spend_limit: float


@dataclass(frozen=True)
class CostProjection:
    peak_hourly_usd: float
    gpu_usd: float
    container_storage_usd: float
    network_storage_usd: float
    billable_usd: float
    required_balance_usd: float


class CommandError(RuntimeError):
    def __init__(
        self,
        command: list[str],
        completed: subprocess.CompletedProcess[str],
    ):
        self.command = command
        self.stdout = completed.stdout
        self.stderr = completed.stderr
        details = []
        if completed.stderr.strip():
            details.append(f"stderr: {completed.stderr.strip()}")
        if completed.stdout.strip():
            details.append(f"stdout: {completed.stdout.strip()}")
        message = "\n".join(details) or "no command output"
        super().__init__(
            f"command failed ({completed.returncode}): {shlex.join(command)}\n{message}"
        )


def load_config(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(
            f"deployment config is missing: {path}; copy deployment.env.example"
        )
    values: dict[str, str] = {}
    for number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line != raw_line:
            raise ValueError(f"{path}:{number}: surrounding whitespace is forbidden")
        key, separator, value = line.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise ValueError(f"{path}:{number}: expected KEY=value")
        if key not in ALLOWED_CONFIG_KEYS:
            raise ValueError(f"{path}:{number}: unsupported deployment key {key}")
        if key in values:
            raise ValueError(f"{path}:{number}: duplicate key {key}")
        if not SAFE_CONFIG_VALUE.fullmatch(value):
            raise ValueError(
                f"{path}:{number}: {key} contains unsafe or unsupported characters"
            )
        values[key] = value
    missing = [key for key in REQUIRED if not values.get(key)]
    if missing:
        raise ValueError(f"missing deployment values: {', '.join(missing)}")
    if any("<" in value or ">" in value for value in values.values()):
        raise ValueError("deployment config still contains angle-bracket placeholders")
    if values.get("RUNPOD_CLOUD_TYPE", "SECURE") != "SECURE":
        raise ValueError("only RunPod Secure Cloud is authorized")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", values["OLLAMA_VERSION"]):
        raise ValueError("OLLAMA_VERSION must be an exact numeric release")
    if not re.fullmatch(r"[a-f0-9]{64}", values["OLLAMA_INSTALLER_SHA256"]):
        raise ValueError("OLLAMA_INSTALLER_SHA256 must be a lowercase SHA-256")
    for key, minimum in (
        ("RUNPOD_CONTAINER_DISK_GIB", 10),
        ("RUNPOD_VOLUME_GIB", 40),
        ("MIN_WORKSPACE_GIB", 1),
        ("MIN_RAM_GIB", 1),
    ):
        raw = values.get(key)
        if raw is not None and (not raw.isdigit() or int(raw) < minimum):
            raise ValueError(f"{key} must be an integer >= {minimum}")
    expected_cost = _finite_number(
        values["RUNPOD_EXPECTED_GPU_COST_USD"],
        "RUNPOD_EXPECTED_GPU_COST_USD",
    )
    if expected_cost <= 0:
        raise ValueError("RUNPOD_EXPECTED_GPU_COST_USD must be positive")
    image = values["RUNPOD_IMAGE_REF"]
    if image.lower().endswith(":latest") or (
        ":" not in image and "@sha256:" not in image
    ):
        raise ValueError("RUNPOD_IMAGE_REF must use an explicit non-latest tag or digest")
    return values


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{field} must be numeric")
    try:
        parsed = float(value)
    except ValueError as error:
        raise ValueError(f"{field} must be numeric") from error
    if not math.isfinite(parsed):
        raise ValueError(f"{field} must be finite")
    return parsed


def read_api_key(file_descriptor: int | None) -> str:
    """Read the watcher credential from a private FD or the process environment."""

    if file_descriptor is None:
        value = os.environ.get("RUNPOD_API_KEY", "")
    else:
        if file_descriptor < 0:
            raise ValueError("--api-key-fd must be non-negative")
        with os.fdopen(os.dup(file_descriptor), encoding="utf-8") as stream:
            value = stream.read(4097)
        if len(value) > 4096:
            raise ValueError("API key input is unexpectedly large")
    value = value.strip()
    if not value or any(character.isspace() for character in value):
        raise ValueError("a single non-empty RunPod API key is required")
    return value


def run(
    command: list[str],
    *,
    input_text: str | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        input=input_text,
        text=True,
        capture_output=capture,
        check=False,
    )
    if completed.returncode:
        raise CommandError(command, completed)
    return completed


def parse_json_output(value: str, command: str) -> dict[str, object]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"{command} returned invalid JSON") from error
    if not isinstance(parsed, dict) or parsed.get("error"):
        raise ValueError(f"{command} did not return a usable object: {parsed!r}")
    return parsed


def parse_collection_output(value: str, command: str) -> list[object]:
    """Accept current direct-list output and fail closed on unknown shapes."""

    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"{command} returned invalid JSON") from error
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        for key in ("items", "pods", "networkVolumes", "network_volumes"):
            nested = parsed.get(key)
            if isinstance(nested, list):
                return nested
    raise ValueError(f"{command} returned an unsupported collection shape")


def parse_account_budget(value: str) -> AccountBudget:
    """Validate runpodctl 2.12.0's exact account budget fields."""

    account = parse_json_output(value, "runpodctl user")
    required = ("clientBalance", "currentSpendPerHr", "spendLimit")
    missing = [field for field in required if field not in account]
    if missing:
        raise ValueError(
            "runpodctl user lacks required budget fields: " + ", ".join(missing)
        )
    budget = AccountBudget(
        client_balance=_finite_number(account["clientBalance"], "clientBalance"),
        current_spend_per_hour=_finite_number(
            account["currentSpendPerHr"],
            "currentSpendPerHr",
        ),
        spend_limit=_finite_number(account["spendLimit"], "spendLimit"),
    )
    if (
        budget.client_balance < 0
        or budget.current_spend_per_hour < 0
        or budget.spend_limit < 0
    ):
        raise ValueError("RunPod account budget values cannot be negative")
    if budget.client_balance > MAX_AUTHORIZED_SPEND_USD:
        raise ValueError(
            "account balance exceeds the fixed $20 authorization; reduce it "
            "or obtain new consent before launch"
        )
    return budget


def project_cost(
    gpu_cost_per_hour: float,
    hard_stop_hours: int,
    config: dict[str, str],
) -> CostProjection:
    """Project GPU plus storage through stop retry and local result sync."""

    gpu_hours = hard_stop_hours + STOP_RETRY_RESERVE_HOURS
    network_hours = gpu_hours + RESULT_SYNC_STORAGE_RESERVE_HOURS
    container_gib = int(config.get("RUNPOD_CONTAINER_DISK_GIB", "20"))
    network_gib = int(config.get("RUNPOD_VOLUME_GIB", "40"))
    gpu_usd = gpu_cost_per_hour * gpu_hours
    container_storage_usd = (
        container_gib
        * CONTAINER_STORAGE_USD_PER_GB_MONTH
        * gpu_hours
        / BILLING_HOURS_PER_MONTH
    )
    network_storage_usd = (
        network_gib
        * NETWORK_STORAGE_USD_PER_GB_MONTH
        * network_hours
        / BILLING_HOURS_PER_MONTH
    )
    billable = gpu_usd + container_storage_usd + network_storage_usd
    peak_hourly = (
        gpu_cost_per_hour
        + container_gib
        * CONTAINER_STORAGE_USD_PER_GB_MONTH
        / BILLING_HOURS_PER_MONTH
        + network_gib
        * NETWORK_STORAGE_USD_PER_GB_MONTH
        / BILLING_HOURS_PER_MONTH
    )
    return CostProjection(
        peak_hourly_usd=peak_hourly,
        gpu_usd=gpu_usd,
        container_storage_usd=container_storage_usd,
        network_storage_usd=network_storage_usd,
        billable_usd=billable,
        required_balance_usd=billable + MIN_UNSPENT_MARGIN_USD,
    )


def enforce_budget(
    account: AccountBudget,
    projection: CostProjection,
) -> None:
    """Enforce the current balance, optional account limit, and fixed authorization."""

    if projection.required_balance_usd > MAX_AUTHORIZED_SPEND_USD:
        raise ValueError(
            f"projected cost plus reserve ${projection.required_balance_usd:.2f} "
            "exceeds the fixed $20 authorization"
        )
    if projection.required_balance_usd > account.client_balance:
        raise ValueError(
            f"projected cost plus reserve ${projection.required_balance_usd:.2f} "
            f"exceeds available balance ${account.client_balance:.2f}"
        )
    if (
        account.spend_limit > 0
        and projection.peak_hourly_usd > account.spend_limit
    ):
        raise ValueError(
            f"projected hourly spend ${projection.peak_hourly_usd:.2f} exceeds "
            f"account spendLimit ${account.spend_limit:.2f}/h"
        )


def hourly_cost(pod: dict[str, object]) -> float:
    """Read and validate the effective hourly price returned by RunPod."""

    raw = pod.get("adjustedCostPerHr")
    if raw is None:
        raw = pod.get("costPerHr")
    if not isinstance(raw, (int, float, str)):
        raise ValueError("created pod output lacks an hourly cost")
    try:
        value = float(raw)
    except ValueError as error:
        raise ValueError("created pod output has an invalid hourly cost") from error
    if value <= 0:
        raise ValueError("created pod output has a non-positive hourly cost")
    return value


def _exact_resource_id(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError(f"{field} must be a non-empty resource ID")
    return value


def validate_authoritative_pod(
    pod: dict[str, object],
    config: dict[str, str],
    *,
    expected_pod_id: str,
    expected_volume_id: str,
    expected_status: str,
) -> float:
    """Fail closed on the enriched authoritative `runpodctl pod get` payload."""

    if _exact_resource_id(pod.get("id"), "pod.id") != expected_pod_id:
        raise ValueError("authoritative pod ID differs from the requested pod")
    if pod.get("name") != config.get("RUNPOD_POD_NAME", "thesis-overnight"):
        raise ValueError("authoritative pod name differs from the deployment config")
    if pod.get("desiredStatus") != expected_status:
        raise ValueError(
            f"authoritative pod status is {pod.get('desiredStatus')!r}, "
            f"expected {expected_status!r}"
        )

    images = [
        value
        for value in (pod.get("imageName"), pod.get("image"))
        if isinstance(value, str) and value
    ]
    if not images or any(image != config["RUNPOD_IMAGE_REF"] for image in images):
        raise ValueError("authoritative pod image differs from the deployment config")
    if pod.get("gpuCount") != 1:
        raise ValueError("authoritative pod does not have exactly one GPU")

    machine = pod.get("machine")
    if not isinstance(machine, dict):
        raise ValueError("authoritative pod lacks included machine metadata")
    gpu_names = [
        value
        for value in (machine.get("gpuId"), machine.get("gpuDisplayName"))
        if isinstance(value, str) and value
    ]
    if not gpu_names or any(
        value != "NVIDIA GeForce RTX 4090" for value in gpu_names
    ):
        raise ValueError("authoritative machine is not an RTX 4090")
    if machine.get("secureCloud") is not True:
        raise ValueError("authoritative machine is not Secure Cloud")
    if machine.get("dataCenterId") != config["RUNPOD_DATACENTER_ID"]:
        raise ValueError("authoritative machine data center differs from config")

    observed_cost = hourly_cost(pod)
    expected_cost = _finite_number(
        config["RUNPOD_EXPECTED_GPU_COST_USD"],
        "RUNPOD_EXPECTED_GPU_COST_USD",
    )
    if not math.isclose(observed_cost, expected_cost, rel_tol=0.0, abs_tol=0.001):
        raise ValueError(
            f"authoritative pod cost ${observed_cost:.3f}/h differs from "
            f"expected ${expected_cost:.3f}/h"
        )

    if pod.get("containerDiskInGb") != int(
        config.get("RUNPOD_CONTAINER_DISK_GIB", "20")
    ):
        raise ValueError("authoritative container disk size differs from config")
    if pod.get("volumeMountPath") != "/workspace":
        raise ValueError("authoritative volume mount path is not /workspace")
    ports = pod.get("ports")
    if not isinstance(ports, list) or sorted(ports) != ["22/tcp"]:
        raise ValueError("authoritative pod ports differ from SSH-only config")
    if pod.get("networkVolumeId") != expected_volume_id:
        raise ValueError("authoritative top-level network volume ID differs")
    network_volume = pod.get("networkVolume")
    if not isinstance(network_volume, dict):
        raise ValueError("authoritative pod lacks included network volume")
    if _exact_resource_id(
        network_volume.get("id"),
        "networkVolume.id",
    ) != expected_volume_id:
        raise ValueError("authoritative included network volume ID differs")
    if network_volume.get("name") != config.get(
        "RUNPOD_VOLUME_NAME",
        "thesis-overnight",
    ):
        raise ValueError("authoritative network volume name differs from config")
    if network_volume.get("size") != int(config.get("RUNPOD_VOLUME_GIB", "40")):
        raise ValueError("authoritative network volume size differs from config")
    if network_volume.get("dataCenterId") != config["RUNPOD_DATACENTER_ID"]:
        raise ValueError("authoritative network volume data center differs")
    minimum_ram = int(config.get("MIN_RAM_GIB", "24"))
    if not isinstance(pod.get("memoryInGb"), int) or pod["memoryInGb"] < minimum_ram:
        raise ValueError("authoritative pod RAM is below the configured minimum")
    if not isinstance(pod.get("vcpuCount"), int) or pod["vcpuCount"] < 1:
        raise ValueError("authoritative pod lacks a positive vCPU count")
    return observed_cost


def validate_existing_spend(
    account: AccountBudget,
    config: dict[str, str],
    *,
    resume_provisioning: bool,
) -> None:
    if not resume_provisioning:
        if account.current_spend_per_hour != 0:
            raise ValueError("RunPod reports existing hourly spend; refusing launch")
        return
    expected_storage = (
        int(config.get("RUNPOD_VOLUME_GIB", "40"))
        * NETWORK_STORAGE_USD_PER_GB_MONTH
        / BILLING_HOURS_PER_MONTH
    )
    if account.current_spend_per_hour > expected_storage + 0.001:
        raise ValueError(
            "existing hourly spend exceeds the retained network-volume allowance"
        )


def validate_network_volume(
    volume: dict[str, object],
    config: dict[str, str],
    *,
    expected_id: str | None = None,
) -> str:
    volume_id = _exact_resource_id(volume.get("id"), "network volume id")
    if expected_id is not None and volume_id != expected_id:
        raise ValueError("network volume ID differs from the requested volume")
    if volume.get("name") != config.get("RUNPOD_VOLUME_NAME", "thesis-overnight"):
        raise ValueError("network volume name differs from config")
    if volume.get("size") != int(config.get("RUNPOD_VOLUME_GIB", "40")):
        raise ValueError("network volume size differs from config")
    if volume.get("dataCenterId") != config["RUNPOD_DATACENTER_ID"]:
        raise ValueError("network volume data center differs from config")
    return volume_id


def volume_command(config: dict[str, str]) -> list[str]:
    return [
        "runpodctl",
        "network-volume",
        "create",
        "--name",
        config.get("RUNPOD_VOLUME_NAME", "thesis-overnight"),
        "--size",
        config.get("RUNPOD_VOLUME_GIB", "40"),
        "--data-center-id",
        config["RUNPOD_DATACENTER_ID"],
    ]


def create_command(config: dict[str, str], network_volume_id: str) -> list[str]:
    return [
        "runpodctl",
        "pod",
        "create",
        "--name",
        config.get("RUNPOD_POD_NAME", "thesis-overnight"),
        "--cloud-type",
        "SECURE",
        "--gpu-id",
        "NVIDIA GeForce RTX 4090",
        "--gpu-count",
        "1",
        "--image",
        config["RUNPOD_IMAGE_REF"],
        "--data-center-ids",
        config["RUNPOD_DATACENTER_ID"],
        "--min-cuda-version",
        config.get("RUNPOD_MIN_CUDA_VERSION", "12.8"),
        "--container-disk-in-gb",
        config.get("RUNPOD_CONTAINER_DISK_GIB", "20"),
        "--network-volume-id",
        network_volume_id,
        "--volume-mount-path",
        "/workspace",
        "--ports",
        "22/tcp",
        "--ssh",
        "--wait",
        "--wait-timeout",
        config.get("RUNPOD_WAIT_TIMEOUT", "15m"),
    ]


def authoritative_pod(
    pod_id: str,
) -> dict[str, object]:
    return parse_json_output(
        run(
            [
                "runpodctl",
                "pod",
                "get",
                pod_id,
                "--include-machine",
                "--include-network-volume",
            ]
        ).stdout,
        "runpodctl pod get --include-machine --include-network-volume",
    )


def _duration_seconds(value: str) -> float:
    match = re.fullmatch(r"([1-9][0-9]*)([smh])", value)
    if match is None:
        raise ValueError("RUNPOD_WAIT_TIMEOUT must use positive s, m, or h units")
    scale = {"s": 1, "m": 60, "h": 3600}[match.group(2)]
    return int(match.group(1)) * scale


def wait_for_ssh(pod_id: str, timeout: str) -> dict[str, object]:
    deadline = time.monotonic() + _duration_seconds(timeout)
    while True:
        completed = run(["runpodctl", "ssh", "info", pod_id])
        try:
            info = json.loads(completed.stdout)
        except json.JSONDecodeError as error:
            raise ValueError("runpodctl ssh info returned invalid JSON") from error
        if not isinstance(info, dict):
            raise ValueError("runpodctl ssh info returned a non-object")
        if isinstance(info.get("ssh_command"), str) and not info.get("error"):
            return info
        error_message = info.get("error")
        if not isinstance(error_message, str) or not error_message.startswith(
            "pod not ready"
        ):
            raise ValueError(f"runpodctl ssh info failed: {error_message!r}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"SSH did not become ready for pod {pod_id}")
        time.sleep(5)


def require_resume_resources(
    pods: list[object],
    volumes: list[object],
    pod_id: str,
    volume_id: str,
) -> None:
    if len(pods) != 1 or len(volumes) != 1:
        raise ValueError(
            "resume-provisioning requires exactly one existing pod and one volume"
        )
    pod = pods[0]
    volume = volumes[0]
    if not isinstance(pod, dict) or pod.get("id") != pod_id:
        raise ValueError("existing pod does not match --pod-id")
    if not isinstance(volume, dict) or volume.get("id") != volume_id:
        raise ValueError("existing network volume does not match --volume-id")


def stop_after_failure(
    pod_id: str,
    *,
    attempts: int = 12,
    delay_seconds: float = 5.0,
) -> bool:
    """Retry local emergency stop before escalating to a manual command."""

    for attempt in range(1, attempts + 1):
        completed = subprocess.run(
            ["runpodctl", "pod", "stop", pod_id],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            return True
        if attempt < attempts:
            time.sleep(delay_seconds)
    return False


def resource_id_from_error(error: CommandError) -> str:
    for stream in (error.stderr, error.stdout):
        for line in reversed(stream.splitlines()):
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            candidate = value.get("id") if isinstance(value, dict) else None
            if isinstance(candidate, str) and re.fullmatch(
                r"[A-Za-z0-9_-]+",
                candidate,
            ):
                return candidate
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--remote-root", default="/workspace/bachelor-thesis")
    parser.add_argument("--state-root", default="/workspace/runpod-state")
    parser.add_argument("--hard-stop-hours", type=int, default=18)
    parser.add_argument("--resume-provisioning", action="store_true")
    parser.add_argument("--pod-id")
    parser.add_argument("--volume-id")
    parser.add_argument(
        "--api-key-fd",
        type=int,
        help="Read the stop-watcher API key from this file descriptor.",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.hard_stop_hours <= 24:
        raise ValueError("--hard-stop-hours must be between 1 and 24")
    if args.resume_provisioning:
        pod_argument = _exact_resource_id(args.pod_id, "--pod-id")
        volume_argument = _exact_resource_id(args.volume_id, "--volume-id")
    else:
        if args.pod_id is not None or args.volume_id is not None:
            raise ValueError(
                "--pod-id/--volume-id require --resume-provisioning"
            )
        pod_argument = ""
        volume_argument = ""
    config = load_config(args.config)
    remote_root = validate_remote_path(args.remote_root)
    state_root = validate_remote_path(args.state_root)
    volume_create = volume_command(config)
    command = create_command(config, "<network-volume-id>")
    expected_projection = project_cost(
        _finite_number(
            config["RUNPOD_EXPECTED_GPU_COST_USD"],
            "RUNPOD_EXPECTED_GPU_COST_USD",
        ),
        args.hard_stop_hours,
        config,
    )

    if args.dry_run:
        if args.resume_provisioning:
            print(
                shlex.join(
                    [
                        "runpodctl",
                        "pod",
                        "get",
                        pod_argument,
                        "--include-machine",
                        "--include-network-volume",
                    ]
                )
            )
            print(shlex.join(["runpodctl", "pod", "start", pod_argument]))
            print(f"Would wait for SSH on exact stopped pod {pod_argument}.")
            print(f"Would reuse exact network volume {volume_argument}.")
        else:
            print(shlex.join(volume_create))
            print(shlex.join(command))
        print("Port 11434 is intentionally absent; only SSH TCP is exposed.")
        print(
            "Would validate authoritative Secure Cloud/image/GPU/cost/DC/volume/"
            "mount/port fields, install and arm the stop guard, and attest one "
            "RTX 4090 with nominal 24 GB VRAM before any private transfer."
        )
        if not args.resume_provisioning:
            print(
                f"Would create a dedicated "
                f"{config.get('RUNPOD_VOLUME_GIB', '40')} GiB network volume."
            )
        print(
            "Only after GPU attestation would the tracked snapshot plus four "
            f"locked private artifacts move to {remote_root} with SHA-256 checks."
        )
        print(
            f"Would bootstrap Ollama {config['OLLAMA_VERSION']} and arm an "
            f"official stop-API watcher at {args.hard_stop_hours} hours."
        )
        print(
            f"Projected guarded GPU+storage cost: "
            f"${expected_projection.billable_usd:.2f}; required balance with "
            f"reserve: ${expected_projection.required_balance_usd:.2f}."
        )
        print("Would not start model pulls or scored inference.")
        return 0

    api_key = read_api_key(args.api_key_fd)
    version = run(["runpodctl", "version"]).stdout.strip()
    if not version.startswith(EXPECTED_RUNPODCTL_VERSION):
        raise ValueError(
            f"expected {EXPECTED_RUNPODCTL_VERSION}, found {version!r}"
        )
    account = parse_account_budget(run(["runpodctl", "user"]).stdout)
    validate_existing_spend(
        account,
        config,
        resume_provisioning=args.resume_provisioning,
    )
    enforce_budget(account, expected_projection)
    existing_pods = parse_collection_output(
        run(["runpodctl", "pod", "list", "--all"]).stdout,
        "runpodctl pod list --all",
    )
    existing_volumes = parse_collection_output(
        run(["runpodctl", "network-volume", "list"]).stdout,
        "runpodctl network-volume list",
    )
    if args.resume_provisioning:
        require_resume_resources(
            existing_pods,
            existing_volumes,
            pod_argument,
            volume_argument,
        )
    elif existing_pods or existing_volumes:
        raise ValueError(
            "refusing to create resources while any pod or network volume exists"
        )

    pod_id = ""
    volume_id = ""
    may_be_running = False
    completed = False
    try:
        if args.resume_provisioning:
            pod_id = pod_argument
            volume_id = volume_argument
            existing_volume = next(
                item for item in existing_volumes if isinstance(item, dict)
            )
            validate_network_volume(
                existing_volume,
                config,
                expected_id=volume_id,
            )
            stopped = authoritative_pod(pod_id)
            observed_hourly_cost = validate_authoritative_pod(
                stopped,
                config,
                expected_pod_id=pod_id,
                expected_volume_id=volume_id,
                expected_status="EXITED",
            )
            enforce_budget(
                account,
                project_cost(
                    observed_hourly_cost,
                    args.hard_stop_hours,
                    config,
                ),
            )
            may_be_running = True
            run(["runpodctl", "pod", "start", pod_id])
            ssh_info = wait_for_ssh(
                pod_id,
                config.get("RUNPOD_WAIT_TIMEOUT", "15m"),
            )
        else:
            volume = parse_json_output(
                run(volume_create).stdout,
                "runpodctl network-volume create",
            )
            volume_id = validate_network_volume(volume, config)
            command = create_command(config, volume_id)
            try:
                pod_result = run(command)
            except CommandError as error:
                pod_id = resource_id_from_error(error)
                may_be_running = bool(pod_id)
                raise
            pod = parse_json_output(
                pod_result.stdout,
                "runpodctl pod create --wait",
            )
            pod_id = _exact_resource_id(
                pod.get("id"),
                "created pod output id",
            )
            may_be_running = True
            ssh_info = wait_for_ssh(
                pod_id,
                config.get("RUNPOD_WAIT_TIMEOUT", "15m"),
            )

        authoritative = authoritative_pod(pod_id)
        observed_hourly_cost = validate_authoritative_pod(
            authoritative,
            config,
            expected_pod_id=pod_id,
            expected_volume_id=volume_id,
            expected_status="RUNNING",
        )
        enforce_budget(
            account,
            project_cost(observed_hourly_cost, args.hard_stop_hours, config),
        )

        raw_ssh = ssh_info.get("ssh_command")
        if not isinstance(raw_ssh, str):
            raise ValueError("runpodctl ssh info lacks ssh_command")
        ssh = pin_ssh_host(
            parse_ssh_command(raw_ssh),
            pod_id,
            allow_endpoint_change=args.resume_provisioning,
        )

        guard_root = install_stop_guard(ssh, state_root)
        arm_stop_watcher(
            ssh,
            guard_root,
            state_root,
            api_key,
            pod_id,
            args.hard_stop_hours * 3600,
            dry_run=False,
        )
        attest_gpu(ssh, guard_root, state_root)
        push(ssh, remote_root, state_root, dry_run=False)
        bootstrap_script = """
set -eu
remote_root=$1
ollama_version=$2
ollama_installer_sha256=$3
image_ref=$4
data_center=$5
state_root=$6
network_volume_id=$7
hourly_cost_usd=$8
cd "$remote_root"
export OLLAMA_VERSION="$ollama_version"
export OLLAMA_INSTALLER_SHA256="$ollama_installer_sha256"
export RUNPOD_IMAGE_REF="$image_ref"
export RUNPOD_DATACENTER_ID="$data_center"
export RUNPOD_NETWORK_VOLUME_ID="$network_volume_id"
export RUNPOD_HOURLY_COST_USD="$hourly_cost_usd"
export RUNPOD_STATE_ROOT="$state_root"
export RUNPOD_CLOUD_TYPE=SECURE
bash scripts/runpod/bootstrap.sh
"""
        run(
            [
                *ssh.tokens,
                "bash",
                "-s",
                "--",
                remote_root,
                config["OLLAMA_VERSION"],
                config["OLLAMA_INSTALLER_SHA256"],
                config["RUNPOD_IMAGE_REF"],
                config["RUNPOD_DATACENTER_ID"],
                state_root,
                volume_id,
                str(observed_hourly_cost),
            ],
            input_text=bootstrap_script,
        )

        completed = True
        print(f"Pod ready: {pod_id}")
        print(f"Network volume: {volume_id}")
        strict_ssh = shlex.join(ssh.tokens)
        print(f"Pinned SSH: {strict_ssh}")
        print(
            "Next (unscored smoke + lock only): "
            f"{strict_ssh} 'cd {remote_root} && "
            "bash scripts/runpod/preflight_and_freeze.sh --pull-models'"
        )
        print("No scored inference was started.")
        return 0
    finally:
        if pod_id and may_be_running and not completed:
            if stop_after_failure(pod_id):
                print(
                    f"Setup failed after pod creation; requested a safe stop for {pod_id}.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"URGENT: setup failed and automatic stop failed for pod {pod_id}; "
                    f"run `runpodctl pod stop {pod_id}` now.",
                    file=sys.stderr,
                )
        if volume_id and not completed:
            print(
                f"Network volume {volume_id} was retained for inspection; it was not deleted.",
                file=sys.stderr,
            )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from error
