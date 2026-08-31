from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.runpod import (
    cost_deadline,
    freeze_recovery,
    launch_pod,
    runtime_state,
    transfer,
    verify_outputs,
)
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
        "-p",
        "2222",
        "root@203.0.113.10",
    )
    assert parsed.remote_shell == "ssh -i '/tmp/test key' -p 2222"
    assert parsed.host == "203.0.113.10"
    assert parsed.port == 2222

    with pytest.raises(ValueError, match="remote command"):
        transfer.parse_ssh_command(
            "ssh -i /tmp/key -p 2222 root@example.test uname"
        )
    for injected in (
        "ssh -o ProxyCommand=touch /tmp/x -i /tmp/key -p 2222 root@example.test",
        "ssh -i /tmp/key -p 2222 -p 3333 root@example.test",
        "ssh -i relative-key -p 2222 root@example.test",
        "ssh -i /tmp/key -p 2222 -evil@example.test",
    ):
        with pytest.raises(ValueError):
            transfer.parse_ssh_command(injected)
    with pytest.raises(ValueError, match="under /workspace"):
        transfer.validate_remote_path("/tmp/results")


def pinned_test_ssh(tmp_path: Path) -> transfer.SshCommand:
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")
    raw = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.10 -p 2222"
    )
    pinned = transfer.preview_pinned_ssh(
        raw,
        "pod-one",
        state_root=tmp_path / "ssh-state",
    )
    assert pinned.known_hosts_file is not None
    pinned.known_hosts_file.parent.mkdir(parents=True)
    pinned.known_hosts_file.write_text(
        "[203.0.113.10]:2222 ssh-ed25519 aG9zdGtleQ==\n",
        encoding="utf-8",
    )
    return pinned


def test_tofu_pins_isolated_host_and_rejects_same_endpoint_key_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")
    os.chmod(identity, 0o600)
    raw = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.10 -p 2222"
    )
    key = ["aG9zdGtleQ=="]

    def fake_keyscan(command, **_kwargs):
        host = command[-1]
        port = command[command.index("-p") + 1]
        return subprocess.CompletedProcess(
            command,
            0,
            (
                f"# {host}:{port} SSH-2.0-OpenSSH_8.9p1 Ubuntu\n"
                f"[{host}]:{port} ssh-ed25519 {key[0]}\n"
            ),
            "",
        )

    monkeypatch.setattr(transfer.subprocess, "run", fake_keyscan)
    state = tmp_path / "ssh state"
    pinned = transfer.pin_ssh_host(
        raw,
        "pod-one",
        allow_endpoint_change=False,
        state_root=state,
    )
    assert pinned.known_hosts_file is not None
    assert pinned.known_hosts_file.is_file()
    assert (pinned.known_hosts_file.stat().st_mode & 0o777) == 0o600
    assert "StrictHostKeyChecking=yes" in pinned.tokens
    assert not any("StrictHostKeyChecking=no" in token for token in pinned.tokens)
    assert f"UserKnownHostsFile={pinned.known_hosts_file}" in pinned.tokens
    assert "StrictHostKeyChecking=yes" in pinned.remote_shell

    transfer.pin_ssh_host(
        raw,
        "pod-one",
        allow_endpoint_change=False,
        state_root=state,
    )
    key[0] = "b3RoZXJrZXk="
    with pytest.raises(ValueError, match="host key changed"):
        transfer.pin_ssh_host(
            raw,
            "pod-one",
            allow_endpoint_change=True,
            state_root=state,
        )


def test_tofu_replaces_only_changed_endpoint_during_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")
    os.chmod(identity, 0o600)

    def fake_keyscan(command, **_kwargs):
        host = command[-1]
        port = command[command.index("-p") + 1]
        key = base64.b64encode(f"{host}:{port}".encode()).decode()
        return subprocess.CompletedProcess(
            command,
            0,
            f"[{host}]:{port} ssh-ed25519 {key}\n",
            "",
        )

    monkeypatch.setattr(transfer.subprocess, "run", fake_keyscan)
    state = tmp_path / "ssh-state"
    first = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.10 -p 2222"
    )
    transfer.pin_ssh_host(
        first,
        "pod-one",
        allow_endpoint_change=False,
        state_root=state,
    )
    changed = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.11 -p 3333"
    )
    with pytest.raises(ValueError, match="outside explicit recovery"):
        transfer.pin_ssh_host(
            changed,
            "pod-one",
            allow_endpoint_change=False,
            state_root=state,
        )
    pinned = transfer.pin_ssh_host(
        changed,
        "pod-one",
        allow_endpoint_change=True,
        state_root=state,
    )
    assert pinned.known_hosts_file is not None
    assert pinned.known_hosts_file.read_text().startswith(
        "[203.0.113.11]:3333 "
    )


def test_real_ssh_keyscan_banner_lines_are_ignored():
    genuine_shape = "\n".join(
        (
            "# 213.173.108.100:40022 SSH-2.0-OpenSSH_8.9p1 Ubuntu-3ubuntu0.4",
            "[213.173.108.100]:40022 ssh-ed25519 aG9zdGtleQ==",
            "# 213.173.108.100:40022 SSH-2.0-OpenSSH_8.9p1 Ubuntu-3ubuntu0.4",
            "[213.173.108.100]:40022 ssh-rsa cnNha2V5",
        )
    )
    assert transfer._valid_host_keys(
        genuine_shape,
        "213.173.108.100",
        40022,
    ) == (
        "[213.173.108.100]:40022 ssh-ed25519 aG9zdGtleQ==\n"
        "[213.173.108.100]:40022 ssh-rsa cnNha2V5\n"
    )


def test_tofu_selects_only_exact_endpoint_from_mixed_keyscan_output():
    mixed = "\n".join(
        (
            "[203.0.113.9]:40022 ssh-ed25519 b3RoZXI=",
            "[203.0.113.10]:40022 ssh-ed25519 ZXhhY3Q=",
            "malformed-other-endpoint",
            "[203.0.113.9]:40022 ssh-rsa !!!not-base64!!!",
        )
    )
    assert transfer._valid_host_keys(
        mixed,
        "203.0.113.10",
        40022,
    ) == "[203.0.113.10]:40022 ssh-ed25519 ZXhhY3Q=\n"
    with pytest.raises(ValueError, match="no host keys"):
        transfer._valid_host_keys(
            "[203.0.113.9]:40022 ssh-ed25519 b3RoZXI=\n",
            "203.0.113.10",
            40022,
        )
    with pytest.raises(ValueError, match="malformed expected"):
        transfer._valid_host_keys(
            "[203.0.113.10]:40022 ssh-ed25519\n",
            "203.0.113.10",
            40022,
        )


@pytest.mark.parametrize(
    ("return_code", "output", "match"),
    (
        (1, "", "ssh-keyscan failed"),
        (0, "", "no host keys"),
        (0, "other ssh-ed25519 aG9zdGtleQ==\n", "no host keys"),
        (
            0,
            "[203.0.113.10]:2222 ssh-ed25519 not-base64!!!\n",
            "malformed",
        ),
    ),
)
def test_tofu_rejects_keyscan_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    return_code: int,
    output: str,
    match: str,
):
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")
    raw = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.10 -p 2222"
    )
    monkeypatch.setattr(
        transfer.subprocess,
        "run",
        lambda command, **_kwargs: subprocess.CompletedProcess(
            command,
            return_code,
            output,
            "",
        ),
    )
    with pytest.raises((ValueError, RuntimeError), match=match):
        transfer.pin_ssh_host(
            raw,
            "pod-one",
            allow_endpoint_change=False,
            state_root=tmp_path / "ssh-state",
        )


def test_remote_operations_reject_unpinned_ssh(tmp_path: Path):
    identity = tmp_path / "key"
    identity.write_text("test\n", encoding="utf-8")
    raw = transfer.parse_ssh_command(
        f"ssh -i {identity} root@203.0.113.10 -p 2222"
    )
    with pytest.raises(ValueError, match="must be pinned"):
        transfer._ssh_script(raw, "true")
    with pytest.raises(ValueError, match="pod ID"):
        transfer.preview_pinned_ssh(
            raw,
            "../pod",
            state_root=tmp_path / "state",
        )
    with pytest.raises(ValueError, match="absolute"):
        transfer.pin_ssh_host(
            raw,
            "pod-one",
            allow_endpoint_change=False,
            state_root=Path("relative-state"),
        )


def test_every_ssh_and_rsync_command_uses_the_strict_pin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    ssh = pinned_test_ssh(tmp_path)
    commands: list[list[str]] = []

    def capture(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(transfer, "_run", capture)
    monkeypatch.setattr(transfer, "_tracked_paths", lambda: ())
    monkeypatch.setattr(transfer, "validate_private_artifacts", lambda: ())
    monkeypatch.setattr(
        transfer,
        "_git",
        lambda *args: "a" * 40 if args == ("rev-parse", "HEAD") else "",
    )
    transfer.push(
        ssh,
        "/workspace/repo",
        "/workspace/state",
        dry_run=False,
    )
    assert commands
    for command in commands:
        if command[0] == "ssh":
            assert "StrictHostKeyChecking=yes" in command
            assert any(
                token.startswith("UserKnownHostsFile=") for token in command
            )
        elif command[0] == "rsync":
            assert set(transfer.RSYNC_ARCHIVE_FLAGS) <= set(command)
            remote_shell = command[command.index("-e") + 1]
            assert "StrictHostKeyChecking=yes" in remote_shell
            assert "UserKnownHostsFile=" in remote_shell


def test_guard_and_fetch_rsync_disable_unsupported_ownership(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    ssh = pinned_test_ssh(tmp_path)
    commands: list[list[str]] = []
    monkeypatch.setattr(
        transfer,
        "_ssh_script",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 0, "", ""),
    )

    def capture(command, **_kwargs):
        commands.append(command)
        if command[0] == "rsync":
            destination = Path(command[-1])
            if not str(destination).startswith("root@"):
                if destination.suffix == ".json":
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_text("{}\n", encoding="utf-8")
                else:
                    destination.mkdir(parents=True, exist_ok=True)
                    if destination.name == "state":
                        (destination / "frozen-lock.bundle").write_bytes(b"bundle")
                        (
                            destination / "frozen-lock.bundle.sha256"
                        ).write_text("expected  frozen-lock.bundle\n")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(transfer, "_run", capture)
    transfer.install_stop_guard(ssh, "/workspace/state")
    guard_rsync = [command for command in commands if command[0] == "rsync"]
    assert len(guard_rsync) == 1

    commands.clear()
    monkeypatch.setattr(transfer, "_sha256", lambda _path: "expected")
    monkeypatch.setattr(
        transfer,
        "install_returned_token_census",
        lambda _path: None,
    )
    output = tmp_path / "return"
    transfer.fetch(
        ssh,
        "/workspace/repo",
        "/workspace/state",
        "/workspace/runs",
        "run-1",
        output,
        dry_run=False,
    )
    fetch_rsync = [command for command in commands if command[0] == "rsync"]
    assert len(fetch_rsync) == 4
    for command in [*guard_rsync, *fetch_rsync]:
        assert set(transfer.RSYNC_ARCHIVE_FLAGS) <= set(command)


def test_root_squash_simulation_requires_safe_rsync_flags(tmp_path: Path):
    source = tmp_path / "source.txt"
    destination = tmp_path / "destination.txt"
    source.write_bytes(b"hash-preserved payload\n")

    def simulated_receiver(command: list[str]) -> int:
        if not set(transfer.RSYNC_ARCHIVE_FLAGS) <= set(command):
            return 23
        shutil.copy2(source, destination)
        return 0

    assert simulated_receiver(["rsync", "--archive"]) == 23
    command = ["rsync", *transfer.RSYNC_ARCHIVE_FLAGS]
    assert simulated_receiver(command) == 0
    assert transfer._sha256(destination) == transfer._sha256(source)


def test_return_sync_installs_only_manifest_pinned_token_census(tmp_path: Path):
    local_output = tmp_path / "return"
    census = local_output / "frozen-token-census.json"
    census.parent.mkdir(parents=True)
    census.write_text('{"schema_version":"token-census-v1.0.0"}\n')
    digest = transfer._sha256(census)
    for name in (
        "primary_matrix",
        "stability_subset",
        "ablation_context_reduction",
    ):
        run = local_output / "runs" / name
        run.mkdir(parents=True)
        (run / "manifest.json").write_text(
            json.dumps(
                {"contracts": {"token_census_sha256": digest}}
            ),
            encoding="utf-8",
        )
    target = tmp_path / "canonical/token-census-v1.json"
    transfer.install_returned_token_census(local_output, target=target)
    assert transfer._sha256(target) == digest
    assert (target.stat().st_mode & 0o777) == 0o600

    manifest = local_output / "runs/primary_matrix/manifest.json"
    manifest.write_text(
        json.dumps({"contracts": {"token_census_sha256": "0" * 64}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="differs from run manifests"):
        transfer.install_returned_token_census(
            local_output,
            target=tmp_path / "other/token-census-v1.json",
        )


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
                "RUNPOD_EXPECTED_GPU_COST_USD=0.74",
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
    assert "--size 40" in output
    assert "--network-volume-id '<network-volume-id>'" in output
    assert "--cloud-type SECURE" in output
    assert "--gpu-id 'NVIDIA GeForce RTX 4090'" in output
    assert "--ports 22/tcp" in output
    assert "11434" in output and "intentionally absent" in output
    assert "at 18 hours" in output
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
    locked = {
        item["path"]
        for item in lock["private_artifacts"]
        if item["name"] not in transfer.GENERATED_PRIVATE_ARTIFACT_NAMES
    }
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
    original_manifest = (root / "SHA256SUMS").read_bytes()
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_outputs.verify_hashes(root)
    assert (root / "SHA256SUMS").read_bytes() == original_manifest

    artifact.write_text('{"status":"complete"}\n', encoding="utf-8")
    (root / "record-link").symlink_to(artifact)
    with pytest.raises(ValueError, match="symbolic links"):
        verify_outputs.write_hashes(root)


def test_seal_publishes_terminal_marker_only_after_hash_and_sync(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    events: list[str] = []
    run_root = tmp_path / "run"
    run_root.mkdir()
    terminal = tmp_path / "state/terminal.json"
    stop_request = tmp_path / "state/stop-request.json"

    def fake_marker(
        path: Path,
        _status: str,
        _run_id: str,
        _message: str,
    ) -> None:
        events.append(f"marker:{path.name}")

    monkeypatch.setattr(runtime_state, "write_marker", fake_marker)
    monkeypatch.setattr(runtime_state, "write_hashes", lambda _root: events.append("hash"))
    monkeypatch.setattr(runtime_state.os, "sync", lambda: events.append("sync"))
    runtime_state.seal_run(
        run_root,
        terminal,
        stop_request,
        "complete",
        "run-1",
        "done",
    )
    assert events == ["marker:seal.json", "hash", "sync", "marker:terminal.json"]


def test_seal_failure_requests_stop_without_terminal_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    run_root = tmp_path / "run"
    terminal = tmp_path / "state/terminal.json"
    stop_request = tmp_path / "state/stop-request.json"
    run_root.mkdir()
    monkeypatch.setattr(
        runtime_state,
        "write_hashes",
        lambda _root: (_ for _ in ()).throw(OSError("disk full")),
    )
    monkeypatch.setattr(runtime_state.os, "sync", lambda: None)
    with pytest.raises(OSError, match="disk full"):
        runtime_state.seal_run(
            run_root,
            terminal,
            stop_request,
            "complete",
            "run-1",
            "done",
        )
    assert not terminal.exists()
    request = json.loads(stop_request.read_text(encoding="utf-8"))
    assert request["schema_version"] == "runpod-emergency-stop-v1.0.0"
    assert request["run_id"] == "run-1"


def test_emergency_stop_uses_preallocated_reserve_when_storage_is_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    state = tmp_path / "state"
    state.mkdir()
    reserve = state / ".stop-request-reserve.json"
    reserve.write_text('{"message":"reserved"}\n', encoding="utf-8")
    monkeypatch.setattr(
        runtime_state,
        "_atomic_json",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            OSError("no space left")
        ),
    )
    request = state / "stop-request.json"
    runtime_state.write_stop_request(request, "run-1", "seal failed")
    assert request.read_text(encoding="utf-8") == '{"message":"reserved"}\n'
    assert not reserve.exists()


def test_seal_verification_accepts_explicit_return_sync_run_id(tmp_path: Path):
    root = tmp_path / "runs"
    root.mkdir()
    (root / "seal.json").write_text(
        json.dumps(
            {
                "schema_version": "runpod-overnight-marker-v1.0.0",
                "run_id": "final-20260830",
                "status": "complete",
                "updated_at": "2026-08-30T22:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    verify_outputs.verify_seal(root, "complete", "final-20260830")
    with pytest.raises(ValueError, match="seal differs"):
        verify_outputs.verify_seal(root, "complete", root.name)


def test_fetch_verifies_existing_hashes_unless_recovery_is_explicit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    ssh = pinned_test_ssh(tmp_path)
    observed_recovery: list[str] = []

    class StopBeforeTransfer(RuntimeError):
        pass

    def capture_remote(
        _ssh,
        _script,
        *args,
        allowed_codes=(0,),
    ):
        del allowed_codes
        observed_recovery.append(args[-1])
        raise StopBeforeTransfer

    monkeypatch.setattr(transfer, "_ssh_script", capture_remote)
    with pytest.raises(StopBeforeTransfer):
        transfer.fetch(
            ssh,
            "/workspace/repo",
            "/workspace/state",
            "/workspace/runs",
            "run-1",
            tmp_path / "normal",
            False,
        )
    with pytest.raises(StopBeforeTransfer):
        transfer.fetch(
            ssh,
            "/workspace/repo",
            "/workspace/state",
            "/workspace/runs",
            "run-1",
            tmp_path / "recovery",
            False,
            recover_hashes=True,
        )
    assert observed_recovery == ["false", "true"]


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
    account = launch_pod.parse_account_budget(
        json.dumps(
            {
                "clientBalance": 20,
                "currentSpendPerHr": 0,
                "spendLimit": 20,
            }
        )
    )
    config = {
        "RUNPOD_CONTAINER_DISK_GIB": "20",
        "RUNPOD_VOLUME_GIB": "40",
    }
    projection = launch_pod.project_cost(0.74, 18, config)
    assert projection.billable_usd == pytest.approx(14.98, abs=0.1)
    launch_pod.enforce_budget(account, projection)
    with pytest.raises(ValueError, match="available balance"):
        launch_pod.enforce_budget(
            launch_pod.AccountBudget(10, 0, 20),
            projection,
        )
    with pytest.raises(ValueError, match="required budget fields"):
        launch_pod.parse_account_budget('{"clientBalance":20}')
    with pytest.raises(ValueError, match="fixed \\$20"):
        launch_pod.parse_account_budget(
            '{"clientBalance":21,"currentSpendPerHr":0,"spendLimit":0}'
        )
    with pytest.raises(ValueError, match="existing hourly spend"):
        launch_pod.validate_existing_spend(
            launch_pod.parse_account_budget(
                '{"clientBalance":20,"currentSpendPerHr":0.74,"spendLimit":20}'
            ),
            config,
            resume_provisioning=False,
        )
    launch_pod.validate_existing_spend(
        launch_pod.AccountBudget(19.99, 0.004, 20),
        config,
        resume_provisioning=True,
    )
    with pytest.raises(ValueError, match="network-volume allowance"):
        launch_pod.validate_existing_spend(
            launch_pod.AccountBudget(19.99, 0.01, 20),
            config,
            resume_provisioning=True,
        )
    with pytest.raises(ValueError, match="spendLimit"):
        launch_pod.enforce_budget(
            launch_pod.AccountBudget(20, 0, 0.5),
            projection,
        )


@pytest.mark.parametrize(
    "unsafe_value",
    (
        "name;touch/tmp/x",
        "name with space",
        "name$(id)",
        "name`id`",
        "name\nEVIL=value",
    ),
)
def test_deployment_config_rejects_shell_metacharacters(
    tmp_path: Path,
    unsafe_value: str,
):
    config = tmp_path / "deployment.env"
    config.write_text(
        "\n".join(
            (
                "OLLAMA_VERSION=0.33.2",
                "OLLAMA_INSTALLER_SHA256=" + "a" * 64,
                "RUNPOD_IMAGE_REF=runpod/pytorch:pinned",
                "RUNPOD_DATACENTER_ID=EUR-IS-1",
                "RUNPOD_EXPECTED_GPU_COST_USD=0.74",
                f"RUNPOD_POD_NAME={unsafe_value}",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        launch_pod.load_config(config)


def deployment_config() -> dict[str, str]:
    return {
        "OLLAMA_VERSION": "0.33.2",
        "OLLAMA_INSTALLER_SHA256": "a" * 64,
        "RUNPOD_IMAGE_REF": "runpod/pytorch:pinned",
        "RUNPOD_DATACENTER_ID": "EU-RO-1",
        "RUNPOD_EXPECTED_GPU_COST_USD": "0.74",
        "RUNPOD_CONTAINER_DISK_GIB": "20",
        "RUNPOD_VOLUME_GIB": "40",
        "RUNPOD_VOLUME_NAME": "thesis-overnight",
        "RUNPOD_POD_NAME": "thesis-overnight",
        "MIN_RAM_GIB": "24",
    }


def captured_authoritative_pod(
    *,
    status: str = "RUNNING",
    data_center: str = "EU-RO-1",
) -> dict[str, object]:
    return {
        "id": "oowhhnnt9mw21t",
        "name": "thesis-overnight",
        "desiredStatus": status,
        "imageName": "runpod/pytorch:pinned",
        "gpuCount": 1,
        "costPerHr": 0.74,
        "containerDiskInGb": 20,
        "memoryInGb": 125,
        "vcpuCount": 16,
        "volumeMountPath": "/workspace",
        "ports": ["22/tcp"],
        "networkVolumeId": "f2g2am3q71",
        "networkVolume": {
            "id": "f2g2am3q71",
            "name": "thesis-overnight",
            "size": 40,
            "dataCenterId": data_center,
        },
        "machine": {
            "dataCenterId": data_center,
            "gpuId": "NVIDIA GeForce RTX 4090",
            "secureCloud": True,
        },
    }


def test_authoritative_pod_accepts_captured_live_payload():
    assert launch_pod.validate_authoritative_pod(
        captured_authoritative_pod(),
        deployment_config(),
        expected_pod_id="oowhhnnt9mw21t",
        expected_volume_id="f2g2am3q71",
        expected_status="RUNNING",
    ) == pytest.approx(0.74)


def test_authoritative_pod_accepts_gpu_display_name_and_image_alias():
    payload = captured_authoritative_pod()
    payload["image"] = payload.pop("imageName")
    machine = payload["machine"]
    assert isinstance(machine, dict)
    machine["gpuDisplayName"] = machine.pop("gpuId")
    assert launch_pod.validate_authoritative_pod(
        payload,
        deployment_config(),
        expected_pod_id="oowhhnnt9mw21t",
        expected_volume_id="f2g2am3q71",
        expected_status="RUNNING",
    ) == pytest.approx(0.74)


@pytest.mark.parametrize(
    ("mutation", "match"),
    (
        (("imageName", "other:image"), "image differs"),
        (("gpuCount", 2), "exactly one GPU"),
        (("costPerHr", 0.75), "cost"),
        (("networkVolumeId", "other-volume"), "network volume ID"),
        (("volumeMountPath", "/root"), "mount path"),
        (("ports", ["22/tcp", "11434/http"]), "ports"),
        (("desiredStatus", "EXITED"), "status"),
    ),
)
def test_authoritative_pod_rejects_top_level_mismatches(
    mutation: tuple[str, object],
    match: str,
):
    payload = captured_authoritative_pod()
    payload[mutation[0]] = mutation[1]
    with pytest.raises(ValueError, match=match):
        launch_pod.validate_authoritative_pod(
            payload,
            deployment_config(),
            expected_pod_id="oowhhnnt9mw21t",
            expected_volume_id="f2g2am3q71",
            expected_status="RUNNING",
        )


@pytest.mark.parametrize(
    ("key", "value", "match"),
    (
        ("gpuId", "NVIDIA A40", "RTX 4090"),
        ("secureCloud", False, "Secure Cloud"),
        ("dataCenterId", "OTHER-DC", "data center"),
    ),
)
def test_authoritative_pod_rejects_machine_mismatches(
    key: str,
    value: object,
    match: str,
):
    payload = captured_authoritative_pod()
    machine = payload["machine"]
    assert isinstance(machine, dict)
    machine[key] = value
    with pytest.raises(ValueError, match=match):
        launch_pod.validate_authoritative_pod(
            payload,
            deployment_config(),
            expected_pod_id="oowhhnnt9mw21t",
            expected_volume_id="f2g2am3q71",
            expected_status="RUNNING",
        )


def test_authoritative_pod_rejects_missing_included_machine():
    payload = captured_authoritative_pod()
    payload.pop("machine")
    with pytest.raises(ValueError, match="machine metadata"):
        launch_pod.validate_authoritative_pod(
            payload,
            deployment_config(),
            expected_pod_id="oowhhnnt9mw21t",
            expected_volume_id="f2g2am3q71",
            expected_status="RUNNING",
        )


def test_authoritative_pod_rejects_network_volume_mismatches():
    for key, value, match in (
        ("id", "other-volume", "included network volume ID"),
        ("size", 80, "volume size"),
        ("dataCenterId", "OTHER-DC", "volume data center"),
    ):
        payload = captured_authoritative_pod()
        volume = payload["networkVolume"]
        assert isinstance(volume, dict)
        volume[key] = value
        with pytest.raises(ValueError, match=match):
            launch_pod.validate_authoritative_pod(
                payload,
                deployment_config(),
                expected_pod_id="oowhhnnt9mw21t",
                expected_volume_id="f2g2am3q71",
                expected_status="RUNNING",
            )


def test_api_key_can_be_read_from_private_fd():
    read_fd, write_fd = os.pipe()
    try:
        os.write(write_fd, b"dummy-test-key\n")
    finally:
        os.close(write_fd)
    try:
        assert launch_pod.read_api_key(read_fd) == "dummy-test-key"
    finally:
        os.close(read_fd)


def test_local_emergency_stop_retries_transient_failures(
    monkeypatch: pytest.MonkeyPatch,
):
    return_codes = iter((1, 1, 0))
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, next(return_codes), "", "")

    monkeypatch.setattr(launch_pod.subprocess, "run", fake_run)
    monkeypatch.setattr(launch_pod.time, "sleep", lambda _seconds: None)
    assert launch_pod.stop_after_failure(
        "pod-one",
        attempts=3,
        delay_seconds=0,
    )
    assert calls == [["runpodctl", "pod", "stop", "pod-one"]] * 3

    monkeypatch.setattr(
        launch_pod.subprocess,
        "run",
        lambda command, **_kwargs: subprocess.CompletedProcess(
            command,
            1,
            "",
            "",
        ),
    )
    assert not launch_pod.stop_after_failure(
        "pod-one",
        attempts=2,
        delay_seconds=0,
    )


def test_wait_failure_recovers_orphaned_pod_id_from_stdout():
    completed = subprocess.CompletedProcess(
        ["runpodctl", "pod", "create"],
        1,
        '{"id":"orphan-pod","runtimeStatus":"initializing"}\n',
        '{"error":"wait timed out","code":"wait_timeout"}\n',
    )
    error = launch_pod.CommandError(completed.args, completed)
    assert launch_pod.resource_id_from_error(error) == "orphan-pod"
    assert "wait timed out" in str(error)
    assert "orphan-pod" in str(error)


def test_stop_deadline_is_cumulative_across_rearms(tmp_path: Path):
    path = tmp_path / "stop-deadline.epoch"
    first_deadline, first_remaining = cost_deadline.ensure_deadline(
        path,
        64_800,
        now=1_000,
    )
    second_deadline, second_remaining = cost_deadline.ensure_deadline(
        path,
        64_800,
        now=4_600,
    )
    expired_deadline, expired_remaining = cost_deadline.ensure_deadline(
        path,
        64_800,
        now=70_000,
    )
    assert first_deadline == second_deadline == expired_deadline == 65_800
    assert first_remaining == 64_800
    assert second_remaining == 61_200
    assert expired_remaining == 0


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
                "RUNPOD_EXPECTED_GPU_COST_USD=0.74",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    events: list[str] = []
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")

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
            "runpodctl user": (
                '{"clientBalance":20,"currentSpendPerHr":0,"spendLimit":20}\n'
            ),
            "runpodctl pod list --all": "[]\n",
            "runpodctl network-volume list": "[]\n",
            "runpodctl network-volume create": (
                '{"id":"volume-one","name":"thesis-overnight",'
                '"size":40,"dataCenterId":"EUR-IS-1"}\n'
            ),
            "runpodctl pod create --name": (
                '{"id":"pod-one","imageName":"","gpuCount":0,'
                '"costPerHr":"0.74"}\n'
            ),
            "runpodctl pod get pod-one": json.dumps(
                {
                    **captured_authoritative_pod(data_center="EUR-IS-1"),
                    "id": "pod-one",
                    "networkVolumeId": "volume-one",
                    "networkVolume": {
                        "id": "volume-one",
                        "name": "thesis-overnight",
                        "size": 40,
                        "dataCenterId": "EUR-IS-1",
                    },
                }
            )
            + "\n",
            "runpodctl ssh info pod-one": (
                f'{{"ssh_command":"ssh -i {identity} '
                'root@203.0.113.10 -p 2222"}\n'
            ),
        }
        for prefix, stdout in outputs.items():
            if " ".join(command).startswith(prefix):
                return subprocess.CompletedProcess(command, 0, stdout, "")
        if command[0] == "ssh":
            assert "StrictHostKeyChecking=yes" in command
            assert any(
                token.startswith("UserKnownHostsFile=") for token in command
            )
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(f"unexpected command: {command}")

    monkeypatch.setattr(launch_pod, "run", fake_run)
    monkeypatch.setattr(
        launch_pod,
        "pin_ssh_host",
        lambda raw, pod_id, **_kwargs: events.append("pin-host")
        or transfer.preview_pinned_ssh(
            raw,
            pod_id,
            state_root=tmp_path / "ssh-state",
        ),
    )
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
    monkeypatch.setattr(
        launch_pod,
        "attest_gpu",
        lambda *_args, **_kwargs: events.append("attest-gpu"),
    )
    monkeypatch.setenv("RUNPOD_API_KEY", "dummy-not-a-real-key")
    monkeypatch.setattr(
        "sys.argv",
        ["launch_pod.py", "--config", str(config)],
    )
    assert launch_pod.main() == 0
    assert events.index("pin-host") < events.index("install-guard")
    assert events.index("arm-guard") < events.index("attest-gpu")
    assert events.index("attest-gpu") < events.index("push-private")
    assert "dummy-not-a-real-key" not in capsys.readouterr().out


def test_resume_provisioning_reuses_exact_stopped_live_resources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    config = tmp_path / "deployment.env"
    config.write_text(
        "\n".join(
            (
                "OLLAMA_VERSION=0.33.2",
                "OLLAMA_INSTALLER_SHA256=" + "a" * 64,
                "RUNPOD_IMAGE_REF=runpod/pytorch:pinned",
                "RUNPOD_DATACENTER_ID=EU-RO-1",
                "RUNPOD_EXPECTED_GPU_COST_USD=0.74",
            )
        )
        + "\n",
        encoding="utf-8",
    )
    events: list[str] = []
    identity = tmp_path / "key"
    identity.write_text("test key\n", encoding="utf-8")
    pod_get_calls = 0

    def fake_run(
        command: list[str],
        *,
        input_text: str | None = None,
        capture: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        nonlocal pod_get_calls
        del input_text, capture
        joined = " ".join(command)
        events.append(joined)
        if joined == "runpodctl version":
            output = "runpodctl 2.12.0-test\n"
        elif joined == "runpodctl user":
            output = (
                '{"clientBalance":19.99,"currentSpendPerHr":0.004,'
                '"spendLimit":20}\n'
            )
        elif joined == "runpodctl pod list --all":
            output = '[{"id":"oowhhnnt9mw21t"}]\n'
        elif joined == "runpodctl network-volume list":
            output = (
                '[{"id":"f2g2am3q71","name":"thesis-overnight",'
                '"size":40,"dataCenterId":"EU-RO-1"}]\n'
            )
        elif joined.startswith("runpodctl pod get oowhhnnt9mw21t"):
            pod_get_calls += 1
            output = json.dumps(
                captured_authoritative_pod(
                    status="EXITED" if pod_get_calls == 1 else "RUNNING"
                )
            )
        elif joined == "runpodctl pod start oowhhnnt9mw21t":
            output = '{"id":"oowhhnnt9mw21t"}\n'
        elif joined == "runpodctl ssh info oowhhnnt9mw21t":
            output = (
                f'{{"ssh_command":"ssh -i {identity} '
                'root@203.0.113.10 -p 2222"}\n'
            )
        elif command[0] == "ssh":
            assert "StrictHostKeyChecking=yes" in command
            assert any(
                token.startswith("UserKnownHostsFile=") for token in command
            )
            output = ""
        else:
            raise AssertionError(f"unexpected command: {command}")
        return subprocess.CompletedProcess(command, 0, output, "")

    monkeypatch.setattr(launch_pod, "run", fake_run)
    monkeypatch.setattr(
        launch_pod,
        "pin_ssh_host",
        lambda raw, pod_id, **_kwargs: events.append("pin-host")
        or transfer.preview_pinned_ssh(
            raw,
            pod_id,
            state_root=tmp_path / "ssh-state",
        ),
    )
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
        "attest_gpu",
        lambda *_args, **_kwargs: events.append("attest-gpu"),
    )
    monkeypatch.setattr(
        launch_pod,
        "push",
        lambda *_args, **_kwargs: events.append("push-private"),
    )
    monkeypatch.setenv("RUNPOD_API_KEY", "dummy-not-a-real-key")
    monkeypatch.setattr(
        "sys.argv",
        [
            "launch_pod.py",
            "--config",
            str(config),
            "--resume-provisioning",
            "--pod-id",
            "oowhhnnt9mw21t",
            "--volume-id",
            "f2g2am3q71",
        ],
    )
    assert launch_pod.main() == 0
    assert pod_get_calls == 2
    assert not any("network-volume create" in event for event in events)
    assert not any("pod create" in event for event in events)
    assert events.index("pin-host") < events.index("install-guard")
    assert events.index("arm-guard") < events.index("attest-gpu")
    assert events.index("attest-gpu") < events.index("push-private")


def test_resume_provisioning_requires_exact_single_resources():
    launch_pod.require_resume_resources(
        [{"id": "pod-one"}],
        [{"id": "volume-one"}],
        "pod-one",
        "volume-one",
    )
    with pytest.raises(ValueError, match="exactly one"):
        launch_pod.require_resume_resources(
            [{"id": "pod-one"}, {"id": "pod-two"}],
            [{"id": "volume-one"}],
            "pod-one",
            "volume-one",
        )
    with pytest.raises(ValueError, match="--pod-id"):
        launch_pod.require_resume_resources(
            [{"id": "other"}],
            [{"id": "volume-one"}],
            "pod-one",
            "volume-one",
        )


def test_freeze_recovery_survives_every_durable_boundary(tmp_path: Path):
    repo = tmp_path / "repo"
    lock_path = repo / "experiments/experiment-lock-v1.json"
    lock_path.parent.mkdir(parents=True)
    template = {
        "status": "template",
        "values": [f"UNRESOLVED_FIELD_{index}" for index in range(14)],
    }
    lock_path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "runpod-source"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-q",
            "-m",
            "template",
        ],
        cwd=repo,
        check=True,
    )

    assert freeze_recovery.inspect_lock_state(repo, lock_path) == "template"
    smoke_dir = tmp_path / "smoke"
    assert freeze_recovery.run_mode(smoke_dir) == "new"
    smoke_dir.mkdir()
    (smoke_dir / "manifest.json").write_text("{}\n", encoding="utf-8")
    assert freeze_recovery.run_mode(smoke_dir) == "resume"
    (smoke_dir / "summary.json").write_text(
        '{"failed_tasks": 0}\n',
        encoding="utf-8",
    )
    assert freeze_recovery.run_mode(smoke_dir) == "complete"
    assert freeze_recovery.run_mode(smoke_dir, retry_failed=True) == "complete"
    (smoke_dir / "summary.json").write_text(
        '{"failed_tasks": 1}\n',
        encoding="utf-8",
    )
    assert freeze_recovery.run_mode(smoke_dir, retry_failed=True) == "resume"

    lock_path.write_text(
        json.dumps({"status": "frozen", "values": list(range(14))}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    assert (
        freeze_recovery.inspect_lock_state(repo, lock_path)
        == "frozen-uncommitted"
    )
    commit = freeze_recovery.commit_frozen_lock(repo, lock_path)
    assert (
        freeze_recovery.inspect_lock_state(repo, lock_path)
        == "frozen-committed"
    )
    assert freeze_recovery.commit_frozen_lock(repo, lock_path) == commit

    bundle = tmp_path / "frozen-lock.bundle"
    bundle_hash = tmp_path / "frozen-lock.bundle.sha256"
    commit_path = tmp_path / "frozen-lock-commit.txt"
    assert (
        freeze_recovery.publish_bundle(
            repo,
            lock_path,
            bundle,
            bundle_hash,
            commit_path,
        )
        == commit
    )
    first_hash = bundle_hash.read_text(encoding="utf-8")
    assert (
        freeze_recovery.publish_bundle(
            repo,
            lock_path,
            bundle,
            bundle_hash,
            commit_path,
        )
        == commit
    )
    assert bundle_hash.read_text(encoding="utf-8") == first_hash
    assert commit_path.read_text(encoding="utf-8").strip() == commit


def test_freeze_retry_archives_only_stale_failed_smoke(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "runpod-source"], cwd=repo, check=True)
    source = repo / "source.txt"
    source.write_text("old\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-q",
            "-m",
            "old",
        ],
        cwd=repo,
        check=True,
    )
    old_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    failed = tmp_path / "freeze/current/calibration-hardware-smoke"
    failed.mkdir(parents=True)
    (failed / "manifest.json").write_text(
        json.dumps({"git": {"commit_sha": old_commit}}),
        encoding="utf-8",
    )
    (failed / "records").mkdir()
    (failed / "records/failed.json").write_text("preserved\n", encoding="utf-8")

    source.write_text("new\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@localhost",
            "commit",
            "-q",
            "-m",
            "new",
        ],
        cwd=repo,
        check=True,
    )
    assert (
        freeze_recovery.run_mode(
            failed,
            retry_failed=True,
            repo=repo,
        )
        == "archive-new"
    )
    archived = freeze_recovery.archive_smoke_run(
        failed,
        tmp_path / "freeze/archived",
    )
    assert not failed.exists()
    assert (archived / "records/failed.json").read_text(encoding="utf-8") == (
        "preserved\n"
    )

    public = tmp_path / "freeze/current/public-smoke"
    public.mkdir(parents=True)
    (public / "manifest.json").write_text(
        json.dumps({"git": {"commit_sha": old_commit}}),
        encoding="utf-8",
    )
    (public / "summary.json").write_text(
        '{"failed_tasks": 0}\n',
        encoding="utf-8",
    )
    assert (
        freeze_recovery.run_mode(
            public,
            retry_failed=True,
            repo=repo,
        )
        == "complete"
    )
