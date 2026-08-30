#!/usr/bin/env python3
"""Capture immutable RunPod runtime facts and write durable run markers."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.request import urlopen


RUNTIME_SCHEMA = "runpod-runtime-v1.0.0"
MARKER_SCHEMA = "runpod-overnight-marker-v1.0.0"
STOP_REQUEST_SCHEMA = "runpod-emergency-stop-v1.0.0"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.runpod.verify_outputs import write_hashes  # noqa: E402


def _command(*args: str) -> str:
    completed = subprocess.run(
        args,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def parse_gpu_csv(value: str) -> dict[str, Any]:
    rows = [line.strip() for line in value.splitlines() if line.strip()]
    if len(rows) != 1:
        raise ValueError(f"expected exactly one GPU, found {len(rows)}")
    fields = [field.strip() for field in rows[0].split(",")]
    if len(fields) != 5:
        raise ValueError("unexpected nvidia-smi GPU query shape")
    name, driver, memory_total, memory_free, gpu_uuid = fields
    if "RTX 4090" not in name:
        raise ValueError(f"expected NVIDIA RTX 4090, found {name!r}")
    total_mib = int(memory_total)
    if not 23_000 <= total_mib <= 26_000:
        raise ValueError(
            f"expected nominal 24 GB VRAM, found {total_mib} MiB"
        )
    return {
        "name": name,
        "driver_version": driver,
        "memory_total_mib": total_mib,
        "memory_free_mib": int(memory_free),
        "fingerprint_sha256": hashlib.sha256(gpu_uuid.encode("utf-8")).hexdigest(),
    }


def parse_cuda_version(value: str) -> str:
    match = re.search(r"CUDA Version:\s*([0-9.]+)", value)
    if match is None:
        raise ValueError("nvidia-smi did not report a CUDA compatibility version")
    return match.group(1)


def _read_json_url(url: str) -> dict[str, Any]:
    with urlopen(url, timeout=10) as response:  # noqa: S310 - fixed localhost URL
        if response.status != 200:
            raise RuntimeError(f"{url} returned HTTP {response.status}")
        value = json.load(response)
    if not isinstance(value, dict):
        raise ValueError(f"{url} returned a non-object JSON response")
    return value


def _memory_total_bytes() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("/proc/meminfo does not expose MemTotal")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _package_versions() -> dict[str, str]:
    return dict(
        sorted(
            (
                (str(distribution.metadata["Name"]), distribution.version)
                for distribution in importlib.metadata.distributions()
                if distribution.metadata.get("Name")
            ),
            key=lambda item: item[0].lower(),
        )
    )


def _atomic_json(path: Path, value: object, *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        if exclusive:
            os.link(temporary, path)
            temporary.unlink()
        else:
            os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_env(path: Path, values: dict[str, str]) -> None:
    lines = []
    for key, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9_./:@+-]+", value):
            raise ValueError(f"{key} contains characters unsafe for runtime.env")
        lines.append(f"export {key}={value}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.writelines(lines)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def capture_runtime(output: Path, env_output: Path) -> dict[str, Any]:
    required = (
        "OLLAMA_VERSION",
        "OLLAMA_MODELS",
        "OLLAMA_INSTALLER_SHA256",
        "RUNPOD_IMAGE_REF",
        "RUNPOD_DATACENTER_ID",
        "RUNPOD_NETWORK_VOLUME_ID",
        "RUNPOD_HOURLY_COST_USD",
    )
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError(f"missing runtime variables: {', '.join(missing)}")
    image_ref = os.environ["RUNPOD_IMAGE_REF"]
    if image_ref.lower().endswith(":latest") or (
        ":" not in image_ref and "@sha256:" not in image_ref
    ):
        raise ValueError("RUNPOD_IMAGE_REF must use an explicit non-latest tag or digest")

    gpu = parse_gpu_csv(
        _command(
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,memory.free,uuid",
            "--format=csv,noheader,nounits",
        )
    )
    cuda_version = parse_cuda_version(_command("nvidia-smi"))
    api_version = _read_json_url("http://127.0.0.1:11434/api/version")
    placement = _read_json_url("http://127.0.0.1:11434/api/ps")
    if not isinstance(placement.get("models"), list):
        raise ValueError("Ollama /api/ps did not expose a models list")
    installed_version = api_version.get("version")
    requested_version = os.environ["OLLAMA_VERSION"].removeprefix("v")
    if installed_version != requested_version:
        raise ValueError(
            f"Ollama API reports {installed_version!r}, expected {requested_version!r}"
        )

    hourly_cost = float(os.environ["RUNPOD_HOURLY_COST_USD"])
    if hourly_cost <= 0:
        raise ValueError("RUNPOD_HOURLY_COST_USD must be positive")
    workspace = shutil.disk_usage("/workspace")
    identity = f"runpod-secure-4090-{gpu['fingerprint_sha256'][:12]}"
    manifest: dict[str, Any] = {
        "schema_version": RUNTIME_SCHEMA,
        "captured_at": datetime.now(UTC).isoformat(),
        "execution_environment_id": identity,
        "cloud_provider": "runpod",
        "cloud_type": "SECURE",
        "hourly_cost_usd": hourly_cost,
        "data_center_id": os.environ["RUNPOD_DATACENTER_ID"],
        "container_image_ref": image_ref,
        "container_template_id": os.environ.get("RUNPOD_TEMPLATE_ID") or None,
        "network_volume_id": os.environ["RUNPOD_NETWORK_VOLUME_ID"],
        "gpu": gpu,
        "cuda_version": cuda_version,
        "memory_total_bytes": _memory_total_bytes(),
        "workspace_total_bytes": workspace.total,
        "workspace_free_bytes": workspace.free,
        "python_version": platform.python_version(),
        "python_package_versions": _package_versions(),
        "requirements_sha256": _sha256(REPOSITORY_ROOT / "requirements.txt"),
        "ollama_version": installed_version,
        "ollama_installer_sha256": os.environ["OLLAMA_INSTALLER_SHA256"],
        "ollama_host": "http://127.0.0.1:11434",
        "ollama_models": os.environ["OLLAMA_MODELS"],
        "ollama_placement_api_verified": True,
    }
    stable_gpu = {
        "name": gpu["name"],
        "driver_version": gpu["driver_version"],
        "memory_total_mib": gpu["memory_total_mib"],
        "fingerprint_sha256": gpu["fingerprint_sha256"],
    }
    stable_keys = {
        "schema_version",
        "cloud_provider",
        "cloud_type",
        "hourly_cost_usd",
        "data_center_id",
        "container_image_ref",
        "container_template_id",
        "network_volume_id",
        "cuda_version",
        "memory_total_bytes",
        "python_version",
        "python_package_versions",
        "requirements_sha256",
        "ollama_version",
        "ollama_installer_sha256",
        "ollama_host",
        "ollama_models",
        "ollama_placement_api_verified",
    }
    if output.exists():
        existing = json.loads(output.read_text(encoding="utf-8"))
        existing_gpu = existing.get("gpu")
        if not isinstance(existing_gpu, dict):
            raise ValueError("existing runtime manifest has invalid GPU metadata")
        existing_stable_gpu = {
            key: existing_gpu.get(key) for key in stable_gpu
        }
        if (
            {key: existing.get(key) for key in stable_keys}
            != {key: manifest.get(key) for key in stable_keys}
            or existing_stable_gpu != stable_gpu
        ):
            raise ValueError(
                f"existing runtime manifest differs from current runtime: {output}"
            )
        manifest = existing
        identity = str(existing["execution_environment_id"])
    else:
        _atomic_json(output, manifest, exclusive=True)

    runtime_env = {
        "OLLAMA_HOST": "http://127.0.0.1:11434",
        "OLLAMA_MODELS": os.environ["OLLAMA_MODELS"],
        "OLLAMA_VERSION": os.environ["OLLAMA_VERSION"].removeprefix("v"),
        "OLLAMA_INSTALLER_SHA256": os.environ["OLLAMA_INSTALLER_SHA256"],
        "OLLAMA_MODEL_1": "qwen2.5-coder:7b",
        "OLLAMA_MODEL_2": "codellama:7b-instruct",
        "OLLAMA_MODEL_3": "llama3.1:8b",
        "EXPERIMENT_ENVIRONMENT_ID": identity,
        "CLOUD_PROVIDER": "runpod",
        "CLOUD_REGION": os.environ["RUNPOD_DATACENTER_ID"],
        "CLOUD_VM_SKU": "NVIDIA_GeForce_RTX_4090",
        "CLOUD_PURCHASE_MODEL": "secure-on-demand",
        "RUNPOD_HOURLY_COST_USD": os.environ["RUNPOD_HOURLY_COST_USD"],
        "RUNPOD_IMAGE_REF": image_ref,
        "RUNPOD_DATACENTER_ID": os.environ["RUNPOD_DATACENTER_ID"],
        "RUNPOD_NETWORK_VOLUME_ID": os.environ["RUNPOD_NETWORK_VOLUME_ID"],
        "RUNPOD_CLOUD_TYPE": "SECURE",
        "RUNPOD_RUNTIME_MANIFEST": str(output),
    }
    template_id = os.environ.get("RUNPOD_TEMPLATE_ID")
    if template_id:
        runtime_env["RUNPOD_TEMPLATE_ID"] = template_id
    _atomic_env(env_output, runtime_env)
    return manifest


def write_marker(path: Path, status: str, run_id: str, message: str) -> None:
    if status not in {"running", "complete", "failed"}:
        raise ValueError(f"invalid marker status: {status}")
    _atomic_json(
        path,
        {
            "schema_version": MARKER_SCHEMA,
            "run_id": run_id,
            "status": status,
            "message": message,
            "updated_at": datetime.now(UTC).isoformat(),
        },
    )


def write_stop_request(path: Path, run_id: str, message: str) -> None:
    """Publish an emergency stop signal without claiming the run was sealed."""

    try:
        _atomic_json(
            path,
            {
                "schema_version": STOP_REQUEST_SCHEMA,
                "run_id": run_id,
                "message": message,
                "requested_at": datetime.now(UTC).isoformat(),
            },
        )
    except OSError:
        reserve = path.parent / ".stop-request-reserve.json"
        if not reserve.is_file():
            raise
        os.replace(reserve, path)


def seal_run(
    run_root: Path,
    terminal_path: Path,
    stop_request_path: Path,
    status: str,
    run_id: str,
    message: str,
) -> None:
    """Hash and fsync the run before publishing its watcher-visible marker."""

    try:
        write_marker(run_root / "seal.json", status, run_id, message)
        write_hashes(run_root)
        if hasattr(os, "sync"):
            os.sync()
    except BaseException as error:
        write_stop_request(
            stop_request_path,
            run_id,
            f"run sealing failed: {type(error).__name__}",
        )
        if hasattr(os, "sync"):
            os.sync()
        raise
    write_marker(terminal_path, status, run_id, message)


def show_status(state_dir: Path, runs_root: Path, tail_lines: int) -> None:
    marker = state_dir / "terminal.json"
    running = state_dir / "running.json"
    candidates = [path for path in (marker, running) if path.exists()]
    selected = max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None
    if selected is not None:
        print(selected.read_text(encoding="utf-8").rstrip())
    else:
        print("No marker found.")
    retry_status = state_dir / "stop-retry.json"
    if retry_status.exists():
        print("\n== stop retry alert ==")
        print(retry_status.read_text(encoding="utf-8").rstrip())
    for progress in sorted(runs_root.glob("*/*/progress.json")):
        label = progress.parent.relative_to(runs_root).as_posix()
        print(f"\n== {label} ==")
        print(progress.read_text(encoding="utf-8").rstrip())
    log_path = state_dir / "overnight.log"
    if log_path.exists() and tail_lines:
        print(f"\n== last {tail_lines} log lines ==")
        print("\n".join(log_path.read_text(encoding="utf-8").splitlines()[-tail_lines:]))


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    capture = subparsers.add_parser("capture")
    capture.add_argument("--output", type=Path, required=True)
    capture.add_argument("--env-output", type=Path, required=True)

    marker = subparsers.add_parser("marker")
    marker.add_argument("--path", type=Path, required=True)
    marker.add_argument("--status", required=True)
    marker.add_argument("--run-id", required=True)
    marker.add_argument("--message", required=True)

    seal = subparsers.add_parser("seal")
    seal.add_argument("--run-root", type=Path, required=True)
    seal.add_argument("--terminal-path", type=Path, required=True)
    seal.add_argument("--stop-request-path", type=Path, required=True)
    seal.add_argument("--status", required=True)
    seal.add_argument("--run-id", required=True)
    seal.add_argument("--message", required=True)

    status = subparsers.add_parser("status")
    status.add_argument("--state-dir", type=Path, required=True)
    status.add_argument("--runs-root", type=Path, required=True)
    status.add_argument("--tail", type=int, default=30)

    args = parser.parse_args()
    if args.command == "capture":
        manifest = capture_runtime(args.output, args.env_output)
        print(json.dumps(manifest, indent=2, sort_keys=True))
    elif args.command == "marker":
        write_marker(args.path, args.status, args.run_id, args.message)
    elif args.command == "seal":
        seal_run(
            args.run_root,
            args.terminal_path,
            args.stop_request_path,
            args.status,
            args.run_id,
            args.message,
        )
    else:
        show_status(args.state_dir, args.runs_root, args.tail)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1) from error
