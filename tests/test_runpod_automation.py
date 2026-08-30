from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.runpod import launch_pod, runtime_state, transfer, verify_outputs
from src.reviewer import preflight


ROOT = Path(__file__).resolve().parents[1]


def test_exact_runpod_ssh_command_is_parsed_without_eval():
    parsed = transfer.parse_ssh_command(
        "ssh -i '/tmp/test key' root@203.0.113.10 -p 2222"
    )
    assert parsed.destination == "root@203.0.113.10"
    assert parsed.tokens == (
        "ssh",
        "-i",
        "/tmp/test key",
        "root@203.0.113.10",
        "-p",
        "2222",
    )
    assert parsed.remote_shell == "ssh -i '/tmp/test key' -p 2222"

    with pytest.raises(ValueError, match="remote command"):
        transfer.parse_ssh_command("ssh root@example.test uname -a")
    with pytest.raises(ValueError, match="under /workspace"):
        transfer.validate_remote_path("/tmp/results")


def test_launch_dry_run_exposes_only_ssh_and_never_calls_runpodctl(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    config = tmp_path / "deployment.env"
    config.write_text(
        "\n".join(
            (
                "OLLAMA_VERSION=0.11.0",
                "OLLAMA_INSTALLER_SHA256=" + "a" * 64,
                "RUNPOD_IMAGE_REF=runpod/pytorch:test-pinned",
                "RUNPOD_DATACENTER_ID=EU-TEST-1",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv",
        ["launch_pod.py", "--config", str(config), "--dry-run"],
    )
    monkeypatch.setattr(
        launch_pod,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("dry-run called runpodctl")
        ),
    )
    assert launch_pod.main() == 0
    output = capsys.readouterr().out
    assert "network-volume create" in output
    assert "--network-volume-id '<network-volume-id>'" in output
    assert "--cloud-type SECURE" in output
    assert "--gpu-id 'NVIDIA GeForce RTX 4090'" in output
    assert "--ports 22/tcp" in output
    assert "11434" in output and "intentionally absent" in output
    assert "Would not start model pulls or scored inference." in output


def test_runtime_capture_records_image_cuda_gpu_and_loopback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    outputs = {
        (
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,memory.free,uuid",
            "--format=csv,noheader,nounits",
        ): "NVIDIA GeForce RTX 4090, 570.1, 24564, 24000, GPU-secret-id",
        ("nvidia-smi",): (
            "NVIDIA-SMI 570.1 Driver Version: 570.1 CUDA Version: 12.8"
        ),
    }
    monkeypatch.setattr(runtime_state, "_command", lambda *args: outputs[args])
    monkeypatch.setattr(
        runtime_state,
        "_read_json_url",
        lambda url: {"version": "0.11.0"}
        if url.endswith("/api/version")
        else {"models": []},
    )
    monkeypatch.setattr(runtime_state, "_memory_total_bytes", lambda: 64 * 2**30)
    monkeypatch.setattr(
        runtime_state.shutil,
        "disk_usage",
        lambda _path: shutil._ntuple_diskusage(100 * 2**30, 10, 90 * 2**30),
    )
    monkeypatch.setenv("OLLAMA_VERSION", "0.11.0")
    monkeypatch.setenv("OLLAMA_INSTALLER_SHA256", "a" * 64)
    monkeypatch.setenv("OLLAMA_MODELS", "/workspace/ollama/models")
    monkeypatch.setenv("RUNPOD_IMAGE_REF", "runpod/pytorch:pinned")
    monkeypatch.setenv("RUNPOD_DATACENTER_ID", "EU-TEST-1")
    monkeypatch.setenv("RUNPOD_NETWORK_VOLUME_ID", "volume-test")
    monkeypatch.setenv("RUNPOD_HOURLY_COST_USD", "0.74")

    output = tmp_path / "runtime.json"
    env_output = tmp_path / "runtime.env"
    manifest = runtime_state.capture_runtime(output, env_output)
    assert manifest["gpu"]["name"] == "NVIDIA GeForce RTX 4090"
    assert manifest["gpu"]["memory_total_mib"] == 24564
    assert manifest["gpu"]["fingerprint_sha256"] != "GPU-secret-id"
    assert manifest["cuda_version"] == "12.8"
    assert manifest["container_image_ref"] == "runpod/pytorch:pinned"
    assert manifest["network_volume_id"] == "volume-test"
    assert manifest["hourly_cost_usd"] == pytest.approx(0.74)
    assert manifest["ollama_host"] == "http://127.0.0.1:11434"
    assert manifest["ollama_installer_sha256"] == "a" * 64
    assert manifest["python_package_versions"]["pytest"]
    assert len(manifest["requirements_sha256"]) == 64
    assert "GPU-secret-id" not in output.read_text(encoding="utf-8")
    runtime_env = env_output.read_text(encoding="utf-8")
    assert "CLOUD_PROVIDER=runpod" in runtime_env
    assert "RUNPOD_IMAGE_REF=runpod/pytorch:pinned" in runtime_env

    outputs[
        (
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,memory.free,uuid",
            "--format=csv,noheader,nounits",
        )
    ] = "NVIDIA GeForce RTX 4090, 570.1, 24564, 23900, GPU-other-id"
    with pytest.raises(ValueError, match="differs from current runtime"):
        runtime_state.capture_runtime(output, env_output)


def test_private_transfer_allowlist_matches_lock():
    lock = json.loads(
        (ROOT / "experiments/experiment-lock-v1.json").read_text(encoding="utf-8")
    )
    locked = {item["path"] for item in lock["private_artifacts"]}
    allowlisted = {
        line
        for line in (
            ROOT / "scripts/runpod/private-artifacts.txt"
        ).read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    }
    assert allowlisted == locked
    assert all("secret" not in path.lower() for path in allowlisted)


def test_runtime_manifest_rejects_latest_image(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OLLAMA_VERSION", "0.11.0")
    monkeypatch.setenv("OLLAMA_INSTALLER_SHA256", "a" * 64)
    monkeypatch.setenv("OLLAMA_MODELS", "/workspace/ollama/models")
    monkeypatch.setenv("RUNPOD_IMAGE_REF", "runpod/pytorch:latest")
    monkeypatch.setenv("RUNPOD_DATACENTER_ID", "EU-TEST-1")
    monkeypatch.setenv("RUNPOD_NETWORK_VOLUME_ID", "volume-test")
    monkeypatch.setenv("RUNPOD_HOURLY_COST_USD", "0.74")
    with pytest.raises(ValueError, match="non-latest"):
        runtime_state.capture_runtime(Path("unused"), Path("unused"))


def test_no_secret_named_environment_is_written_to_deployment_example():
    content = (
        ROOT / "scripts/runpod/deployment.env.example"
    ).read_text(encoding="utf-8")
    assert "API_KEY" not in content
    assert "RUNPOD_API_KEY" not in content
    assert "11434/http" not in content
    assert os.path.basename(launch_pod.DEFAULT_CONFIG) == "deployment.env"


def test_output_hash_manifest_detects_tampering_and_symlinks(tmp_path: Path):
    root = tmp_path / "runs"
    root.mkdir()
    artifact = root / "record.json"
    artifact.write_text('{"status":"complete"}\n', encoding="utf-8")
    verify_outputs.write_hashes(root)
    verify_outputs.verify_hashes(root)

    artifact.write_text('{"status":"changed"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_outputs.verify_hashes(root)

    artifact.write_text('{"status":"complete"}\n', encoding="utf-8")
    (root / "record-link").symlink_to(artifact)
    with pytest.raises(ValueError, match="symbolic links"):
        verify_outputs.write_hashes(root)


def test_launcher_rejects_unknown_resource_lists_and_excess_cost():
    assert launch_pod.parse_collection_output("[]", "list") == []
    assert launch_pod.parse_collection_output('{"pods":[]}', "list") == []
    with pytest.raises(ValueError, match="unsupported"):
        launch_pod.parse_collection_output('{"data":[]}', "list")
    assert launch_pod.hourly_cost({"costPerHr": "0.74"}) == pytest.approx(0.74)
    assert (
        launch_pod.hourly_cost(
            {"adjustedCostPerHr": 0.69, "costPerHr": 0.74}
        )
        == pytest.approx(0.69)
    )
    assert launch_pod.hourly_cost(
        {"adjustedCostPerHr": None, "costPerHr": "0.74"}
    ) == pytest.approx(0.74)


def test_online_accelerator_probe_is_not_cached(
    monkeypatch: pytest.MonkeyPatch,
):
    current_uuid = ["GPU-first"]
    monkeypatch.setattr(preflight.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        preflight.shutil,
        "which",
        lambda command: (
            "/usr/bin/nvidia-smi" if command == "nvidia-smi" else None
        ),
    )

    def fake_command(args: list[str]) -> str:
        assert args[0] == "nvidia-smi"
        return (
            "NVIDIA GeForce RTX 4090, 570.1, 24564, 24000, "
            f"{current_uuid[0]}"
        )

    monkeypatch.setattr(preflight, "_run_command", fake_command)
    first = preflight._accelerator_probe()
    current_uuid[0] = "GPU-second"
    second = preflight._accelerator_probe()
    assert first[2] != second[2]


def test_one_command_launch_arms_guard_before_private_transfer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    config = tmp_path / "deployment.env"
    config.write_text(
        "\n".join(
            (
                "OLLAMA_VERSION=0.33.2",
                "OLLAMA_INSTALLER_SHA256=" + "a" * 64,
                "RUNPOD_IMAGE_REF=runpod/pytorch:pinned",
                "RUNPOD_DATACENTER_ID=EUR-IS-1",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    events: list[str] = []

    def fake_run(
        command: list[str],
        *,
        input_text: str | None = None,
        capture: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        del input_text, capture
        key = " ".join(command[:4])
        events.append(key)
        outputs = {
            "runpodctl version": "runpodctl 2.12.0-test\n",
            "runpodctl user": "{}\n",
            "runpodctl pod list --all": "[]\n",
            "runpodctl network-volume list": "[]\n",
            "runpodctl network-volume create": '{"id":"volume-one"}\n',
            "runpodctl pod create --name": (
                '{"id":"pod-one","image":"runpod/pytorch:pinned",'
                '"costPerHr":"0.74"}\n'
            ),
            "runpodctl ssh info pod-one": (
                '{"ssh_command":"ssh root@203.0.113.10 -p 2222"}\n'
            ),
            "ssh root@203.0.113.10 -p 2222": "",
        }
        for prefix, stdout in outputs.items():
            if " ".join(command).startswith(prefix):
                return subprocess.CompletedProcess(command, 0, stdout, "")
        raise AssertionError(f"unexpected command: {command}")

    monkeypatch.setattr(launch_pod, "run", fake_run)
    monkeypatch.setattr(
        launch_pod,
        "install_stop_guard",
        lambda *_args: events.append("install-guard")
        or "/workspace/runpod-state/guard",
    )
    monkeypatch.setattr(
        launch_pod,
        "arm_stop_watcher",
        lambda *_args, **_kwargs: events.append("arm-guard"),
    )
    monkeypatch.setattr(
        launch_pod,
        "push",
        lambda *_args, **_kwargs: events.append("push-private"),
    )
    monkeypatch.setenv("RUNPOD_API_KEY", "dummy-not-a-real-key")
    monkeypatch.setattr(
        "sys.argv",
        ["launch_pod.py", "--config", str(config)],
    )
    assert launch_pod.main() == 0
    assert events.index("arm-guard") < events.index("push-private")
    assert "dummy-not-a-real-key" not in capsys.readouterr().out
