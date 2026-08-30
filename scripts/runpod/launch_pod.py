#!/usr/bin/env python3
"""One-command Secure Cloud pod setup; never starts scored inference."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.runpod.transfer import (  # noqa: E402
    arm_stop_watcher,
    install_stop_guard,
    parse_ssh_command,
    push,
    validate_remote_path,
)


EXPECTED_RUNPODCTL_VERSION = "runpodctl 2.12.0"
MAX_ACCOUNT_BALANCE_USD = 20.0
MAX_AUTOMATED_COMPUTE_USD = 18.0
DEFAULT_CONFIG = Path(__file__).with_name("deployment.env")
REQUIRED = (
    "OLLAMA_VERSION",
    "OLLAMA_INSTALLER_SHA256",
    "RUNPOD_IMAGE_REF",
    "RUNPOD_DATACENTER_ID",
)


class CommandError(RuntimeError):
    def __init__(
        self,
        command: list[str],
        completed: subprocess.CompletedProcess[str],
    ):
        self.command = command
        self.stdout = completed.stdout
        self.stderr = completed.stderr
        message = completed.stderr.strip() or completed.stdout.strip()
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
        key, separator, value = line.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise ValueError(f"{path}:{number}: expected KEY=value")
        if key in values:
            raise ValueError(f"{path}:{number}: duplicate key {key}")
        values[key] = value
    missing = [key for key in REQUIRED if not values.get(key)]
    if missing:
        raise ValueError(f"missing deployment values: {', '.join(missing)}")
    if any("<" in value or ">" in value for value in values.values()):
        raise ValueError("deployment config still contains angle-bracket placeholders")
    image = values["RUNPOD_IMAGE_REF"]
    if image.lower().endswith(":latest") or (
        ":" not in image and "@sha256:" not in image
    ):
        raise ValueError("RUNPOD_IMAGE_REF must use an explicit non-latest tag or digest")
    return values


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


def volume_command(config: dict[str, str]) -> list[str]:
    return [
        "runpodctl",
        "network-volume",
        "create",
        "--name",
        config.get("RUNPOD_VOLUME_NAME", "thesis-overnight"),
        "--size",
        config.get("RUNPOD_VOLUME_GIB", "80"),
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


def stop_after_failure(pod_id: str) -> bool:
    completed = subprocess.run(
        ["runpodctl", "pod", "stop", pod_id],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0


def resource_id_from_error(error: CommandError) -> str:
    for line in reversed(error.stderr.splitlines()):
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        candidate = value.get("id") if isinstance(value, dict) else None
        if isinstance(candidate, str) and re.fullmatch(r"[A-Za-z0-9_-]+", candidate):
            return candidate
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--remote-root", default="/workspace/bachelor-thesis")
    parser.add_argument("--state-root", default="/workspace/runpod-state")
    parser.add_argument("--hard-stop-hours", type=int, default=12)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.hard_stop_hours <= 24:
        raise ValueError("--hard-stop-hours must be between 1 and 24")
    config = load_config(args.config)
    remote_root = validate_remote_path(args.remote_root)
    state_root = validate_remote_path(args.state_root)
    volume_create = volume_command(config)
    command = create_command(config, "<network-volume-id>")

    if args.dry_run:
        print(shlex.join(volume_create))
        print(shlex.join(command))
        print("Port 11434 is intentionally absent; only SSH TCP is exposed.")
        print(
            f"Would create a dedicated {config.get('RUNPOD_VOLUME_GIB', '80')} GiB "
            f"network volume, then transfer the tracked snapshot plus four locked private "
            f"artifacts to {remote_root} and verify SHA-256."
        )
        print(
            f"Would bootstrap Ollama {config['OLLAMA_VERSION']} and arm an "
            f"official stop-API watcher at {args.hard_stop_hours} hours."
        )
        print("Would not start model pulls or scored inference.")
        return 0

    api_key = os.environ.get("RUNPOD_API_KEY")
    if not api_key:
        raise ValueError(
            "RUNPOD_API_KEY must be exported for the one-command launch and "
            "detached stop watcher; it is never written or printed"
        )
    version = run(["runpodctl", "version"]).stdout.strip()
    if not version.startswith(EXPECTED_RUNPODCTL_VERSION):
        raise ValueError(
            f"expected {EXPECTED_RUNPODCTL_VERSION}, found {version!r}"
        )
    run(["runpodctl", "user"])
    existing_pods = parse_collection_output(
        run(["runpodctl", "pod", "list", "--all"]).stdout,
        "runpodctl pod list --all",
    )
    existing_volumes = parse_collection_output(
        run(["runpodctl", "network-volume", "list"]).stdout,
        "runpodctl network-volume list",
    )
    if existing_pods or existing_volumes:
        raise ValueError(
            "refusing to create resources while any pod or network volume exists"
        )

    pod_id = ""
    volume_id = ""
    completed = False
    try:
        volume = parse_json_output(
            run(volume_create).stdout,
            "runpodctl network-volume create",
        )
        raw_volume_id = volume.get("id")
        if not isinstance(raw_volume_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]+", raw_volume_id
        ):
            raise ValueError("created network volume output lacks a valid id")
        volume_id = raw_volume_id
        command = create_command(config, volume_id)
        try:
            pod_result = run(command)
        except CommandError as error:
            pod_id = resource_id_from_error(error)
            raise
        pod = parse_json_output(
            pod_result.stdout,
            "runpodctl pod create --wait",
        )
        raw_id = pod.get("id")
        if not isinstance(raw_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", raw_id):
            raise ValueError("created pod output lacks a valid id")
        pod_id = raw_id
        actual_image = pod.get("image")
        if actual_image is not None and actual_image != config["RUNPOD_IMAGE_REF"]:
            raise ValueError(
                f"created pod image {actual_image!r} differs from configured image"
            )
        observed_hourly_cost = hourly_cost(pod)
        projected_compute = observed_hourly_cost * args.hard_stop_hours
        if projected_compute > MAX_AUTOMATED_COMPUTE_USD:
            raise ValueError(
                f"guarded compute projection ${projected_compute:.2f} exceeds "
                f"${MAX_AUTOMATED_COMPUTE_USD:.2f}; hard account cap is "
                f"${MAX_ACCOUNT_BALANCE_USD:.2f}"
            )

        ssh_info = parse_json_output(
            run(["runpodctl", "ssh", "info", pod_id]).stdout,
            "runpodctl ssh info",
        )
        raw_ssh = ssh_info.get("ssh_command")
        if not isinstance(raw_ssh, str):
            raise ValueError("runpodctl ssh info lacks ssh_command")
        ssh = parse_ssh_command(raw_ssh)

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
        print(f"SSH: {raw_ssh}")
        print(
            "Next (unscored smoke + lock only): "
            f"{raw_ssh} 'cd {remote_root} && "
            "bash scripts/runpod/preflight_and_freeze.sh --pull-models'"
        )
        print("No scored inference was started.")
        return 0
    finally:
        if pod_id and not completed:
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
